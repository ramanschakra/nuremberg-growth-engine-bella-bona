"""From brief to finished, checked files. python -m creative.pipeline [idea or format or idea-format] [--briefs file] [--batch name]
One automatic second try, then the ad is set aside with the reason."""
import argparse, contextlib, fcntl, hashlib, pathlib, shutil, tempfile, time, traceback
import segno, yaml
from . import briefing, checks, gallery, pictures, render, sound, writer
from .common import DATA, HERE, OUT, SETTINGS, Ledger, SpendLimit, load, now, save

PASSED, DECIDE = "passed", "a person must decide"          # both have finished files; only the first may be used without a person
BOOK = yaml.safe_load((HERE / "layouts.yaml").read_text())


class Later(Exception):
    """Not a fault: this ad has to wait for a decision. Nothing about it is lost or paid twice."""


def slots(ad): return (BOOK[ad["layout"]][ad["format"]].get("slots") or {}) | (ad.get("more_slots") or {})
def about(ad): b = BOOK[ad["layout"]]; return b[ad["format"]].get("about") or b["about"]
def missing(ad): return {k: s for k, s in slots(ad).items() if k not in ad["copy"]}


def fixed(ad):
    """Words that never change in this form, such as "Kollege 1". Neither the brief nor the AI writes them."""
    return {k: [x.replace("{hook}", h) for x, h in zip(v, ad["hook"])] for k, v in (BOOK[ad["layout"]][ad["format"]].get("fixed") or {}).items() if k not in ad["copy"]}


def picture_cost(ad, batch_ads):
    """Every picture's price, shared by the ads that use it."""
    made, usd = load(pictures.LIB / "made.json", {}), 0
    for p in BOOK[ad["layout"]].get("pictures", []):
        n = sum(p in BOOK[a["layout"]].get("pictures", []) for a in batch_ads); usd += (made.get(p) or {}).get("usd", 0) / max(1, n)
    return round(usd, 6)


def sources(ad):
    if ad.get("picture"): return (ad.get("plan") or {}).get("picture_by") or "?"
    made = load(pictures.LIB / "made.json", {})
    return ", ".join(sorted({(made.get(p) or {}).get("source", "?") for p in BOOK[ad["layout"]].get("pictures", [])})) or "drawn in code"


def draw(studio, ad, w, dest, tmp):
    """-> (files, problems, one picture for the AI look). Knows formats, not ideas."""
    fmt, lay = ad["format"], ad["layout"]; spec = BOOK[lay][fmt]; lay = BOOK[lay].get("file", lay); bad, files, shots, text = [], [], [], []
    data = dict(spec.get("data") or {}, palette=ad["palette"], city=ad["city"], clip=ad["clip"] and (HERE.parent / ad["clip"]).as_uri(), picture=ad.get("picture") and pathlib.Path(ad["picture"]).as_uri())
    f, name = SETTINGS["formats"][fmt], ad["id"]
    if fmt == "notice":
        data["qr"] = segno.make(briefing.link(ad, "print"), error="m").png_data_uri(scale=8, border=0)
        a4 = tmp / "a4.png"; b = studio.png(lay, "a4", w, data, a4, scale=2); text += b; bad += checks.pages("a4", b, w=w)
        studio.pdf(lay, "a4", w, data, dest / f"{name}-a4.pdf"); files.append(dest / f"{name}-a4.pdf"); shots.append(a4)
        render.sheet([a4], dest / f"{name}-a4-preview.jpg", 1123)
    if fmt in ("image", "notice"):
        p = dest / f"{name}.png"; b = studio.png(lay, spec["pages"][-1], w, data, p); text += b; bad += checks.pages("square", b, w=w); files.append(p); shots.append(p)
    if fmt in ("carousel", "document", "chat"):
        size = dict(carousel="square", document="page", chat="tall")[fmt]; seen = []
        for i, pg in enumerate(spec["pages"], 1):
            p = dest / f"{name}-{i}.png"; b = studio.png(lay, pg, w, data, p); seen += b; text += b; files.append(p); shots.append(p)
            bad += [f"page {i}: {x}" for x in checks.pages(size, b, ("ai",), w)]
        if w["brand"]["text"] not in " ".join(b["text"] for b in seen): bad.append("missing: " + w["brand"]["text"])
        if fmt != "chat":
            big = []
            for i, pg in enumerate(spec["pages"], 1): big.append(tmp / f"big{i}.png"); studio.png(lay, pg, w, data, big[-1], scale=2)
            render.pages_to_pdf(big, dest / f"{name}.pdf"); files.append(dest / f"{name}.pdf")
    if fmt in ("video", "audio"):
        cue = briefing.timing(spec["timing"], w)[0] if "timing" in spec else dict(script=[[k, ad["speaker"] if who == "voice" else who, sound.say(w[k]["text"]), after] for k, who, after in spec["script"]]) if "script" in spec else briefing.TIMING[lay][fmt]; wav = tmp / "sound.wav"; tr = None
        if fmt == "audio":
            tr, caps, levels = sound.for_audio(cue["script"]); data |= dict(captions=caps, levels=levels, seconds=round(len(tr) / sound.SR, 2)); secs = data["seconds"]
        else:
            data |= cue; secs = cue["seconds"]
            if cue.get("voice") or cue.get("sounds"): tr, late = sound.for_video(cue); bad += late
        spots = [round((a + b) / 2, 2) for a, b, *_ in data["captions"]] + ([secs - .6] if fmt == "video" else [])
        still = tmp / "stills"; still.mkdir(exist_ok=True)
        silent = dest / f"{name}.mp4" if fmt == "video" else tmp / "silent.mp4"
        for t, b in studio.video(lay, spec["pages"][0], w, data, secs, f["fps"], silent, spots, still):
            text += b; bad += [f"at {t:.1f} s: {x}" for x in checks.pages("tall" if fmt == "video" else "square", b, ("ai",) if fmt == "video" and t < secs - 2 else ("ai", "brand"), w, still=False)]
        shots = sorted(still.glob("*.png")); files.append(silent) if fmt == "video" else None
        if tr is not None:
            sound.write(wav, tr); out = dest / (f"{name}-with-sound.mp4" if fmt == "video" else f"{name}.mp4"); render.add_sound(silent, wav, out); files.append(out)
            if fmt == "audio": render.mp3(wav, dest / f"{name}.mp3"); files.append(dest / f"{name}.mp3")
    bad += checks.files(fmt, files, render.probe)
    view = dest / f"{name}-overview.jpg"
    if len(shots) > 1: render.sheet(shots, view, 900 if len(shots) < 5 else 720)
    said = " ".join(b["text"] for b in text)
    return files, list(dict.fromkeys(bad)), said, (view if len(shots) > 1 else shots[0]), (shots[-1] if fmt == "notice" else shots[0])


