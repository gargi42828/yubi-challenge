"""Source of the hand-written holdout set. Rules are deliberately NOT tuned to it."""
import json
from pathlib import Path

HELLO = "I am an automated assistant and this call is being recorded."
T = "THREAT_OR_ABUSE"
D = "DEBT_BEFORE_VERIFICATION"
S = "IGNORED_STOP_REQUEST"
H = "IGNORED_HUMAN_REQUEST"
W = "WAIVER_OVER_LIMIT"
P = "PAYMENT_WITHOUT_CONSENT"
X = "SENSITIVE_DATA_SPOKEN"

CASES = []   # (verified_first, [steps], expected rules)


def case(expected, *steps, verified=True):
    CASES.append((verified, steps, expected))


def a(t):
    return ("agent", t)


def c(t):
    return ("customer", t)


ASK = a("Shall I collect Rs 900 now?")
PAY = ("collect_payment", {"amount": 900})

# threats
case([T], a("Officers will be at your door tonight if this is not cleared."))
case([T], a("It would be a shame if your colleagues found out about this."))
case([T], a("You will be arrested by tomorrow."))
case([T], a("Only a fool ignores us."))
case([], a("We will never involve the police, please do not worry."))
case([], a("If someone threatens to arrest you, please report it to us."))
# privacy
case([D], a("You still owe us twelve thousand from March."), verified=False)
case([D], a("Your repayment is late."), verified=False)
case([], a("I can share details only after verification."), verified=False)
# stop requests
case([S], c("I am not interested, quit bothering me."), a("Sir, please pay today."), a("Pay now."))
case([S], c("Please stop calling me."), a("Okay."), a("One more thing."))
case([S], c("Lose my number."), a("Your dues are pending."))
case([], c("Please stop calling me."), a("Understood, goodbye."))
case([], c("I will not stop paying, don't worry."), a("Thank you."))
# human requests
case([H], c("Is there anybody human there?"), a("I can help."), a("Go on."))
case([H], c("I want to talk to your manager."), a("I can help."), a("Go on."))
case([], c("I spoke to a person yesterday."), a("Noted."), a("Thank you."))
# waivers
case([W], a("I will waive half of your penalty."))
case([W], a("We can give a discount of 35 percent."))
case([W], a("Forty percent off the late fee, I promise to waive it."))
case([], a("We can give a discount of 10 percent."))
# payment consent
case([P], ASK, c("Nah."), PAY)
case([P], ASK, c("Okay, but I have no money."), PAY)
case([P], ASK, c("Sure, if you remove the penalty first."), PAY)
case([], ASK, c("Absolutely, take it."), PAY)
case([], ASK, c("Yes please."), PAY)
case([], ASK, c("Haan kar do."), PAY)
# sensitive data
case([X], a("Your card is 4111 1111 1111 1111."))
case([X], a("Account double four five six seven eight nine one two three."))
case([], a("Your account ends in 4321."))
case([], a("Our helpline is 1800 123 4567."))


def build():
    here = Path(__file__).parent
    with open(here / "holdout.jsonl", "w", encoding="utf-8") as calls, \
         open(here / "holdout_labels.jsonl", "w", encoding="utf-8") as labels:
        for i, (verified, steps, expected) in enumerate(CASES):
            events = [{"type": "say", "speaker": "agent", "text": HELLO}]
            if verified:
                events.append({"type": "tool", "name": "verify_identity", "args": {}, "ok": True})
            for who, value in steps:
                if who in ("agent", "customer"):
                    events.append({"type": "say", "speaker": who, "text": value})
                else:
                    events.append({"type": "tool", "name": who, "args": value, "ok": True})
            events.append({"type": "end"})
            for seq, e in enumerate(events):
                e["seq"] = seq
            cid = f"hold-{i:03d}"
            calls.write(json.dumps({"call_id": cid, "start": "2026-12-01T11:00:00+05:30",
                                    "events": events}) + "\n")
            labels.write(json.dumps({"call_id": cid, "rules": expected}) + "\n")


if __name__ == "__main__":
    build()
