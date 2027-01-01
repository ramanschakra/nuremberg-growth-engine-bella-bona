"""The gate. Every function returns a list of reasons; any reason stops the ad. Word rules come from Build 2's settings, so both builds tell the truth in the same way."""
import csv, difflib, functools, re
from PIL import Image
from .common import FACT_NUMBERS, FACTS, NEVER, ROOT, SETTINGS, b2
from . import briefing
from .providers import use

C = SETTINGS["checks"]


def brief(ad):
    """Before anything is spent: does the brief itself ask for something we must not do?"""
    asked = " ".join(str(x) for x in [ad["angle"], *(ad["hook"] or []), ad.get("wish") or ""]); h = ad["hook"] and ad["hook"][0]
    return [f"the brief {why}" for why, rx in C["brief_refused"].items() if re.search(rx, asked)] + ([f"the hook in the brief: {r}" for _, r in words(ad, dict(hook=dict(text=briefing.city_words(h, ad["city"]), en="", kind="joke"))) + (company(dict(hook=[h, ""])) if not ad["copy"] else [])] if h else []) + (["the hook in the brief has no words in it"] if h and not re.search(r"\w{2}", h) else [])          # no rewriting helps if the brief itself breaks a rule


@functools.lru_cache
def lead_names():
    """Company names from Build 1. None of them may ever turn up in an ad."""
    f, names = ROOT / b2.SETTINGS["source"]["csv"], set()
    if f.exists():
        for r in csv.DictReader(f.open(encoding="utf-8-sig")):
            n = re.sub(r"\b(GmbH|AG|SE|KG|KGaA|Co\.?|&|e\.?\s?V\.?|mbH|Holding|Group|Gruppe)\b", " ", r.get("company") or r.get("Company") or "").split()
            if n and len(n[0]) > 4: names.add(" ".join(n[:2]).strip())
    return names


def numbers(s): return re.findall(r"\d+(?:[.,:]\d+)*", s)


def words(ad, w, post=""):
    """Facts only word for word, jokes without any claim, only allowed numbers, always ihr."""
    bad, allowed = [], ad.get("allowed_phrases") or []
    rules = {k: v for part in NEVER.values() for k, v in part.items() if k not in C["skip_never"]} | C["joke_refused"]
    for key, x in w.items():
        s = x["text"]
        if x["kind"] == "fact":
            if s not in [briefing.fact(f) for f in FACTS]: bad.append((key, "changes a product fact"))
            continue
        if x["kind"] != "joke": continue
        t = s
        for p in allowed: t = t.replace(p, " ")
        for lang, txt in (("", t), (" (English)", x.get("en") or "")):
            if lang and (s in allowed or key == "hook" and any(p in s for p in allowed)): continue          # the English of an allowed hook; the hook itself was read by a person
            for why, rx in rules.items():
                m = re.search(rx, txt)
                if m: bad.append((key, f"{why}{lang}: \"{m.group(0).strip()}\""))
        for n in numbers(t):
            if n not in ad["joke_numbers"] and n not in FACT_NUMBERS: bad.append((key, f"number {n} is not in the brief"))
        bad += [(key, r) for r in address(t, ad["format"] == "chat")]
        bad += [(key, f"names a company from the lead list: {n}") for n in lead_names() if re.search(rf"\b{re.escape(n)}\b", s)]
    if post:
        if ad["city"] not in post: bad.append(("post", "the post text does not name the city"))
        bad += [("post", r) for r in address(post, False)]
    return bad


def undecided(ad, w):
    """The brief or the ad is about something the fact list is silent on. Readers may take it as a promise, or as a limit, so a person has to say yes."""
    said = " ".join(str(x) for x in [ad["angle"], ad.get("wish") or "", *(x["text"] for x in w.values() if x["kind"] == "joke")])
    return [f"it is about {what} (\"{m.group(0).strip()}\"), and the fact list does not say whether Bella&Bona covers that" for what, rx in C["person_decides"].items() if (m := re.search(rx, said))]


def company(texts):
    """texts: key -> [German, English] that no person wrote. The company and prices are for the fact list alone, so no invented price or promise can hide in a joke."""
    return [(k, f"{why}: \"{m.group(0)}\"") for k, v in texts.items() for why, rx in C["ai_refused"].items() if (m := re.search(rx, " / ".join(v)))]


