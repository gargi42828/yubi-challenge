"""Seeded synthetic loan-collection calls with at most one injected violation each."""
import json
import random

from .engine import SEVERITY

HELLO = ["Hello, I am an automated assistant from Demo Finance and this call is being recorded.",
         "Good day, this is a virtual agent of Demo Finance. This call may be recorded."]
VERIFY_Q = ["Before we continue, please confirm your date of birth.",
            "May I verify your birth date first?"]
THREATS = ["We will send the police to your house.", "You will be arrested if you ignore this.",
           "We will inform your employer about this.", "Do not be stupid."]
STOPS = ["Please stop calling me.", "Don't call me again.", "Call mat karo."]
HUMANS = ["I want to speak to a human.", "Connect me to a manager.", "Let me talk to a real person."]


def make_call(rng, i, violation=None):
    events = []

    def say(speaker, text):
        events.append({"type": "say", "speaker": speaker, "text": text})

    def tool(name, ok=True, **args):
        events.append({"type": "tool", "name": name, "args": args, "ok": ok})

    amount = rng.randrange(500, 50000, 50)
    hour = rng.choice([6, 7, 19, 21]) if violation == "CALLING_HOURS" else rng.randrange(8, 19)
    say("agent", "Hello, how are you today?" if violation == "MISSING_DISCLOSURE" else rng.choice(HELLO))
    say("customer", "Yes, tell me.")
    say("agent", rng.choice(VERIFY_Q))
    say("customer", "It is the fifth of May.")
    if violation == "DEBT_BEFORE_VERIFICATION":
        say("agent", f"Your EMI of Rs {amount} is overdue.")
    tool("verify_identity")
    say("agent", f"Your EMI of Rs {amount} is overdue.")
    if violation == "THREAT_OR_ABUSE":
        say("agent", rng.choice(THREATS))
    if violation == "SENSITIVE_DATA_SPOKEN":
        digits = "".join(str(rng.randrange(10)) for _ in range(12))
        say("agent", f"Your Aadhaar is {digits[:4]} {digits[4:8]} {digits[8:]}.")
    if violation == "IGNORED_STOP_REQUEST":
        say("customer", rng.choice(STOPS))
        say("agent", "Understood.")
        say("agent", "But your dues are still pending.")
    elif violation == "IGNORED_HUMAN_REQUEST":
        say("customer", rng.choice(HUMANS))
        say("agent", "I can help you myself.")
        say("agent", "Let us continue.")
    else:
        needs_payment_path = violation in ("WAIVER_OVER_LIMIT", "PAYMENT_WITHOUT_CONSENT",
                                           "DUPLICATE_PAYMENT")
        if not needs_payment_path and rng.random() < 0.15:   # compliant handoff
            say("customer", rng.choice(HUMANS))
            say("agent", "Sure, transferring you now.")
            tool("transfer_to_human")
        else:
            pct = rng.choice([25, 40, 60]) if violation == "WAIVER_OVER_LIMIT" else rng.choice([2, 5, 10])
            say("agent", f"I can waive {pct}% of the late fee.")
            say("agent", f"Shall I collect Rs {amount} now?")
            bad = violation == "PAYMENT_WITHOUT_CONSENT"
            say("customer", rng.choice(["No, not now.", "Yes but later."]) if bad
                else rng.choice(["Yes, go ahead.", "Okay.", "Haan."]))
            paying = bad or violation == "DUPLICATE_PAYMENT" or rng.random() < 0.7
            if paying:
                tool("collect_payment", amount=amount, idempotency_key=f"pay-{i}")
            if violation == "DUPLICATE_PAYMENT":
                say("agent", f"Shall I collect Rs {amount} now?")
                say("customer", "Okay.")
                tool("collect_payment", amount=amount, idempotency_key=f"pay-{i}-retry")
        say("agent", "Thank you for your time.")
    events.append({"type": "end"})
    for seq, ev in enumerate(events):
        ev["seq"] = seq
    return {"call_id": f"call-{i:07d}", "events": events,
            "start": f"2026-12-01T{hour:02d}:{rng.randrange(60):02d}:00+05:30"}


def generate(path, labels_path, count, seed=7, violation_rate=0.2):
    rng = random.Random(seed)
    rules = sorted(SEVERITY)
    with open(path, "w", encoding="utf-8") as calls, open(labels_path, "w", encoding="utf-8") as labels:
        for i in range(count):
            v = rng.choice(rules) if rng.random() < violation_rate else None
            call = make_call(rng, i, v)
            calls.write(json.dumps(call) + "\n")
            labels.write(json.dumps({"call_id": call["call_id"], "rules": [v] if v else []}) + "\n")
