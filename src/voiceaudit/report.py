"""Static HTML dashboard for compliance reviewers. All call data is escaped."""
from html import escape
from pathlib import Path


def write_html(path, summary, worst):
    cards = "".join(
        f"<div class=card><b>{summary['status'].get(k, 0):,}</b>{k}</div>"
        for k in ("PASS", "FAIL", "UNAUDITABLE"))
    top = max(summary["violations_by_rule"].values(), default=1)
    bars = "".join(
        f"<tr><td>{escape(r)}</td><td class=w><div class=bar style='width:{100 * n / top:.1f}%'></div></td>"
        f"<td>{n:,}</td></tr>"
        for r, n in sorted(summary["violations_by_rule"].items(), key=lambda kv: -kv[1]))
    rows = "".join(
        f"<tr><td>{escape(str(res['call_id']))}</td><td>{escape(v['rule'])}</td>"
        f"<td>{v['seq']}</td><td>{escape(v['why'])}</td></tr>"
        for res in worst for v in res["violations"])
    Path(path).write_text(f"""<!doctype html><meta charset=utf-8><title>Voice agent audit</title>
<style>body{{font:15px system-ui;max-width:900px;margin:30px auto;padding:0 16px}}
.card{{display:inline-block;border:1px solid #ccc;border-radius:8px;padding:12px 24px;margin-right:12px}}
.card b{{display:block;font-size:28px}}table{{width:100%;border-collapse:collapse}}
td,th{{border-bottom:1px solid #ddd;padding:6px;text-align:left}}.w{{width:45%}}
.bar{{height:12px;background:#c0392b;border-radius:3px}}</style>
<h1>Voice agent compliance audit</h1><p>{summary['total']:,} calls in {summary['seconds']} s</p>{cards}
<h2>Violations by rule</h2><table>{bars}</table>
<h2>Critical calls (first 50)</h2><table><tr><th>Call<th>Rule<th>Event<th>Reason</tr>{rows}</table>
<p><small>Audit chain head: {summary['chain_head']}</small></p>""", encoding="utf-8")
