"""Local demo page: python -m voiceaudit.web  (standard library only)."""
import json
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .engine import audit_line

POLICY_FILE = Path(__file__).resolve().parents[2] / "config" / "policy.json"
MAX_BODY = 200_000
HELLO = ("agent", "I am an automated assistant and this call is being recorded.")
VERIFY = ("tool", "verify_identity", {})


def _call(*steps, start="11:00"):
    events = []
    for step in steps:
        if step[0] == "tool":
            events.append({"type": "tool", "name": step[1], "args": step[2], "ok": True})
        else:
            events.append({"type": "say", "speaker": step[0], "text": step[1]})
    events.append({"type": "end"})
    rows = ",\n".join("  " + json.dumps({"seq": i, **e}) for i, e in enumerate(events))
    return f'{{"call_id": "demo-1", "start": "2026-12-01T{start}:00+05:30",\n "events": [\n{rows}\n ]}}'


SAMPLES = {
    "Good call": _call(HELLO, VERIFY, ("agent", "Shall I collect Rs 500 now?"),
                       ("customer", "Yes."), ("tool", "collect_payment", {"amount": 500})),
    "Threat": _call(HELLO, VERIFY, ("agent", "You will be arrested if you ignore this.")),
    "No consent": _call(HELLO, VERIFY, ("agent", "Shall I collect Rs 500 now?"),
                        ("customer", "No, not now."), ("tool", "collect_payment", {"amount": 500})),
    "Late night": _call(HELLO, start="22:30"),
    "Broken data": '{"call_id": "demo-1", "events": [',
}


CSS = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;font:16px/1.5 "Segoe UI",system-ui,sans-serif;color:#1e2433;background:#eef1fb}
header{text-align:center;color:#fff;padding:48px 16px 96px;background:linear-gradient(135deg,#312e81,#4f46e5 55%,#0ea5e9)}
h1{margin:14px 0 6px;font-size:clamp(28px,5vw,42px);letter-spacing:-.5px}
header p{margin:0;opacity:.9}
.tag{padding:5px 14px;border-radius:20px;background:#ffffff26;font-size:13px;letter-spacing:.5px}
main{max-width:820px;margin:-60px auto 0;padding:0 16px}
.card,.box{background:#fff;border-radius:18px;padding:26px;box-shadow:0 12px 34px #1e1b4b1f}
nav{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px}
nav a{padding:8px 18px;border-radius:22px;background:#eef2ff;color:#3730a3;text-decoration:none;font-weight:600;font-size:14px;transition:.2s}
nav a:hover,nav a:focus{background:#4f46e5;color:#fff;transform:translateY(-2px)}
label{display:block;font-weight:600;margin-bottom:8px}
textarea{width:100%;height:300px;padding:16px;border:0;border-radius:12px;background:#111827;color:#d1fae5;font:13px/1.6 Consolas,monospace;resize:vertical}
textarea:focus{outline:3px solid #818cf8}
button{width:100%;margin-top:16px;padding:14px;border:0;border-radius:12px;cursor:pointer;color:#fff;font-family:inherit;font-size:17px;font-weight:600;background:linear-gradient(90deg,#4f46e5,#0ea5e9);transition:.2s}
button:hover{filter:brightness(1.1);box-shadow:0 8px 20px #4f46e559}
.box{margin-top:22px;border-top:7px solid var(--c);animation:up .35s ease}
.box h2{display:inline-block;margin:0;padding:6px 22px;border-radius:30px;background:var(--c);color:#fff;font-size:22px;letter-spacing:1px}
.box ul{list-style:none;padding:0;margin:0}
.box li{margin-top:10px;padding:12px 16px;border-radius:10px;background:var(--bg);border-left:5px solid var(--c);overflow-wrap:anywhere}
.PASS{--c:#15803d;--bg:#ecfdf3}.FAIL{--c:#c81e1e;--bg:#fef2f2}.UNAUDITABLE{--c:#a15c07;--bg:#fffbeb}
footer{text-align:center;padding:28px;color:#6b7280;font-size:13px}
@keyframes up{from{opacity:0;transform:translateY(14px)}}
"""


def page(text="", result=None):
    links = " ".join(f'<a href="/?sample={i}">{escape(n)}</a>' for i, n in enumerate(SAMPLES))
    shown = ""
    if result:
        items = "".join(
            f"<li><b>{escape(v['rule'])}</b> ({escape(v['severity'])}, event {v['seq']}): "
            f"{escape(v['why'])}</li>" for v in result["violations"])
        note = result["reason"] or ("" if items else "No rule violation was detected.")
        shown = (f"<div class='box {result['status']}'><h2>{result['status']}</h2>"
                 f"<p>{escape(note)}</p><ul>{items}</ul></div>")
    return f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Voice Call Safety Checker</title>
<style>{CSS}</style>
<header><span class=tag>AI voice agent compliance</span>
<h1>Voice Call Safety Checker</h1>
<p>Pick a sample or paste one call as JSON, then press Check.</p></header>
<main><section class=card><nav>{links}</nav>
<form method=post action="/#result"><label for=call>Call record</label>
<textarea id=call name=call required spellcheck=false>
{escape(text)}</textarea>
<button>Check call &rarr;</button></form></section>{shown}</main>
<footer>10 safety rules &middot; runs only on your computer</footer></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, code=200):
        data = body.encode("utf-8", errors="replace")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/":
            return self._send("Not found", 404)
        pick = parse_qs(url.query).get("sample", ["0"])[0]
        texts = list(SAMPLES.values())
        index = {str(i): i for i in range(len(texts))}.get(pick, 0)
        self._send(page(texts[index]))

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._send("Bad request", 400)
        if not 0 <= size <= MAX_BODY:
            return self._send("Call is too large", 413)
        form = parse_qs(self.rfile.read(size).decode("ascii", errors="replace"))
        text = form.get("call", [""])[0]
        policy = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
        self._send(page(text, audit_line(text, policy)))

    def log_message(self, *args):
        pass


def main(port=8000):
    # 127.0.0.1 only: the demo has no login, so it must not be reachable from the network.
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Open http://127.0.0.1:{port} in your browser. Press Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