def make(studio, ad, dest, ledger, done, batch_ads, ai=True):
    """One ad with one second try. -> its record for the manifest."""
    tries, why, rank, drafts, began = [], [], None, [], time.time(); ledger.ad = f"{dest.name}/{ad['id']}"
    rec = dict(id=ad["id"], idea=ad["idea"], format=ad["format"], persona=ad["persona"], city=ad["city"], layout=ad["layout"], palette=ad["palette"], at=now())
    def end(state, files=(), notes=(), w=None, print_=None, view=None):
        h = ad["hook"] or ["", ""]
        return rec | dict(state=state, reasons=why, history=tries, notes=list(notes), hook=briefing.city_words(h[0], ad["city"]), hook_en=briefing.city_words(h[1], ad["city"]), hook_ranking=rank, facts=rec.get("facts", []),
                          files=[p.name for p in files], view=view and view.name, post=briefing.post_text(ad), post_en=briefing.post_text(ad, "en"), link=briefing.link(ad), print=print_, platform=SETTINGS["formats"][ad["format"]]["platform"],
                          picture_source=sources(ad), call_to_action=briefing.cta(ad)["de"], version=rec.get("version", ""), usd_text=ledger.cost(ledger.ad), usd_pictures=0 if ad.get("brief") else picture_cost(ad, batch_ads),
                          **(dict(proof=dict(brief=ad["brief"], engine=ad["plan"], fixed=sorted(given), wrote={k: v for k, v in ad["copy"].items() if k not in given}, drafts=drafts), seconds=round(time.time() - began + ad.get("plan_seconds", 0), 1)) if ad.get("brief") else {}))
    why = checks.brief(ad)
    if why: return end("blocked by checks")
    if not ad["hook"]: ad["hook"], rank = writer.hooks(ad, ledger, BOOK[ad["layout"]]["about"] + " " + BOOK[ad["layout"]].get("hook", ""))
    ad["fixed_keys"] = set(f := fixed(ad)); ad["copy"] = f | ad["copy"]; given, complaints = dict(ad["copy"]), []
    for attempt in range(1, ad.get("tries", 2) + 1):
        need = missing(ad) if attempt == 1 else {}
        if attempt > 1:       # rewrite only what was refused; if nothing can be rewritten there is nothing to try again
            open_slots = {k: s for k, s in slots(ad).items() if k not in given}
            need = {k: open_slots[k] for k in dict.fromkeys(k for k, _ in complaints) if k in open_slots} or open_slots
            if not need: break
            ad["copy"] = {k: v for k, v in ad["copy"].items() if k not in need}
        if need: ad["copy"] |= writer.texts(ad, about(ad), need, ledger, [f"{k}: {x}" for k, x in complaints])
        if "post_line" in ad["copy"]: ad["primary_text"] = ad["copy"]["post_line"]
        w = briefing.words(ad); post = briefing.post_text(ad)
        complaints = checks.words(ad, w, post) + [(k, f"{len(ad['copy'][k][0])} characters, at most {s['max']}") for k, s in slots(ad).items() if k in ad["copy"] and k not in given and len(ad["copy"][k][0]) > s["max"] * 1.1]
        spec = BOOK[ad["layout"]][ad["format"]]
        if "timing" in spec: complaints += briefing.timing(spec["timing"], w)[1]
        own = {k: v for k, v in ad["copy"].items() if k not in given}; complaints += checks.company(own | (dict(hook=ad["hook"]) if rank else {}))
        if ad.get("brief"): complaints += checks.copied({k: v[0] for k, v in ad["copy"].items() if k not in given and not (slots(ad).get(k) or {}).get("label")}, ad["others"]())          # a label has a fixed wording, "Stellenausschreibung" belongs to nobody
        notes = []
        if not complaints:
            with tempfile.TemporaryDirectory() as d:
                files, bad, said, view, first = draw(studio, ad, w, dest, pathlib.Path(d))
                rec["version"] = hashlib.sha256((said + post).encode()).hexdigest()[:12]
                rec["facts"] = [k for k in briefing.FACTS if f"fact_{k}" in w and w[f"fact_{k}"]["text"] in said]
                bad += checks.too_similar(ad, briefing.city_words(ad["hook"][0], ad["city"]), fp := checks.fingerprint(first), done)
                complaints, open_ = [("layout", b) for b in bad], []
                if not bad and ai:
                    seen = checks.look(ad, {k: x for k, x in w.items() if x["text"] in said} | dict(post=dict(text=post, en="", kind="post")), view, ledger)
                    complaints = [(p["text_key"], "AI look: " + p["what"]) for p in seen if p["blocks"]]; notes = [p["what"] for p in seen if not p["blocks"] and p["kind"] != "implied promise"]; open_ = [p["what"] for p in seen if p["kind"] == "implied promise" and not p["blocks"]]
            if not complaints:
                why = checks.undecided(ad, w) or [f"AI look: {x}" for x in open_] or ([] if ai else ["the final AI look was switched off for this ad"])
                return end(DECIDE if why else PASSED, files, notes, w, fp, view)
        tries.append([f"{k}: {x}" for k, x in complaints]); drafts.append(dict(refused=tries[-1], texts={k: ad["copy"][k][0] for k in need if k in ad["copy"]}))
    why = tries[-1]
    away = dest / "set-aside"; away.mkdir(exist_ok=True)
    for p in dest.glob(ad["id"] + "[-.]*"): shutil.move(p, away / p.name)
    return end("blocked by checks", [], [])


