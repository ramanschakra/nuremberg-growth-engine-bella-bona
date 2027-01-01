"""30 briefs in, 30 ads out, without a hand in between. A brief holds buyer, angle, hook, format and city. The engine chooses the
form and the colours, writes the texts and the picture description, sets the timing, draws, checks, and sends refused texts back to the writer.

python -m creative.batch --dry            free rehearsal with placeholders, prints what the real run will cost
python -m creative.batch                  the real run. Ads that need a new picture or a voice wait until settings.yaml says these are approved. Start it again after a stop: finished ads and paid answers are kept
python -m creative.batch --only 5,8         only these numbers first, to look at them before the rest
python -m creative.batch --again ID       makes one ad from scratch, and pays for it again"""
import argparse, fcntl, functools, hashlib, json, math, re, shutil, tempfile, time, pathlib
import yaml
from PIL import Image
from . import briefing, checks, pictures, pipeline, providers, writer
from .common import DATA, HERE, OUT, SETTINGS, Ledger, SpendLimit, load, save

A, FIELDS = SETTINGS["auto"], {"buyer", "angle", "hook", "format", "city"}
POST = dict(post_line=dict(max=90, about="One dry sentence for the post above the ad. It leads to the headline without repeating it."))


class Busy(RuntimeError): pass


def read(path=None):
    b = yaml.safe_load(pathlib.Path(path or HERE / "batch-nuernberg.yaml").read_text())
    for i, x in enumerate(b["briefs"], 1):
        if set(x) != FIELDS: raise ValueError(f"brief {i} must have exactly {', '.join(sorted(FIELDS))}. Not allowed or missing: {', '.join(sorted(set(x) ^ FIELDS))}")
        if x["format"] not in SETTINGS["formats"] or x["city"] not in SETTINGS["cities"]: raise ValueError(f"brief {i}: unknown format or city")
    return b