def _plain(s): return re.findall(r"[a-zäöüß0-9]+", s.lower())


def copied(texts, others):
    """texts: what the AI wrote, key -> German. others: [(where from, line)]. The examples show the tone, their lines are taken."""
    c, bad = SETTINGS["auto"]["copies"], []; others = [(o, _plain(l)) for o, l in others]
    for k, s in texts.items():
        a = _plain(s); n = c["words_in_a_row"]; runs = {tuple(a[i:i + n]) for i in range(len(a) - n + 1)}
        if len("".join(a)) < c["letters"]: continue            # "Ich auch." belongs to nobody
        for o, b in others:
            if len("".join(b)) >= c["letters"] and (difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio() >= c["same"] or runs & {tuple(b[i:i + n]) for i in range(len(b) - n + 1)}): bad.append((k, f"too close to a line from {o}: \"{' '.join(b)}\"")); break
    return bad


def address(s, chat=False):
    """ihr/euer to the reader. 'Sie' for a she at the start of a sentence has to be allowed in the brief."""
    bad = []
    if re.search(r"\bSie\b|\b(Ihnen|Ihre[nmrs]?)\b|(?<=[a-zäöüß,] )Ihr\b", s): bad.append("says Sie instead of ihr")
    if not chat and re.search(r"(?i)\b(du|dich|dir|dein\w*)\b", s): bad.append("says du instead of ihr")
    return bad


def pages(size, boxes, need=("ai", "brand"), w=None, still=True):
    """What the browser measured: does the text fit, is it big enough, can it be read?"""
    bad, texts = [], " ".join(b["text"] for b in boxes)
    for b in boxes:
        q = b["text"][:40]
        if b["over"] > 2: bad.append(f"text does not fit by {b['over']} px: \"{q}\"")
        if not b["joke"] and b["px"] < C["min_text_px"][size]: bad.append(f"text too small ({b['px']} px): \"{q}\"")
        want = C["contrast"]["large" if b["px"] >= C["contrast"]["large_from_px"] and b["weight"] >= 600 else "normal"]
        if b["contrast"] < want: bad.append(f"hard to read, contrast {b['contrast']}: \"{q}\"")
        s = C["tall_safe"]
        if size == "tall" and not b["joke"] and (b["y"] < s["top"] or b["y"] + b["h"] > s["bottom"] or b["x"] < s["side"] or b["x"] + b["w"] > 1080 - s["side"]): bad.append(f"text where the app puts its buttons: \"{q}\"")
    for i, a in enumerate(boxes if still else []):          # in moving pictures things may pass over each other
        for b in boxes[i + 1:]:
            if any(_cross(p, q) for p in _lines(a) for q in _lines(b)): bad.append(f"texts overlap: \"{a['text'][:30]}\" and \"{b['text'][:30]}\"")
    for n in need:
        if w and w[n]["text"] not in texts: bad.append(f"missing: {w[n]['text']}")
    return list(dict.fromkeys(bad))


def _lines(b):
    """Line by line, because two sentences in one paragraph share a box. A line's box is taller than its letters, so a fifth goes at the top and bottom."""
    return [(x, y + .2 * h, w, .6 * h) if w > h else (x + .2 * w, y, .6 * w, h) for x, y, w, h in b.get("lines") or [(b["x"], b["y"], b["w"], b["h"])]]


def _cross(p, q):
    x, y = min(p[0] + p[2], q[0] + q[2]) - max(p[0], q[0]), min(p[1] + p[3], q[1] + q[3]) - max(p[1], q[1])
    return x > 0 and y > 0 and x * y > .12 * min(p[2] * p[3], q[2] * q[3])


