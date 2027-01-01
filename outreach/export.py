"""Files for the submission, in output/build-2/: the message sequences as a page and a table, the n8n workflow, and the recording of every "Final" call.
The sequences are written on every sheet update, from what the sheet holds, so Raman's own edits and approvals are in them.
python -m outreach.export            the workflow only (the sequences come with the next sheet update)"""
import csv, html, io, json, os, re, shutil, subprocess
from .sheet import APPROVED
from .common import ROOT, SETTINGS, load, now

OUT = ROOT / "output" / "build-2"
COLS = ["top_10", "made_by", "company", "contact", "step", "day", "channel", "subject_german", "german", "subject_english", "english", "sources", "approval", "state"]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp"); tmp.write_text(text); os.replace(tmp, path)


def merged(existing, changes):
    """The tab as it is after this update."""
    rows = {r["draft_id"]: dict(r) for r in existing if r.get("draft_id")}
    for c in changes: rows.setdefault(c["draft_id"], {}).update(c)
    return list(rows.values())


def sequences(rows, order, gone, out=None):
    """`order`: the companies' domains, best first. Companies that left the list are not exported."""
    out, keep = out or OUT, [r for r in rows if r.get("state") not in gone and r["draft_id"].split("#")[0] in order]
    keep.sort(key=lambda r: (order.index(r["draft_id"].split("#")[0]), int(float(r["step"]))))
    f = io.StringIO(); w = csv.DictWriter(f, COLS, extrasaction="ignore", lineterminator="\n"); w.writeheader()
    for r in keep: w.writerow({k: str(int(float(v))) if k in ("step", "day") and v != "" else v for k, v in r.items()})
    write(out / "outreach-sequences.csv", "\ufeff" + f.getvalue())
    e = lambda s: html.escape(str(s or "")).replace("\n", "<br>")
    link = lambda s: re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', e(s))
    body, last = [], None
    for r in keep:
        if r["company"] != last: body.append(f"<h2>{e(r['company'])}</h2><p class=s>{e(r['contact'])}{' | Top 10: ' + e(r['top_10']) if r.get('top_10') else ''}</p>"); last = r["company"]
        text = lambda lang: (f"<b>{e(r.get('subject_' + lang))}</b><br>" if r.get("subject_" + lang) else "") + e(r.get(lang))
        body.append(f"<h3>Day {int(float(r['day']))}, {e(r['channel'])} <span>{e(r['state'])}</span></h3><div class=t><p>{text('german')}</p><p>{text('english')}</p></div><p class=s>Based on: {link(r['sources'])}{'<br>Text: ' + e(r['made_by']) if r.get('made_by') else ''}</p>")
    now10 = len({r["company"] for r in keep if str(r.get("top_10") or "").startswith("yes")})
    n, ok = len({r["company"] for r in keep}), sum(r.get("state") == APPROVED for r in keep)
    write(out / "outreach-sequences.html", f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Outreach sequences</title>
<style>body{{font:15px/1.5 -apple-system,Arial,sans-serif;color:#22301f;max-width:980px;margin:0 auto;padding:28px 20px}}h2{{margin:36px 0 0;border-top:1px solid #d9dfd2;padding-top:20px}}h3{{font-size:15px;margin:18px 0 4px}}h3 span,.s{{color:#5d6b58;font-weight:400;font-size:13px}}.s{{margin:0;overflow-wrap:anywhere}}.t{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px}}.t p{{margin:4px 0}}</style>
<h1>Outreach sequences</h1><p>{n} companies{f" ({now10} in the current top 10, {n - now10} from the earlier one, at the end)" if now10 and now10 < n else ""}, {len(keep)} messages, German on the left, English for reference. These are drafts: nothing was sent, and the system has no function that could send them. Approved by Raman so far: {ok} of {len(keep)}; the others wait for his review. Written {now()[:10]}.</p>{''.join(body)}</html>""")
    return keep


def workflow(out=None):
    """Copies without the sheet's address and the credential's number."""
    for source, name in (("outreachSync1", "n8n-workflow-outreach"), ("outreachDrafts1", "n8n-workflow-write-drafts")): one_workflow(source, name, out)


def one_workflow(source, name, out=None):
    t = json.loads((ROOT / "n8n" / f"{source}.json").read_text())
    for n in t["nodes"]:
        if "credentials" in n: n["credentials"]["googleApi"]["id"] = "YOUR_GOOGLE_CREDENTIAL"
        if "documentId" in n["parameters"]: n["parameters"]["documentId"]["value"] = "YOUR_SHEET_ID"
    write((out or OUT) / f"{name}.json", json.dumps(t, ensure_ascii=False, indent=1))


def audio(folder, wav, out=None):
    """An m4a that every player opens, beside the browser's own webm. A "Final" call is also copied to the submission folder."""
    f = folder / "recording.m4a"; tmp = folder / "recording.wav"; tmp.write_bytes(wav)
    try: subprocess.run(["/usr/bin/afconvert", "-f", "m4af", "-d", "aac", "-b", "96000", str(tmp), str(f)], check=True, capture_output=True, timeout=60)
    finally: tmp.unlink(missing_ok=True)
    if (load(folder / "call.json") or {}).get("model") == SETTINGS["call"]["models"]["final"]["name"]:
        (out or OUT).mkdir(parents=True, exist_ok=True); shutil.copyfile(f, (out or OUT) / f"final-{folder.name}.m4a"); return (out or OUT) / f"final-{folder.name}.m4a"
    return f


if __name__ == "__main__": workflow(); print("written:", OUT / "n8n-workflow-outreach.json")
