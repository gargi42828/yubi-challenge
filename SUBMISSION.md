# Problem 4: AI Voice Agent Safety & Invariant Verification

Candidate Name: Gargi Verma
Institution & Roll Identifier: VIT Bhopal University | 23BCE11020
GitHub Repository Link: https://github.com/gargi42828/yubi-challenge
Target Commit Hash:  Sent to campus coordinator

## 1. Problem Definition

An autonomous agent makes 100,000 calls a day. Manual review cannot cover them. Every call must be checked, breaches must carry evidence, and a call that cannot be judged must never be reported safe. I scoped the domain to loan collection.

## 2. Solution Approach and Use Case

1. A compliance officer supplies call logs (one JSON per line).
2. The system returns PASS, FAIL or UNAUDITABLE per call, with rule, event number and reason.
3. The officer opens the HTML report and reviews critical calls first.
4. An auditor runs `verify` to detect edits to the log.

Trade-off: deterministic rules over an LLM judge. Rules are reproducible, cheap, explainable and cannot be prompt-injected by a transcript. The cost is weak recall on new phrasing (section 6).

## 3. User Interface

Static HTML: status counts, violations by rule, first 50 critical calls. All call data is escaped.
A local demo page (standard library only) checks one pasted call and shows the verdict and reasons. It has no login, so it listens only on 127.0.0.1.

## 4. Architecture and Technical Approach

A call is an ordered event sequence. Each rule is a safety property over its prefix, checked in one pass by a state machine. State: verified flag, pending payment offer, single-use consent, stop and handoff counters, charged amounts. Time is O(events) per call.

Text is NFKC-normalised, invisible characters removed, spaced letters joined, spoken digits converted. Precompiled regexes cover English and some romanised Hindi.

A bounded window of futures over a process pool keeps memory flat and output ordered. `Executor.map` was rejected because it consumes the whole input up front. Cross-call checks (duplicate call ID, reused payment key) run in the single ordered consumer. Standard library only.

The 08:00-19:00 window follows RBI loan-recovery rules; limits are configurable. This is not a full legal compliance check.

## 5. Invariants and Edge Conditions

* Invalid JSON, sequence gaps, conflicting duplicates, unknown tools, missing timezone, missing end event, mostly non-Latin speech and oversized lines never PASS.
* A detected violation outranks UNAUDITABLE.
* Consent must be an unqualified yes to the exact amount, and is used once.
* Failed re-verification revokes access.
* Serial and parallel runs produce the same chain hash.

Tests cover obfuscated text, spoken digits, NaN and huge numbers, reordered redelivery, window boundaries, tampering and HTML injection.

## 6. Benchmarks

Environment: Linux x86_64, 2 vCPU Intel Xeon, 7.8 GB RAM, Python 3.13, outside Docker. Data: 100,000 synthetic calls (109 MB), seed 7, about 20% with one injected violation.

|Measure|Result|
|-|-|
|1 worker (3 runs)|15.1-15.6 s, 6.4k-6.6k calls/s|
|2 workers (3 runs)|7.8-8.1 s, 12.3k-12.9k calls/s|
|Per-call latency p50 / p95 / p99|139 / 190 / 247 µs|
|Synthetic precision / recall|1.00 / 1.00|
|Hand-written set (31 calls) precision / recall|0.69 / 0.47|

The synthetic score only proves the engine matches its own templates. The hand-written set is the honest signal, though small and written by the same author side. Before the consent fix it scored 0.73 / 0.42; since it informed that fix, it is no longer fully independent.

## 7. Trade-offs and Scale Limits

Misses: indirect threats, "lose my number", "half of your penalty". False alarms: "we will never involve the police", helpline numbers, unusual forms of yes. Strict consent deliberately prefers false alarms.

At 10x (1M calls/day, about 12/s average) compute is sufficient on this benchmark. Limits are the single input file, single ordered writer and in-memory ID and payment-key sets. Remedy: partition by customer through a queue, store keys in a database with unique constraints, run stateless workers. For recall: add a classifier or LLM second tier that can only escalate PASS to human review, measured on labelled real calls. The log head must also be stored externally, or an attacker could rewrite both. For prevention, run the state machine inline before each agent utterance and tool call.

## 8. AI Assistance Audit Log

Tool used: Claude (Anthropic) generated the initial design, code, tests and this draft.

|AI flaw|Diagnosis|Fix|
|-|-|-|
|"Sure, if you remove the penalty first" counted as payment consent|Regex matched only the start of the reply|Whole-reply allowlist, regression test|
|24 labelled violations never appeared in generated data|A random handoff branch skipped the injection|Disable that branch for payment-path rules|
|Full-width "ＳＴＵＰＩＤ" was not flagged|Language check ran before NFKC normalisation|Normalise first|
