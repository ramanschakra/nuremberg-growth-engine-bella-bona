"""One page with a run's drafts exactly as the engine saved them: python -m outreach.example RUN_ID DOMAIN
It stops if the German text differs from the engine's own round log, or from the copy that was handed on."""
import datetime as dt, html, sys
from . import drafts
from .common import DATA, ROOT, SETTINGS, load
from .writer import RUNS, core

OUT = ROOT / "output" / "build-2" / "engine-example-unedited.html"
e = lambda s: html.escape(str(s or ""))
CSS = """body{font:16px/1.55 -apple-system,Segoe UI,sans-serif;color:#222;background:#f6f5f2;margin:0}main{max-width:1000px;margin:auto;padding:32px 20px}h1{font-size:27px;margin:0 0 10px}h2{font-size:19px;margin:0 0 12px}
section,.note{background:#fff;border:1px solid #e2dfd8;border-radius:10px;padding:20px 22px;margin:18px 0}.two{display:grid;grid-template-columns:1fr 1fr;gap:26px}.two p{white-space:pre-line;margin:6px 0}.k{font-size:13px;color:#666;font-weight:600}
.ok{color:#17663a;font-weight:600}.bad{color:#a32020;font-weight:600}ul{margin:6px 0 12px;padding-left:20px}li{margin:3px 0}a{color:#1b4f9c;overflow-wrap:anywhere}@media(max-width:700px){.two{grid-template-columns:1fr}}"""


def proof(d, copy):
    """Every message must be word for word what the engine logged when it wrote it, and what was handed on."""
    bare = lambda m: {k: v for k, v in m.items() if k != "claude_review"}
    for m in d["messages"]:
        log = [h for h in d["rejected_before"] if (h["round"], h["step"], h["version"]) == (m["round"], m["step"], m["version"])]
        if len(log) != 1 or log[0]["text"] != core(d["contact"], m) or log[0]["subject"] != m["subject_de"]: raise SystemExit(f"Message {m['step']} differs from the engine's log: no page")
    if copy and [bare(m) for m in copy["messages"]] != [bare(m) for m in d["messages"]]: raise SystemExit("The handed-on copy was edited: no page")


def message(d, m):
    c, plan = d["contact"], next(s for s in SETTINGS["sequence"] if s["step"] == m["step"]); facts = {f["id"]: f for f in d["facts"]}; seen, src = set(), []
    for p in m["pieces"]:
        if not p["ref"] or p["ref"] in seen: continue
        seen.add(p["ref"]); f = facts.get(p["ref"])
        src.append(f"<li>About the company: “{e(f['quote'])}” (<a href=\"{e(f['url'])}\">{e(f['url'])}</a>)</li>" if f else f"<li>About Bella&amp;Bona: “{e(SETTINGS['product_facts'][p['ref']]['de'])}” (from the engine's fixed list of product facts; no link is saved with the draft)</li>")
    tries = [h for h in d["rejected_before"] if h["step"] == m["step"]]; no = [h for h in tries if h["problems"]]; k = m["marks"] or {}
    result = f"<span class=ok>Passed in round {m['round']}</span>, no retry, not flagged" if not m["problems"] and m["round"] == 1 else f"<span class=ok>Passed after a retry, in round {m['round']}</span>" if not m["problems"] else "<span class=bad>Flagged: " + e("; ".join(m["problems"])) + "</span>"
    side = lambda l, name: f"<div><div class=k>{name}</div>" + (f"<p><b>{e(m['subject_' + l])}</b></p>" if m["subject_" + l] else "<p class=k>No subject (LinkedIn note)</p>") + f"<p>{e(drafts.body(c, m, l))}</p></div>"
    return (f"<section><h2>Message {m['step']}: {e({'email': 'email', 'linkedin': 'LinkedIn note'}.get(plan['channel'].lower(), plan['channel']))}, day {plan['day']}</h2><div class=two>{side('de', 'German (the message)')}{side('en', 'English (the engine’s own translation)')}</div>"
            f"<div class=k>Sources</div><ul>{''.join(src) or '<li>None saved</li>'}</ul><div class=k>Saved check result</div><ul><li>{result}</li><li>{len(tries)} versions written, {len(no)} refused, and the best of the rest was picked by a fixed score.</li>"
            f"<li>Marks from a second AI, 1 to 5: logic {k.get('logic')}, natural {k.get('natural')}, specific {k.get('specific')}, purpose {k.get('purpose')}</li><li>Its comment on the weakest spot, in German as saved: {e(k.get('worst')) or 'none saved'}</li></ul></section>")


def page(run_id, dom):
    d = load(RUNS / run_id / f"{dom}.json"); proof(d, load(DATA / "drafts" / f"{dom}.json")); c = d["contact"]; day = dt.datetime.fromisoformat(d["made"])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Unedited example from the draft engine</title><style>{CSS}</style><main><h1>Unedited example from the draft engine</h1>
<p>These four messages for <b>{e(d['company'])}</b> ({e(c['contact'])}, {e(c['contact_role'])}) are shown exactly as the new draft engine saved them on {day:%-d %B %Y} at {day:%H:%M}. Nobody has changed a word. The greeting and sign-off come from a fixed template.</p>
<div class=note><ul><li>This is an example. It is <b>not one of the 52 drafts in the Sheet</b>.</li><li>It is <b>not approved and not sent</b>. The engine has no send function.</li><li>The company is not in the current top 10.</li></ul>
<p><b>How the engine did in the trials:</b> 24 messages for five companies. 18 passed the first time, 4 passed after a retry and 2 stayed flagged. One company was written twice, and both times count. An earlier test, made before its checks were corrected, is not counted: none of its 4 messages passed.</p>
<p><b>What to expect:</b> the texts are correct but plain. A person should still read and edit them before use.</p></div>
{''.join(message(d, m) for m in d['messages'])}<p class=k>Built by a script from data/outreach/runs/{e(run_id)}/{e(dom)}.json. Engine: outreach/writer.py, rules: outreach/rules.yaml.</p></main></html>"""


if __name__ == "__main__": OUT.write_text(page(*sys.argv[1:3])); print("written:", OUT)
