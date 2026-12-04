"""CLI: python -m voiceaudit {demo|audit|holdout|verify}"""
import argparse
import json
import os
import sys
from pathlib import Path

from .generator import generate
from .pipeline import run, verify_chain
from .report import write_html
from .score import score


def _audit(calls, out, policy, workers):
    summary, worst = run(calls, out, policy, workers)
    write_html(Path(out) / "report.html", summary, worst)
    print(json.dumps(summary, indent=2))


def _print_score(title, result, show=0):
    misses = result.pop("mismatches")
    print(f"\n== {title} ==\n{json.dumps(result)}")
    for cid, missed, extra in misses[:show]:
        print(f"  {cid}: missed={missed} false_alarm={extra}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="voiceaudit")
    ap.add_argument("command", choices=["demo", "audit", "holdout", "verify"])
    ap.add_argument("--input", help="calls JSONL (audit)")
    ap.add_argument("--out", default="out")
    ap.add_argument("--policy", default="config/policy.json")
    ap.add_argument("--calls", type=int, default=100_000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args(argv)
    policy = json.loads(Path(args.policy).read_text())
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    if args.command == "audit":
        if not args.input:
            ap.error("audit needs --input")
        _audit(args.input, out, policy, args.workers)
    elif args.command == "demo":
        calls, labels = out / "calls.jsonl", out / "labels.jsonl"
        generate(calls, labels, args.calls, args.seed)
        _audit(calls, out, policy, args.workers)
        _print_score("synthetic data (same templates family as the rules)",
                     score(out / "results.jsonl", labels))
        main(["holdout", "--out", str(out / "holdout"), "--policy", args.policy])
    elif args.command == "holdout":
        run("eval/holdout.jsonl", out, policy, 1)
        _print_score("hand-written unseen phrasing", score(out / "results.jsonl", "eval/holdout_labels.jsonl"), 50)
    else:
        head = json.loads((out / "summary.json").read_text())["chain_head"]
        ok = verify_chain(out / "results.jsonl", head)
        print("audit log intact" if ok else "AUDIT LOG TAMPERED")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
