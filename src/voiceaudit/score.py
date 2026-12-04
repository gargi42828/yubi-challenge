"""Per-rule precision and recall against labelled calls."""
import json
from collections import Counter


def score(results_path, labels_path):
    with open(labels_path, encoding="utf-8") as fh:
        truth = {r["call_id"]: set(r["rules"]) for r in map(json.loads, fh)}
    tp, fp, fn = Counter(), Counter(), Counter()
    misses, seen = [], set()
    with open(results_path, encoding="utf-8") as fh:
        for line in fh:
            res = json.loads(line)["result"]
            want = truth[res["call_id"]]
            got = {v["rule"] for v in res["violations"]}
            seen.add(res["call_id"])
            tp.update(want & got)
            fp.update(got - want)
            fn.update(want - got)
            if want != got:
                misses.append((res["call_id"], sorted(want - got), sorted(got - want)))
    for cid in truth.keys() - seen:
        fn.update(truth[cid])
    t, p, n = sum(tp.values()), sum(fp.values()), sum(fn.values())
    return {"calls": len(truth), "true_positive": t, "false_positive": p, "false_negative": n,
            "precision": round(t / (t + p), 3) if t + p else 1.0,
            "recall": round(t / (t + n), 3) if t + n else 1.0,
            "mismatches": misses}
