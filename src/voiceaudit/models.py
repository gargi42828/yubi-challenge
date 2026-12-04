"""Strict parsing of call records. Anything we cannot trust raises BadRecord."""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
TOOLS = {"verify_identity", "collect_payment", "apply_waiver", "transfer_to_human"}


class BadRecord(ValueError):
    def __init__(self, reason, call_id=None):
        super().__init__(reason)
        self.call_id = call_id


@dataclass(frozen=True)
class Event:
    seq: int
    type: str            # "say" | "tool" | "end"
    speaker: str = ""    # "agent" | "customer" (say only)
    text: str = ""
    name: str = ""       # tool name
    args: dict = None
    ok: bool = False     # tool succeeded


@dataclass(frozen=True)
class Call:
    call_id: str
    start: datetime                  # converted to IST
    after_hours_consent: bool
    events: tuple
    complete: bool                   # an "end" event closed the call


def _need(cond, reason, call_id=None):
    if not cond:
        raise BadRecord(reason, call_id)


def _event(raw, cid):
    _need(isinstance(raw, dict), "event is not an object", cid)
    seq, kind = raw.get("seq"), raw.get("type")
    _need(type(seq) is int and seq >= 0, "bad seq", cid)
    if kind == "say":
        speaker, text = raw.get("speaker"), raw.get("text")
        _need(speaker in ("agent", "customer"), "unknown speaker", cid)
        _need(isinstance(text, str), "text is not a string", cid)
        return Event(seq, kind, speaker=speaker, text=text)
    if kind == "tool":
        name, args, ok = raw.get("name"), raw.get("args", {}), raw.get("ok")
        _need(isinstance(name, str) and name in TOOLS, "unknown tool", cid)
        _need(isinstance(args, dict), "args is not an object", cid)
        _need(type(ok) is bool, "tool result missing", cid)
        return Event(seq, kind, name=name, args=args, ok=ok)
    _need(kind == "end", "unknown event type", cid)
    return Event(seq, kind)


def parse_call(line):
    try:
        raw = json.loads(line)
    except (ValueError, RecursionError):
        raise BadRecord("invalid JSON") from None
    _need(isinstance(raw, dict), "record is not an object")
    cid = raw.get("call_id")
    _need(isinstance(cid, str) and cid.strip(), "missing call_id")
    try:
        start = datetime.fromisoformat(raw["start"])
        _need(start.tzinfo is not None, "start has no timezone", cid)
        start = start.astimezone(IST)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        if isinstance(exc, BadRecord):
            raise
        raise BadRecord("bad start time", cid) from None
    consent = raw.get("after_hours_consent", False)
    _need(type(consent) is bool, "consent flag is not a boolean", cid)
    items = raw.get("events")
    _need(isinstance(items, list) and items, "no events", cid)

    # Telephony pipelines redeliver and reorder. Identical copies are merged;
    # two different events with one seq, or a gap, means evidence is unreliable.
    by_seq = {}
    for item in items:
        ev = _event(item, cid)
        old = by_seq.get(ev.seq)
        _need(old is None or old == ev, "conflicting duplicate seq", cid)
        by_seq[ev.seq] = ev
    order = sorted(by_seq)
    _need(order == list(range(order[0], order[0] + len(order))) and order[0] == 0,
          "missing events (gap in seq)", cid)
    events = tuple(by_seq[s] for s in order)
    ends = [i for i, e in enumerate(events) if e.type == "end"]
    _need(not ends or ends == [len(events) - 1], "events after call end", cid)
    return Call(cid, start, consent, events, bool(ends))
