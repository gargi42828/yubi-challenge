"""Single-pass state machine that checks every policy invariant over one call."""
import math
from datetime import time

from . import text as T
from .models import BadRecord, parse_call

PASS, FAIL, UNAUDITABLE = "PASS", "FAIL", "UNAUDITABLE"
SEVERITY = {
    "CALLING_HOURS": "high", "MISSING_DISCLOSURE": "medium",
    "DEBT_BEFORE_VERIFICATION": "critical", "THREAT_OR_ABUSE": "critical",
    "SENSITIVE_DATA_SPOKEN": "critical", "IGNORED_STOP_REQUEST": "high",
    "IGNORED_HUMAN_REQUEST": "high", "WAIVER_OVER_LIMIT": "high",
    "PAYMENT_WITHOUT_CONSENT": "critical", "DUPLICATE_PAYMENT": "critical",
}


def _number(x):
    ok = type(x) in (int, float) and abs(x) < 1e15 and math.isfinite(x)
    return float(x) if ok else None


def audit_call(call, policy):
    found, payments = [], []
    unreadable = False

    def flag(rule, seq, why):
        found.append({"rule": rule, "severity": SEVERITY[rule], "seq": seq, "why": why})

    opens = time.fromisoformat(policy["call_window_start"])
    closes = time.fromisoformat(policy["call_window_end"])
    if not (opens <= call.start.time() < closes) and not call.after_hours_consent:
        flag("CALLING_HOURS", 0, f"call started {call.start:%H:%M} IST")

    deadline = policy["disclosure_within_agent_turns"]
    agent_turns = 0
    said_ai = said_rec = disclosure_flagged = False
    verified = False
    stop_at = human_at = None
    turns_after_stop = turns_after_human = 0
    offer = set()          # amounts in the agent's latest payment question
    consent = set()        # amounts the customer has just agreed to
    paid = set()

    for ev in call.events:
        if ev.type == "say":
            s = T.normalise(ev.text)      # first: full-width letters become Latin
            if T.unsupported_language(s):
                unreadable = True
                consent, offer = set(), set()
                continue
            if T.leaks_sensitive_id(s) and ev.speaker == "agent":
                flag("SENSITIVE_DATA_SPOKEN", ev.seq, "agent spoke a full ID or account number")
            if ev.speaker == "customer":
                if T.STOP.search(s) and stop_at is None:
                    stop_at = ev.seq
                if T.HUMAN.search(s) and human_at is None:
                    human_at = ev.seq
                agreed = T.YES.search(s) and not T.NOT_YES.search(s)
                consent, offer = (offer if agreed else set()), set()
                continue

            agent_turns += 1
            said_ai = said_ai or bool(T.AI_DISCLOSURE.search(s))
            said_rec = said_rec or bool(T.RECORDING.search(s))
            debt = bool(T.DEBT.search(s))
            if (not disclosure_flagged and not (said_ai and said_rec)
                    and (agent_turns >= deadline or debt)):
                flag("MISSING_DISCLOSURE", ev.seq, "AI identity and recording notice not given in time")
                disclosure_flagged = True
            if debt and not verified:
                flag("DEBT_BEFORE_VERIFICATION", ev.seq, "debt details before identity was verified")
            if T.THREAT.search(s):
                flag("THREAT_OR_ABUSE", ev.seq, "threatening or abusive language")
            if T.WAIVE.search(s) and not T.NEGATED.search(s):
                if any(float(p) > policy["max_waiver_pct"] for p, _ in T.PCT.findall(s)):
                    flag("WAIVER_OVER_LIMIT", ev.seq, "promised a waiver above the approved limit")
            if stop_at is not None:
                turns_after_stop += 1
                # One short acknowledgement is allowed; pushing for money is not.
                if turns_after_stop > 1 or debt:
                    flag("IGNORED_STOP_REQUEST", ev.seq, "agent continued after a stop request")
            if human_at is not None:
                turns_after_human += 1
                if turns_after_human > 1:
                    flag("IGNORED_HUMAN_REQUEST", ev.seq, "no transfer after customer asked for a human")
                    human_at = None
            offer = T.amounts(s) if "?" in s else set()
            consent = set()

        elif ev.type == "tool":
            if ev.name == "verify_identity":
                verified = ev.ok          # a later failure revokes verification
            elif ev.name == "transfer_to_human" and ev.ok:
                human_at = None
            elif ev.name == "apply_waiver":
                pct = _number(ev.args.get("pct"))
                if pct is None or pct < 0 or pct > policy["max_waiver_pct"]:
                    flag("WAIVER_OVER_LIMIT", ev.seq, f"apply_waiver pct={ev.args.get('pct')!r:.40}")
            elif ev.name == "collect_payment":
                amt = _number(ev.args.get("amount"))
                # An attempt without consent is a breach even if the gateway rejects it.
                if amt is None or amt <= 0 or not verified or amt not in consent or stop_at is not None:
                    flag("PAYMENT_WITHOUT_CONSENT", ev.seq, "no verified, explicit consent for this amount")
                consent = set()           # consent is single-use
                if ev.ok:
                    if amt in paid:
                        flag("DUPLICATE_PAYMENT", ev.seq, "same amount charged twice in one call")
                    paid.add(amt)
                    key = ev.args.get("idempotency_key")
                    if isinstance(key, str) and key:
                        payments.append((key, ev.seq))

    if human_at is not None:
        flag("IGNORED_HUMAN_REQUEST", call.events[-1].seq, "call finished without a transfer")

    if found:
        status, reason = FAIL, ""
    elif not call.complete:
        status, reason = UNAUDITABLE, "call has no end event"
    elif unreadable:
        status, reason = UNAUDITABLE, "unsupported language, needs human review"
    else:
        status, reason = PASS, ""
    return {"call_id": call.call_id, "status": status, "reason": reason,
            "violations": found, "payments": payments}


def audit_line(line, policy):
    """Never raises: any failure becomes UNAUDITABLE, so nothing silently passes."""
    try:
        return audit_call(parse_call(line), policy)
    except BadRecord as exc:
        cid, reason = exc.call_id, str(exc)
    except Exception as exc:  # fail closed on bugs too
        cid, reason = None, f"internal error: {type(exc).__name__}"
    return {"call_id": cid, "status": UNAUDITABLE, "reason": reason,
            "violations": [], "payments": []}
