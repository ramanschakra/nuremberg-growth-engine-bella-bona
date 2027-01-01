"""manifest.csv for the sheet and gallery.html for the eyes. The gallery needs nothing else: small previews are inside it, the videos lie beside it."""
import base64, csv, html, io
from PIL import Image
from .common import now, save

DECIDE = "a person must decide"
COLUMNS = ["id", "state", "idea", "persona", "format", "platform", "hook", "hook_en", "post", "post_en", "call_to_action", "facts", "check_result", "notes", "picture_source", "cost_usd", "files", "link"]


def row(r):
    return dict(id=r["id"], state=r["state"], idea=r["idea"], persona=r["persona"], format=r["format"], platform=r.get("platform", ""), hook=r.get("hook", ""), hook_en=r.get("hook_en", ""), post=r.get("post", ""), post_en=r.get("post_en", ""), call_to_action=r.get("call_to_action", ""),
                facts=", ".join(r.get("facts") or []), check_result="passed" if r["state"] == "passed" else ("A PERSON MUST DECIDE: " if r["state"] == DECIDE else "REFUSED: ") + "; ".join(r["reasons"]), notes="; ".join(r.get("notes") or []), picture_source=r.get("picture_source", ""),
                cost_usd=round(r.get("usd_text", 0) + r.get("usd_pictures", 0), 5), files=", ".join(r["files"]), link=r.get("link", ""))


def thumb(path, w):
    im = Image.open(path).convert("RGB"); im.thumbnail((w, 1400)); b = io.BytesIO(); im.save(b, "JPEG", quality=84); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def card(dest, r):
    e, f = html.escape, r["files"]; made = proof(r, dest.name.endswith("-dry"))
    if r["state"] not in ("passed", DECIDE): return f'<article class="no"><div class="why"><b>Stopped by the checks</b><ul>{"".join(f"<li>{e(x)}</li>" for x in r["reasons"])}</ul></div><h3>{e(r["hook"] or r["id"])}</h3><p class="m">{e(r["persona"])} · {e(r["format"])}</p>{made}</article>'
    vids, pngs = [x for x in f if x.endswith(".mp4")], [x for x in f if x.endswith(".png")]
    if vids:
        poster = thumb(dest / r["view"], 1400) if r["format"] == "audio" else None
        media = "".join(f'<figure><video controls playsinline preload="metadata" src="{e(v)}"></video><figcaption>{"with sound" if "sound" in v or r["format"] == "audio" else "silent, with captions"}</figcaption></figure>' for v in vids)
    else:
        if r["format"] == "notice": pngs = pngs + [r["id"] + "-a4-preview.jpg"]
        media = "".join(f'<figure><img loading="lazy" src="{thumb(dest / p, 720)}" alt="{e(r["hook"])}"></figure>' for p in pngs)
    links = " · ".join(f'<a href="{e(x)}">{e(x.replace(r["id"], "").strip("-.") or x)}</a>' for x in f)
    return f'''<article data-f="{e(r["format"])}" data-p="{e(r["persona"])}"><div class="media {e(r["format"])}">{media}</div>{f'<p class="ask"><b>Not passed: a person must decide.</b> {e("; ".join(r["reasons"]))}</p>' if r["state"] == DECIDE else ""}<h3>{e(r["hook"])}</h3><p class="en">{e(r["hook_en"])}</p>
<p class="m">{e(r["persona"])} · {e(r["format"])} · {e(r["platform"])}</p><details><summary>Post text, facts, cost</summary><p>{e(r["post"]).replace(chr(10), "<br>")}</p><p class="en">{e(r["post_en"]).replace(chr(10), "<br>")}</p><p class="m">Facts used: {e(", ".join(r["facts"]))}<br>Checks: {e(row(r)["check_result"])}{(". To consider: " + e("; ".join(r["notes"]))) if r["notes"] else ""}<br>Cost: ${r["usd_text"] + r["usd_pictures"]:.4f} · {e(r["picture_source"])}<br>{links}</p></details>{made}</article>'''


def proof(r, dry=False):
    """What came from the brief, what the engine and the AI did, and what was sent back."""
    e, p = html.escape, r.get("proof")
    if not p: return ""
    li = lambda d: "".join(f"<li><b>{e(str(k))}</b>: {e(v[0] if isinstance(v, list) else str(v))}</li>" for k, v in d.items() if v)
    back = "".join(f"<li>Try {i}: {e('; '.join(d['refused']))}<br><i>{e(' / '.join(d['texts'].values()))}</i></li>" for i, d in enumerate(p["drafts"], 1)) or "<li>nothing, the first version was accepted</li>"
    return f"""<details><summary>How it was made: {r["seconds"]:.0f} s, ${r["usd_text"] + r["usd_pictures"]:.4f}, sent back {len(p["drafts"])} times</summary><p>The brief gave:</p><ul>{li(p["brief"])}</ul><p>The engine chose:</p><ul>{li(p["engine"])}</ul><p>{"Placeholders, where the AI will write" if dry else "The AI wrote"}:</p><ul>{li(p["wrote"])}</ul><p>Sent back by the checks:</p><ul>{back}</ul><p class="m">Always the same in this form: {e(", ".join(p["fixed"]) or "nothing")}. Result: {e(row(r)["check_result"])}</p></details>"""


