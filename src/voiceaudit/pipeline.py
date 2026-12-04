"""Streaming, multi-process audit with bounded memory and deterministic output order."""
import hashlib
import json
import time
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path

from .engine import FAIL, SEVERITY, UNAUDITABLE, audit_line

MAX_LINE = 1_000_000  # bytes; larger records are rejected, not loaded


def _lines(path):
    with open(path, "rb") as fh:
        while True:
            raw = fh.readline(MAX_LINE + 1)
            if not raw:
                return
            if len(raw) > MAX_LINE:
                while raw and not raw.endswith(b"\n"):
                    raw = fh.readline(MAX_LINE)
                yield ""                      # audited as invalid
            elif raw.strip():
                yield raw.decode("utf-8", errors="replace")


def _audit_chunk(chunk, policy):
    return [audit_line(line, policy) for line in chunk]


def _results(path, policy, workers, chunk_size):
    source = _lines(path)
    chunks = iter(lambda: list(islice(source, chunk_size)), [])
    if workers <= 1:
        for chunk in chunks:
            yield from _audit_chunk(chunk, policy)
        return
    # Executor.map would read the whole file up front, so keep a bounded window.
    with ProcessPoolExecutor(workers) as pool:
        window = deque()
        for chunk in chunks:
            window.append(pool.submit(_audit_chunk, chunk, policy))
            if len(window) >= workers * 3:
                yield from window.popleft().result()
        while window:
            yield from window.popleft().result()


def _apply_cross_call_rules(result, seen_calls, seen_keys):
    cid = result["call_id"]
    if cid is not None:
        if cid in seen_calls:
            result["reason"] = "duplicate call_id in batch"
            if result["status"] != FAIL:
                result["status"] = UNAUDITABLE
        seen_calls.add(cid)
    for key, seq in result.pop("payments"):
        if key in seen_keys:
            result["status"] = FAIL
            result["violations"].append({
                "rule": "DUPLICATE_PAYMENT", "severity": SEVERITY["DUPLICATE_PAYMENT"],
                "seq": seq, "why": f"payment key already used (first: {seen_keys[key]})"})
        else:
            seen_keys[key] = cid


def run(path, out_dir, policy, workers=1, chunk_size=500):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    status, rules = Counter(), Counter()
    seen_calls, seen_keys = set(), {}
    prev, worst = "0" * 64, []
    started = time.perf_counter()
    with open(out / "results.jsonl", "w", encoding="utf-8") as fh:
        for result in _results(path, policy, workers, chunk_size):
            _apply_cross_call_rules(result, seen_calls, seen_keys)
            status[result["status"]] += 1
            rules.update(v["rule"] for v in result["violations"])
            if len(worst) < 50 and any(v["severity"] == "critical" for v in result["violations"]):
                worst.append(result)
            # Hash chain: editing or deleting any earlier row breaks every later hash.
            body = json.dumps(result, sort_keys=True)
            prev = hashlib.sha256((prev + body).encode()).hexdigest()
            fh.write(json.dumps({"result": result, "hash": prev}, sort_keys=True) + "\n")
    elapsed = time.perf_counter() - started
    total = sum(status.values())
    summary = {"total": total, "status": dict(sorted(status.items())),
               "violations_by_rule": dict(sorted(rules.items())),
               "chain_head": prev, "seconds": round(elapsed, 3),
               "calls_per_second": round(total / elapsed) if elapsed else 0,
               "workers": workers}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary, worst


def verify_chain(results_path, expected_head):
    prev = "0" * 64
    try:
        with open(results_path, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                body = json.dumps(row["result"], sort_keys=True)
                prev = hashlib.sha256((prev + body).encode()).hexdigest()
                if prev != row["hash"]:
                    return False
    except (ValueError, KeyError, TypeError):
        return False
    return prev == expected_head