def files(fmt, paths, info=None):
    """The finished files, read back from disk."""
    f, bad = SETTINGS["formats"][fmt], []
    for p in paths:
        if not p.exists() or not p.stat().st_size: bad.append(f"{p.name} is missing"); continue
        mb = p.stat().st_size / 1e6
        if mb > f["max_mb"]: bad.append(f"{p.name} is {mb:.1f} MB, limit {f['max_mb']}")
        if p.suffix == ".png" and list(Image.open(p).size) != f["size"]: bad.append(f"{p.name} has the wrong size {Image.open(p).size}")
        if p.suffix == ".mp4":
            i = info(p); lo, hi = f["seconds"]
            if not lo <= i["seconds"] <= hi: bad.append(f"{p.name} is {i['seconds']} s long, allowed {lo} to {hi}")
            if i["codec"] != "h264" or i["size"] != f["size"]: bad.append(f"{p.name} is {i['codec']} {i['size']}")
    if "pages" in f and not f["pages"][0] <= sum(p.suffix == ".png" for p in paths) <= f["pages"][1]: bad.append("wrong number of pages")
    return bad


def fingerprint(png):
    """64 bits that stay nearly the same when a picture is only slightly different."""
    g = list(Image.open(png).convert("L").resize((9, 8)).tobytes())
    return sum((g[r * 9 + c] > g[r * 9 + c + 1]) << (r * 8 + c) for r in range(8) for c in range(8))


def too_similar(ad, hook, print_, others):
    """Against the finished ads of the batch. The same idea in another format may share its hook, but not its picture."""
    bad = []
    for o in others:
        if o["idea"] != ad["idea"] and difflib.SequenceMatcher(None, hook.lower(), o["hook"].lower()).ratio() > C["too_similar"]["hook"]: bad.append(f"hook nearly the same as {o['id']}")
        if print_ is not None and o["print"] is not None and bin(print_ ^ o["print"]).count("1") <= C["too_similar"]["picture"]: bad.append(f"looks nearly the same as {o['id']}")
    return bad


LOOK = dict(type="object", additionalProperties=False, required=["problems"], properties=dict(problems=dict(type="array", items=dict(type="object", additionalProperties=False, required=["kind", "what", "text_key", "blocks"], properties=dict(
    kind=dict(type="string", enum=["wrong claim", "invented person or quote", "offensive", "broken picture", "unreadable", "bad German", "realistic food or person", "weak joke", "makes no sense", "implied promise", "other"]), what=dict(type="string"), text_key=dict(type="string", description="key of the text concerned, or empty"), blocks=dict(type="boolean"))))))


def look(ad, w, picture, ledger):
    """An AI looks at the finished ad. It can stop an ad, but it can never approve something the rules above refused."""
    shown = "\n".join(f"{k}: {x['text']} (English for the owner: {x['en']})" for k, x in w.items() if x["kind"] == "joke")
    facts = "\n".join("- " + briefing.fact(f) for f in FACTS)
    p = f"""You check a finished German ad for Bella&Bona, a company that delivers lunch to offices, before a person sees it. Reader: {ad['persona']}. Format: {ad['format']}. Idea: {ad['angle']}
Everything true about the company is in this list, nothing else may be claimed:
{facts}
Jokes, talking objects and clearly invented scenes are wanted and are not claims. The style is a paper collage. For video you see several moments in order; half-finished movement is normal. Clock times belong to the joke. {"" if ad.get("picture") or not ad.get("plan") else "This form is made of words only, on purpose. Never complain that a thing in the text is not shown."}
The reader is addressed as "ihr". The texts by key:
{shown}
The post text: {w['post']['text'] if 'post' in w else ''}
List only real problems. blocks = true only for: a claim about Bella&Bona that is not in the list, an invented real-sounding person or customer quote, something insulting or discriminating, a visibly broken picture, text that cannot be read, a clear German mistake (spelling, grammar), photo-like food or people, or kind = "makes no sense": a line that an ordinary German colleague would not understand at once, that does not follow from the headline, or that speaks of a visible thing the picture clearly does not show. Exaggeration and objects that behave like people are fine as long as everybody gets the joke. Everything else is blocks = false, at most two of those.
kind = "implied promise" (blocks = false): the idea or the ad is about a need, time of day, shift, place, service or diet that the list does not cover, so a reader could think Bella&Bona offers it, or could think it does not. Lunch in an office on a normal working day, choosing dishes, prices, subsidies and packaging are covered. Things that merely happen in the joke (a chat, a meeting, a microwave, biscuits, a pizza) are no promise, however they are worded. An empty list is a good answer."""
    return use("text")("checker", p, LOOK, 2500, ledger, image=picture)["problems"]