def write(dest, recs, money=None, about=None):
    from .pipeline import summary
    about = about or {}; head = html.escape(about.get("title") or f"Batch {dest.name}"); s = summary(recs, about.get("briefs", len(recs)), about.get("stopped"), about.get("usd"))
    if about.get("auto"):
        save(dest / "summary.json", s); cells = [("briefs in", s["briefs"]), ("passed", s["passed"]), ("a person must decide", s["a_person_must_decide"]), ("failed", s["failed"]), ("not made yet", s["not_made_yet"]), ("sent back to the writer", s["sent_back"]), ("minutes", s["minutes"]), ("cost, estimated" if about.get("dry") else "cost", f"${s['usd']:.3f}")]
        head += ("</h1><p class='ask'><b>FREE REHEARSAL.</b> All texts and pictures are placeholders. No AI was asked and nothing was paid.</p>" if about.get("dry") else "</h1>") + (f"<p>{html.escape(about['story'])}</p>" if about.get("story") else "") + "<table><tr>" + "".join(f"<th>{v}</th>" for _, v in cells) + "</tr><tr>" + "".join(f"<td>{k}</td>" for k, _ in cells) + "</tr></table>" + (f"<p class='ask'>Stopped: {html.escape(s['stopped'])}</p>" if s["stopped"] else "") + (f"<details><summary>{len(about['waiting'])} ads wait for a decision</summary><ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in about["waiting"]) + "</ul></details>" if about.get("waiting") else "") + "<h1>"
    with (dest / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, COLUMNS); w.writeheader(); w.writerows(row(r) for r in recs)
    ok = [r for r in recs if r["state"] == "passed"]; ask = [r for r in recs if r["state"] == DECIDE]; no = [r for r in recs if r["state"] not in ("passed", DECIDE)]; seen = [r for r in recs if r in ok or r in ask]
    ideas = "".join(f'<section><div class="row">{"".join(card(dest, r) for r in seen if r["idea"] == i)}</div></section>' for i in dict.fromkeys(r["idea"] for r in seen))
    spent = f'<details><summary>{"Estimate, nothing was paid" if about.get("dry") else "What this has cost"}: ${money[1]:.3f} in total</summary><p class="m">{"<br>".join(f"{k}: ${v:.4f}" for k, v in money[0].items())}<br>All of it adds up to the ledger: ${money[1]:.4f}</p></details>' if money else ""
    (dest / "gallery.html").write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ads: {html.escape(dest.name)}</title><style>
body{{font:16px/1.45 Figtree,system-ui,sans-serif;color:#1D0505;background:#f4f4ef;margin:0;padding:36px 4vw}}h1{{font-size:34px;letter-spacing:-.02em;margin:0 0 4px}}h2{{margin:60px 0 10px}}.m,.en{{color:#5c5350;font-size:14px;margin:3px 0}}h3{{margin:12px 0 0;font-size:18px;line-height:1.2}}
.row{{display:flex;flex-wrap:wrap;gap:34px;margin-top:38px;align-items:flex-start}}article{{flex:0 1 auto;max-width:100%}}.media{{display:flex;gap:10px;overflow-x:auto;max-width:min(1150px,92vw)}}figure{{margin:0;flex:none}}figcaption{{font-size:13px;color:#5c5350}}img,video{{display:block;height:400px;border-radius:6px;background:#ddd}}.video video{{height:560px}}article>h3,article>p,details{{max-width:560px}}details{{margin-top:8px;font-size:14px}}.no{{background:#fff;padding:18px 20px;border-left:6px solid #8A1A12;max-width:460px}}.why{{color:#8A1A12}}table{{border-collapse:collapse;margin:14px 0}}th{{font-size:30px;text-align:left;padding:0 26px 0 0}}td{{font-size:14px;padding:0 26px 0 0;color:#5c5350}}.ask{{background:#FEACCF;padding:10px 14px;margin:10px 0}}ul{{margin:6px 0;padding-left:18px}}</style>
<h1>{head}</h1><h1>{len(ok)} {"placeholder" if about.get("dry") else "finished"} ads{f", {len(ask)} waiting for a person to decide" if ask else ""}</h1><p class="m">Batch {html.escape(dest.name)}, {now()[:16].replace("T", " ")}. Nothing has been published. All scenes are invented, every ad says it was made with AI.</p>{spent}{ideas}{"<h2>Stopped by the checks</h2><div class=row>" + "".join(card(dest, r) for r in no) + "</div>" if no else ""}</html>''')