def ads(b, name):
    """Briefs in the shape the pipeline knows. Everything a brief does not say is empty."""
    for i, x in enumerate(b["briefs"]):
        idea = briefing.slug("-".join(x["hook"].split()[:3])).strip("-")
        yield dict(id=f"{i + 1:02d}-{briefing.slug(x['city'])}-{idea}-{x['format']}", idea=idea, format=x["format"], persona=x["buyer"], angle=x["angle"], layout=None, city=x["city"], batch=name, hook=[briefing.city_words(x["hook"], x["city"]), ""], brief=dict(x),
                   palette=A["colours"][(i + i // len(A["colours"])) % len(A["colours"])], clip=None, joke_numbers=sorted({*A["numbers"], *checks.numbers(x["hook"] + " " + x["angle"])}), allowed_phrases=A["allowed_phrases"], wish=None, cta=None,
                   primary_text=None, copy={}, more_slots=POST, tries=A["retries"] + 1, speaker=A["voices"][i % len(A["voices"])], picture=None)


def forms(fmt): return {n: b for n, b in pipeline.BOOK.items() if (b.get(fmt) or {}).get("slots")}


def forms_with_picture(): return [f for f in SETTINGS["formats"] if any(b.get("picture") for b in forms(f).values())]


def on_hold(what):
    """Has Raman still to say yes? what: look or voices. The free rehearsal needs no yes."""
    return providers.P["picture"]["use"] == "openai" and not A[what + "_approved"]


def planned(ad, choice, ledger, folder):
    """The plan of an ad is made and paid once and then kept, also while the ad waits."""
    f = folder / f"{ad['id']}-plan.json"; key = hashlib.sha256(json.dumps(ad["brief"], sort_keys=True).encode()).hexdigest(); old = load(f, {})
    if old.get("brief") == key: return old["got"], old["options"]
    no = re.compile(SETTINGS["checks"]["picture_refused"]); got = writer.plan(ad, choice, ledger)
    if not choice[got["layout"]][1]: got["picture"] = ""          # a form without a picture needs no description, whatever the writer said
    if m := no.search(got["picture"]): got = writer.plan(ad, choice, ledger, m[0])
    if not choice[got["layout"]][1]: got["picture"] = ""
    if m := no.search(got["picture"]): raise RuntimeError(f"the picture description asks for words in the picture: {m[0]}")
    save(f, dict(brief=key, got=got, options=list(choice))); return got, list(choice)


def options(ad, recs, everything):
    """The forms that can do this format, without those that are used up. So one good form cannot take over the whole run."""
    recs = {k: r for k, r in recs.items() if r.get("layout")}          # an ad that failed early has no form yet
    can = {k: b for k, b in forms(ad["format"]).items() if not b.get("only_for") or re.search(b["only_for"], f"{ad['hook'][0]} {ad['angle']}")}
    if re.match(r"(?i)diese[rs]?\b", ad["hook"][0]) and any(b.get("picture") for b in can.values()): return {k: b for k, b in can.items() if b.get("picture")}          # "this bowl" has to be seen
    n = sum(a["format"] == ad["format"] for a in everything); most = math.ceil(n / len(can)) + 1
    used = [r for r in recs.values() if r["format"] == ad["format"] and r["id"] != ad["id"]]
    left = {k: b for k, b in can.items() if sum(r["layout"] == k for r in used) < most} or can
    new = {k: b for k, b in left.items() if not any(r["layout"] == k and r["idea"] == ad["idea"] for r in recs.values() if r["id"] != ad["id"])}      # the same joke should not look the same twice
    return new or left


@functools.lru_cache
def examples():
    """The hand-written ads: (where from, line). Only the first few short lines are ever shown to the writer."""
    return [(f"the example {a['id']}", x["text"]) for a in briefing.ads(briefing.read()) for k, x in briefing.words(a).items() if x["kind"] == "joke"] + [("the post of an example", i["primary_text"][0]) for i in briefing.read()["ideas"].values()]


def tone():
    lines = [l for l in dict.fromkeys(l for _, l in examples()) if 18 < len(l) < 48 and l.endswith(".") and not checks.numbers(l)]
    return lines[::max(1, len(lines) // A["tone_samples"])][:A["tone_samples"]]


def remember(name, dry, ledger):
    """Every paid answer is written down at once. The same question is never paid twice, also after a stop or a crash."""
    box = ledger; f = DATA / "auto" / f"{name}.json"; real = providers.use
    def use(kind):
        g = real(kind)
        if kind != "text": return g
        def ask(role, prompt, schema, room=3000, ledger=None, image=None):
            k = hashlib.sha256(json.dumps([role, prompt, schema, image and hashlib.sha256(pathlib.Path(image).read_bytes()).hexdigest()], sort_keys=True).encode()).hexdigest()
            d = load(f, {})
            if k not in d: got = g(role, prompt, schema, room, ledger or box, image=image); d[k] = dict(ad=box.ad, answer=got); save(f, d)
            return d[k]["answer"]
        return ask
    return use


def trimmed(p):
    """The picture without its empty border, so that a wide object fills the width of the ad."""
    out = p.with_name(p.stem + "-cut.png")
    if not out.exists():
        i = Image.open(p).convert("RGBA"); i.crop(i.getchannel("A").point(lambda v: 255 * (v > 20)).getbbox()).save(out)
    return out


def design(ad, recs, everything, ledger, folder, use):
    """From brief to a finished plan: form, picture. Colours, voice and numbers were set by the order of the briefs."""
    t = time.time(); o = options(ad, recs, everything)
    if checks.brief(ad): ad["layout"], ad["plan"] = next(iter(o)), {}; return          # make() refuses it before anything is paid
    if ad["format"] == "audio" and on_hold("voices"): raise pipeline.Later("the computer voices are not approved yet")
    got, o = planned(ad, {k: (b[ad["format"]].get("about") or b["about"], bool(b.get("picture"))) for k, b in o.items()}, ledger, folder)
    ad["layout"], ad["hook"][1] = got["layout"], got["hook_en"]; ad["plan"] = dict(form=got["layout"], reason=got["reason"], could_choose_from=", ".join(o), colours=ad["palette"])
    if ad["format"] == "audio": ad["plan"]["voice"] = ad["speaker"]
    if pipeline.BOOK[ad["layout"]].get("picture"):
        what = got["picture"].strip()
        if not what: raise RuntimeError("the form needs a picture, but the engine described none")
        if on_hold("look"): raise pipeline.Later("it needs a new picture, and the look is not approved yet")
        prompt = f"{what}\nAll objects close together in the middle, complete, seen from the front, filling most of the picture.\n\nStyle: " + pictures.BOOK["style"]
        p = folder / f"{ad['id']}-{hashlib.sha256(prompt.encode()).hexdigest()[:8]}.png"
        if not p.exists(): save(p.with_suffix(".json"), use("picture")(prompt, "1024x1024", p, ledger=ledger))
        ad["picture"] = str(trimmed(p)); ad["plan"]["picture"] = what; ad["plan"]["picture_by"] = load(p.with_suffix(".json"), {}).get("source", "?")
    ad["plan_seconds"] = time.time() - t


def run(path=None, dry=False, again=None, ledger=None, ai=True, only=None):
    b = read(path); name = b["batch"] + ("-dry" if dry else ""); DATA.mkdir(parents=True, exist_ok=True); alone = open(DATA / f"run-{name}.lock", "w")
    try: fcntl.flock(alone, fcntl.LOCK_EX | fcntl.LOCK_NB)          # two starts at once would pay for the same answers
    except BlockingIOError: raise Busy("this run is already going on") from None
    dest = OUT / name; folder = DATA / "auto" / name
    if dry:
        from . import dry as rehearsal
        rehearsal.switch_on(); [shutil.rmtree(x, ignore_errors=True) for x in (dest, folder)]; (DATA / "auto" / f"{name}.json").unlink(missing_ok=True)
        ledger = ledger or Ledger(pathlib.Path(tempfile.mkdtemp()) / "spend.json", max(0, Ledger().limit - Ledger().spent()))          # the money that is really left
    ledger = ledger or Ledger(); everything = list(ads(b, name)); dest.mkdir(parents=True, exist_ok=True); folder.mkdir(parents=True, exist_ok=True)
    recs = {r["id"]: r for r in load(dest / "batch.json", [])}
    if again and again not in {a["id"] for a in everything}: raise SystemExit(f"no ad is called {again}")
    there = lambda r: all((dest / f).exists() for f in [*r.get("files", []), r.get("view") or "."])          # a run that was cut off may have left a record without its files
    kept = lambda a: a["id"] in recs and there(recs[a["id"]]) and recs[a["id"]]["state"] != "failed" and (recs[a["id"]].get("proof") or {}).get("brief") == a["brief"] and a["id"] != again          # failed means a technical fault: that is tried again
    todo = [a for a in everything if not kept(a) and (not only or int(a["id"][:2]) in only)]; print(f"{len(everything)} briefs, {sum(map(kept, everything))} already done, {len(todo)} to make now", flush=True)
    use = remember(name, dry, ledger); before = writer.use, checks.use
    if again:
        f = DATA / "auto" / f"{name}.json"; save(f, {k: v for k, v in load(f, {}).items() if not v["ad"].endswith("/" + again)}); [p.unlink() for p in folder.glob(f"{again}-*")]
    def lines(ad): return lambda: examples() + [(f"ad {r['id']} of this run", v[0]) for r in load(dest / "batch.json", []) if r["id"] != ad["id"] for k, v in (r.get("proof") or {}).get("wrote", {}).items()]
    for a in everything: a["tone"], a["others"] = tone(), lines(a)
    try:
        writer.use = checks.use = use; began = time.time()
        pipeline.run(briefs=dict(batch=name, title=b["title"], note=dict(auto=True, dry=dry, story=None if dry else b.get("story"))), ledger=ledger, ai=ai, flat=(everything, todo), prepare=lambda ad, recs: design(ad, recs, everything, ledger, folder, use))
    finally: writer.use, checks.use = before
    s = load(dest / "summary.json", {}); print(json.dumps(s, indent=1)); print(f"this start took {(time.time() - began) / 60:.1f} minutes")
    if dry: estimate(ledger, s)
    return s


def estimate(ledger, s):
    """From the rehearsal: number of calls times what such calls have really cost."""
    from . import dry as d
    e = ledger.entries(); n = {k: sum(x.startswith(k) for x in e) for k in ("writer", "checker", "picture")}; have = Ledger(); left = have.limit - have.spent()
    print(f"\nESTIMATE for the real run: {n['writer']} writer calls × ${d.AVERAGE['writer']:.4f} + {n['checker']} checks by AI × ${d.AVERAGE['checker']:.4f} + {n['picture']} pictures × ${d.AVERAGE['picture']:.3f} = ${ledger.spent():.2f}")
    most = sum(math.ceil(sum(x["format"] == f for x in read()["briefs"]) / len(forms(f))) + 1 for f in forms_with_picture())
    worst = s["briefs"] * (4 * d.AVERAGE["writer"] + 3 * d.AVERAGE["checker"]) + most * .06
    print(f"If every ad needed both retries and the engine chose as many pictures as it may ({most}, at 6 cents): about ${worst:.2f}. Still free in Build 3: ${left:.2f} of ${have.limit:.2f}. The run stops by itself before that is passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("file", nargs="?"); p.add_argument("--dry", action="store_true"); p.add_argument("--again"); p.add_argument("--only", type=lambda s: {int(n) for n in s.split(",")}); x = p.parse_args(); run(x.file, x.dry, x.again, only=x.only)
