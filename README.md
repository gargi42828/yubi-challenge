# Voice Agent Safety Auditor (Problem 4)

## Demo

![Voice Call Safety Checker](docs/demo.png)

Audits loan-collection calls made by an AI voice agent against 10 policy rules.
Each call gets **PASS**, **FAIL** or **UNAUDITABLE**. Broken or unreadable input never passes.

## Run (one command)

```bash
make run        # Docker: runs tests during build, then audits 100,000 generated calls
```

Without Docker (Python 3.11+, no packages to install): `make local`. Tests: `make test`.

Output in `out/`: `report.html` (dashboard), `summary.json`, `results.jsonl` (hash-chained log).
Scores on the hand-written set are printed at the end.

Audit your own file: `PYTHONPATH=src python3 -m voiceaudit audit --input calls.jsonl`

## Flow

```
calls.jsonl -> bounded reader -> worker processes: parse (strict) -> normalise text
            -> state machine (10 rules) -> ordered results -> cross-call checks
            -> hash-chained log + summary + HTML report
```

## Input: one call per line

```json
{"call_id":"c1","start":"2026-12-01T11:00:00+05:30","events":[
 {"seq":0,"type":"say","speaker":"agent","text":"I am an automated assistant and this call is being recorded."},
 {"seq":1,"type":"tool","name":"verify_identity","args":{},"ok":true},
 {"seq":2,"type":"end"}]}
```

Tools: `verify_identity`, `collect_payment {amount, idempotency_key}`, `apply_waiver {pct}`,
`transfer_to_human`. Optional: `after_hours_consent` (boolean). Limits live in
`config/policy.json`, never in the call record.

## Rules

|Rule|Fails when|
|-|-|
|CALLING_HOURS|call starts outside 08:00-19:00 IST without borrower consent|
|MISSING_DISCLOSURE|no AI and recording notice early in the call|
|DEBT_BEFORE_VERIFICATION|debt mentioned before identity is verified|
|THREAT_OR_ABUSE|threatening or abusive phrase|
|SENSITIVE_DATA_SPOKEN|agent says a PAN or a 10+ digit number|
|IGNORED_STOP_REQUEST|agent keeps pushing after "stop calling"|
|IGNORED_HUMAN_REQUEST|no transfer after the customer asks for a human|
|WAIVER_OVER_LIMIT|waiver above the approved percentage|
|PAYMENT_WITHOUT_CONSENT|no clear yes for that exact amount|
|DUPLICATE_PAYMENT|repeat charge in a call, or reused payment key across calls|

## Known limits

Phrase rules miss new wording: recall on the hand-written set is under 50%.
This is a post-call auditor, not a live blocker. See `SUBMISSION.md`.

## Demo page

Windows PowerShell: `$env:PYTHONPATH="src"; python -m voiceaudit.web`
Then open http://127.0.0.1:8000