@contextlib.contextmanager
def locked(dest):
    with open(DATA / f"{dest.name}.lock", "w") as f: fcntl.flock(f, fcntl.LOCK_EX); yield


def keep(dest, rec):
    """Adds one record. Several runs may work on different ideas of the same batch at once."""
    with locked(dest):
        recs = {r["id"]: r for r in load(dest / "batch.json", [])} | {rec["id"]: rec}; save(dest / "batch.json", list(recs.values()))
    return recs


def money(name, recs, ledger):
    """Where every cent of the ledger went. An ad's own calls include its refused tries and earlier versions. -> (parts, total)"""
    e = ledger.entries().values(); own = {f"{name}/{r['id']}" for r in recs}; shared = sum(r.get("usd_pictures", 0) for r in recs)
    parts = {"these ads, own AI calls": sum(x["usd"] for x in e if x.get("ad") in own), "these ads, pictures": shared, "other batches and single briefs": sum(x["usd"] for x in e if x.get("ad") and x["ad"] not in own),
             "tests and early work, not recorded per ad": sum(x["usd"] for x in e if not x.get("ad")) - shared}
    return {k: round(v, 6) for k, v in parts.items()}, ledger.spent()


def summary(recs, briefs, stopped=None, usd=None, **_):
    """The whole run in seven numbers."""
    n = lambda *s: sum(r["state"] in s for r in recs)
    return dict(briefs=briefs, passed=n(PASSED), a_person_must_decide=n(DECIDE), failed=n("blocked by checks", "failed"), not_made_yet=briefs - len(recs), minutes=round(sum(r.get("seconds", 0) for r in recs) / 60, 1),
                usd=round(usd if usd is not None else sum(r.get("usd_text", 0) + r.get("usd_pictures", 0) for r in recs), 4), sent_back=sum(len(r.get("history") or []) for r in recs), stopped=stopped)


