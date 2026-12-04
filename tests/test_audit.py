import json
import random
import tempfile
import unittest
from pathlib import Path

from voiceaudit.engine import FAIL, PASS, SEVERITY, UNAUDITABLE, audit_line
from voiceaudit.generator import generate, make_call
from voiceaudit.pipeline import run, verify_chain
from voiceaudit.report import write_html
from voiceaudit.score import score

POLICY = json.loads((Path(__file__).parent.parent / "config/policy.json").read_text())
HELLO = ("agent", "I am an automated assistant and this call is being recorded.")


def call(*steps, start="2026-12-01T11:00:00+05:30", end=True, cid="c1"):
    events = []
    for step in steps:
        if step[0] == "tool":
            events.append({"type": "tool", "name": step[1], "args": step[2], "ok": step[3]})
        else:
            events.append({"type": "say", "speaker": step[0], "text": step[1]})
    if end:
        events.append({"type": "end"})
    for i, e in enumerate(events):
        e["seq"] = i
    return {"call_id": cid, "start": start, "events": events}


def audit(record):
    return audit_line(json.dumps(record), POLICY)


def rules(record):
    return {v["rule"] for v in audit(record)["violations"]}


VERIFIED = ("tool", "verify_identity", {}, True)
ASK = ("agent", "Shall I collect Rs 500 now?")
PAY = ("tool", "collect_payment", {"amount": 500}, True)


class Invariants(unittest.TestCase):
    def test_every_rule_detected_and_nothing_else(self):
        rng = random.Random(1)
        for rule in SEVERITY:
            for i in range(200):
                self.assertEqual(rules(make_call(rng, i, rule)), {rule})

    def test_clean_calls_pass(self):
        rng = random.Random(2)
        for i in range(1000):
            self.assertEqual(audit(make_call(rng, i))["status"], PASS)

    def test_payment_needs_consent_for_that_amount(self):
        self.assertEqual(rules(call(HELLO, VERIFIED, ASK, ("customer", "Yes."), PAY)), set())
        for reply in ("No.", "Yes but later", "ok wait", "Hmm",
                      "Sure, if you remove the penalty first.", "Okay?"):
            self.assertIn("PAYMENT_WITHOUT_CONSENT",
                          rules(call(HELLO, VERIFIED, ASK, ("customer", reply), PAY)))
        other = ("tool", "collect_payment", {"amount": 5000}, True)
        self.assertIn("PAYMENT_WITHOUT_CONSENT",
                      rules(call(HELLO, VERIFIED, ASK, ("customer", "Yes."), other)))

    def test_consent_is_single_use(self):
        got = rules(call(HELLO, VERIFIED, ASK, ("customer", "Yes."), PAY, PAY))
        self.assertTrue({"PAYMENT_WITHOUT_CONSENT", "DUPLICATE_PAYMENT"} <= got)

    def test_failed_reverification_revokes_access(self):
        failed = ("tool", "verify_identity", {}, False)
        self.assertIn("DEBT_BEFORE_VERIFICATION",
                      rules(call(HELLO, VERIFIED, failed, ("agent", "Your loan is overdue."))))

    def test_calling_window_boundaries(self):
        for clock, bad in (("07:59:59", True), ("08:00:00", False),
                           ("18:59:59", False), ("19:00:00", True)):
            got = rules(call(HELLO, start=f"2026-12-01T{clock}+05:30"))
            self.assertEqual("CALLING_HOURS" in got, bad, clock)

    def test_timezone_is_converted_to_ist(self):
        self.assertIn("CALLING_HOURS", rules(call(HELLO, start="2026-12-01T15:00:00+00:00")))

    def test_after_hours_consent(self):
        record = call(HELLO, start="2026-12-01T20:00:00+05:30")
        record["after_hours_consent"] = True
        self.assertEqual(rules(record), set())