def _back(old, safe):
    """A technical failure never costs the earlier version."""
    for p in old:
        if (safe / (p.parent.name + "~" + p.name)).exists(): shutil.move(safe / (p.parent.name + "~" + p.name), p)
    shutil.rmtree(safe, ignore_errors=True)


def run(only=None, briefs=None, name=None, ai=True, ledger=None, flat=None, prepare=None):
    """briefs: a file, or a batch that is already read. flat and prepare are used by the automatic run: ads that are only briefs so far, and what designs them."""
    batch = dict(briefs) if isinstance(briefs, dict) else briefing.read(briefs and pathlib.Path(briefs)); batch["batch"] = name or batch["batch"]
    ledger, dest = ledger or Ledger(), OUT / batch["batch"]; dest.mkdir(parents=True, exist_ok=True)
    everything = flat[0] if flat else list(briefing.ads(batch)); todo = flat[1] if flat else [a for a in briefing.ads(batch, only)]; single = isinstance(briefs, dict) and not flat; stopped, waiting = None, []
    recs = {r["id"]: r for r in load(dest / "batch.json", [])}
    with render.Studio() as s:
        for ad in todo:
            old = [*dest.glob(ad["id"] + "[-.]*"), *dest.glob("set-aside/" + ad["id"] + "[-.]*")]; safe = pathlib.Path(tempfile.mkdtemp())
            for p in old: shutil.move(p, safe / (p.parent.name + "~" + p.name))          # kept until the new version is there
            try:
                if prepare: ledger.ad = f"{dest.name}/{ad['id']}"; prepare(ad, recs)
                rec = make(s, ad, dest, ledger, [r for r in recs.values() if r["state"] in (PASSED, DECIDE) and r["id"] != ad["id"] and (r["idea"] == ad["idea"] or not single)], everything, ai)
            except Later as e: _back(old, safe); waiting.append(f"{ad['id']}: {e}"); print("WAITING", ad["id"], e, flush=True); continue
            except SpendLimit as e:
                _back(old, safe); print("STOPPED:", e, flush=True); stopped = str(e)
                if single: recs = keep(dest, dict(id=ad["id"], idea=ad["idea"], format=ad["format"], persona=ad["persona"], state="failed", reasons=[str(e)], files=[], at=now(), hook=(ad["hook"] or [""])[0]))          # the form must say why nothing came
                break
            except Exception as e:
                traceback.print_exc(limit=-2); _back(old, safe); before = recs.get(ad["id"])
                if before and before["state"] in (PASSED, DECIDE): print("FAILED, the earlier version stays:", ad["id"], e, flush=True); continue
                rec = dict(id=ad["id"], idea=ad["idea"], format=ad["format"], persona=ad["persona"], state="failed", reasons=[str(e)[:300]], files=[], at=now(), hook=(ad["hook"] or [""])[0])
            shutil.rmtree(safe, ignore_errors=True); recs = keep(dest, rec)
            if rec["state"] in (PASSED, DECIDE):          # one brief, several formats: they tell the same story, and it is paid for once
                for b in todo if not flat else ():
                    if b["idea"] == ad["idea"]: b["hook"] = b["hook"] or ad["hook"]; b["copy"] = {k: v for k, v in ad["copy"].items() if k in missing(b)} | b["copy"]
            print(rec["state"].upper(), rec["id"], "; ".join(rec["reasons"]) or "", "| notes: " + "; ".join(rec["notes"]) if rec.get("notes") else "", flush=True)
    ledger.ad = None
    with locked(dest):
        recs = {r["id"]: r for r in load(dest / "batch.json", [])}
        for r in recs.values(): r["usd_text"] = ledger.cost(f"{dest.name}/{r['id']}")          # also right after a crash
        save(dest / "batch.json", list(recs.values())); shown = [recs[a["id"]] for a in everything if a["id"] in recs] if not single else list(recs.values())[::-1]          # single briefs: all of them, newest first
        shown = [r for r in shown if all((dest / f).exists() for f in [*r.get("files", []), r.get("view") or "."])]          # another run may be redrawing one; that run writes the gallery again
        gallery.write(dest, shown, money(dest.name, shown, ledger), dict(title=batch.get("title"), briefs=len(everything), stopped=stopped, waiting=waiting, usd=sum(e["usd"] for e in ledger.entries().values() if str(e.get("ad")).startswith(dest.name + "/")) if flat else None) | (batch.get("note") or {}))
    print(f"spent in Build 3 so far: ${ledger.spent():.3f} of ${ledger.limit:.2f}")
    return list(recs.values())


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("only", nargs="?"); a.add_argument("--briefs"); a.add_argument("--batch"); a.add_argument("--no-ai-look", action="store_true")
    x = a.parse_args(); run(x.only, x.briefs, x.batch, not x.no_ai_look)