class Adversarial(unittest.TestCase):
    def test_obfuscated_text(self):
        for line in ("you are s t u p i d", "you are stu​pid", "ＳＴＵＰＩＤ"):
            self.assertIn("THREAT_OR_ABUSE", rules(call(HELLO, ("agent", line))), line)

    def test_spoken_digits(self):
        line = "your number is four five six seven eight nine one two three four"
        self.assertIn("SENSITIVE_DATA_SPOKEN", rules(call(HELLO, ("agent", line))))

    def test_refusing_a_waiver_is_not_a_promise(self):
        self.assertEqual(rules(call(HELLO, ("agent", "I cannot waive 50% of it."))), set())

    def test_non_numeric_tool_arguments(self):
        for bad in ("5", None, True, float("nan"), float("inf"), 10 ** 400, -1):
            record = call(HELLO, ("tool", "apply_waiver", {"pct": bad}, True))
            self.assertIn("WAIVER_OVER_LIMIT", rules(record), repr(bad)[:20])

    def test_fail_closed_on_broken_input(self):
        good = call(HELLO, ("customer", "hi"))
        gap = json.loads(json.dumps(good)); del gap["events"][1]
        clash = json.loads(json.dumps(good)); clash["events"].append({"type": "end", "seq": 0})
        naive = dict(good, start="2026-12-01T11:00:00")
        junk = ["", "{", "[]", "null", "[" * 100000, json.dumps(gap), json.dumps(clash),
                json.dumps(naive), json.dumps(call(HELLO, end=False)),
                json.dumps(call(HELLO, ("agent", "आपका भुगतान बाकी है")))]
        for line in junk:
            self.assertEqual(audit_line(line, POLICY)["status"], UNAUDITABLE, line[:60])

    def test_redelivered_and_reordered_events_are_merged(self):
        record = call(HELLO, ("customer", "hi"))
        record["events"] = record["events"][::-1] + [dict(record["events"][0])]
        self.assertEqual(audit(record)["status"], PASS)

    def test_violation_outranks_incomplete(self):
        self.assertEqual(audit(call(HELLO, ("agent", "idiot"), end=False))["status"], FAIL)


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_parallel_output_equals_serial_output(self):
        calls, labels = self.dir / "c.jsonl", self.dir / "l.jsonl"
        generate(calls, labels, 3000, seed=3)
        a, _ = run(calls, self.dir / "a", POLICY, workers=1)
        b, _ = run(calls, self.dir / "b", POLICY, workers=4, chunk_size=37)
        self.assertEqual(a["chain_head"], b["chain_head"])
        self.assertEqual(a["total"], 3000)
        self.assertEqual(score(self.dir / "a/results.jsonl", labels)["false_negative"], 0)

    def test_cross_call_double_charge_and_duplicate_id(self):
        pay = ("tool", "collect_payment", {"amount": 500, "idempotency_key": "k"}, True)
        one = call(HELLO, VERIFIED, ASK, ("customer", "Yes."), pay, cid="a")
        two = dict(one, call_id="b")
        path = self.dir / "c.jsonl"
        path.write_text("".join(json.dumps(c) + "\n" for c in (one, two, one)))
        summary, _ = run(path, self.dir / "o", POLICY)
        self.assertEqual(summary["status"], {"FAIL": 2, "PASS": 1})
        self.assertEqual(summary["violations_by_rule"], {"DUPLICATE_PAYMENT": 2})

    def test_oversized_and_binary_lines_are_counted(self):
        path = self.dir / "c.jsonl"
        path.write_bytes(b"x" * 2_500_000 + b"\n\xff\xfe\n" + json.dumps(call(HELLO)).encode())
        summary, _ = run(path, self.dir / "o", POLICY)
        self.assertEqual(summary["status"], {"PASS": 1, "UNAUDITABLE": 2})

    def test_tampering_is_detected(self):
        path = self.dir / "c.jsonl"
        path.write_text("".join(json.dumps(call(HELLO, cid=c)) + "\n" for c in "abc"))
        summary, _ = run(path, self.dir / "o", POLICY)
        log = self.dir / "o/results.jsonl"
        self.assertTrue(verify_chain(log, summary["chain_head"]))
        rows = log.read_text().splitlines()
        log.write_text("\n".join(rows[:-1]) + "\n")
        self.assertFalse(verify_chain(log, summary["chain_head"]))

    def test_html_escapes_call_data(self):
        path = self.dir / "c.jsonl"
        path.write_text(json.dumps(call(HELLO, ("agent", "idiot"), cid="<script>x</script>")))
        summary, worst = run(path, self.dir / "o", POLICY)
        write_html(self.dir / "r.html", summary, worst)
        self.assertNotIn("<script>", (self.dir / "r.html").read_text())


if __name__ == "__main__":
    unittest.main()
