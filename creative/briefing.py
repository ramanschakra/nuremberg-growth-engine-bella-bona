"""Reads the briefs and puts together the words of one ad: fixed copy, facts from Build 2, call to action, label, link."""
import re
from urllib.parse import urlencode
import yaml
from .common import FACTS, HERE, SETTINGS

SLUG = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", " ": "-"})


def slug(s): return re.sub(r"[^a-z0-9-]", "", s.lower().translate(SLUG))
def read(path=None): return yaml.safe_load((path or HERE / "briefs.yaml").read_text())
TIMING = yaml.safe_load((HERE / "timing.yaml").read_text())


def fact(name, lang="de"):
    """A product fact word for word from outreach/settings.yaml, except for the swaps listed in creative/settings.yaml."""
    s = FACTS[name][lang]
    if lang == "de":
        for a, b in SETTINGS["fact_address"].items(): s = s.replace(a, b)
    for a, b in SETTINGS["fact_words"][lang].items(): s = s.replace(a, b)
    return s


def city_words(s, city):
    """{joke_food}, {city} and so on, so another city needs no new text."""
    c = SETTINGS["cities"][city]
    for k, v in dict(c, city=city, city_en=c["en"]).items(): s = s.replace("{" + k + "}", str(v))
    return s


def ads(batch, only=None):
    """Every single ad of a batch as one flat brief."""
    for idea, b in batch["ideas"].items():
        for fmt, extra in b["ads"].items():
            if only and only not in (idea, fmt, f"{idea}-{fmt}"): continue
            city = b.get("city", batch["city"])
            yield dict(id=f"{slug(city)}-{idea}-{fmt}", idea=idea, format=fmt, persona=b["persona"], angle=b["angle"], layout=b["layout"], city=city, batch=batch["batch"], hook=b.get("hook"),
                       palette=(extra or {}).get("palette", "green"), clip=(extra or {}).get("clip"), joke_numbers=b.get("joke_numbers", []), allowed_phrases=b.get("allowed_phrases", []), wish=b.get("wish"), cta=b.get("cta"), primary_text=b.get("primary_text"),
                       copy=(b.get("copy") or {}).get("shared", {}) | (b.get("copy") or {}).get(fmt, {}))


def words(ad):
    """key -> text (German), en, kind. kind says how strictly the checks look: joke, fact, cta, label."""
    s, out = SETTINGS, {}
    for k, (de, en) in (dict(hook=ad["hook"]) | ad["copy"]).items(): out[k] = dict(text=city_words(de, ad["city"]), en=city_words(en, ad["city"]), kind="label" if k in ad.get("fixed_keys", ()) else "joke")
    for f in FACTS: out["fact_" + f] = dict(text=fact(f), en=fact(f, "en"), kind="fact")
    if not SETTINGS["cities"][ad["city"]].get("launch"): out.pop("fact_launch")          # that fact is about Nuremberg only
    c = cta(ad); out["cta"] = dict(text=c["de"], en=c["en"], kind="cta")
    out["ai"] = dict(text=s["ai_label"]["de"], en=s["ai_label"]["en"], kind="label")
    out["brand"] = dict(text=s["brand"]["name"], en=s["brand"]["name"], kind="label")
    out["link_text"] = dict(text=page(ad)["shown"], en=page(ad)["shown"], kind="label")
    return out


def timing(plan, w):
    """Moving text: how long each line stays, worked out from its length. -> (the same plan timing.yaml gives for hand-made ads, problems)"""
    R, F = SETTINGS["checks"]["reading"], SETTINGS["formats"]["video"]["seconds"]; keys = plan["order"]
    need = lambda speed: [max(R["shortest"], R["start"] + len(w[k]["text"]) / speed) for k in keys]
    stay, room = need(R["letters_per_second"]), 15 - R["end_card"]
    if sum(stay) > room:
        stay = need(R["fastest"])
        if sum(stay) > room: return None, [(max(keys, key=lambda k: len(w[k]["text"]) if k != "hook" else 0), f"all lines together need {sum(stay) + R['end_card']:.0f} seconds to read, at most 15. Write every line shorter")]
    lack = F[0] + .5 - R["end_card"] - sum(stay)
    if lack > 0: stay = [s + lack / len(stay) for s in stay]
    at, caps = 0, []
    for k, s in zip(keys, stay): caps.append([round(at, 2), round(at + s, 2), k]); at += s
    flip = next(a for a, _, k in caps if k == plan["flip"])
    return dict(seconds=round(at + R["end_card"], 2), captions=caps, beats=dict(flip=flip, end=round(at, 2)), sounds=[[a, "thud"] for a, _, k in caps if a and k != plan["flip"]] + [[flip, "ding"]]), []


def cta(ad): return SETTINGS["other_ctas"][ad["cta"]] if ad.get("cta") else SETTINGS["cta"]


def page(ad):
    """The page this ad leads to. Comes from settings.yaml only; no text of an AI or a brief can reach it."""
    return SETTINGS["link"] if SETTINGS["cities"][ad["city"]].get("launch") else SETTINGS["link"]["other_cities"]


def link(ad, platform="meta"):
    v = dict(batch=ad["batch"], id=ad["id"], platform=platform)
    who = next((k for k, rx in SETTINGS["link"]["for"].items() if re.search(rx, ad["persona"].strip())), None) if page(ad) is SETTINGS["link"] else None
    return page(ad)["url"] + "?" + urlencode({k: t.format(**v) for k, t in SETTINGS["link"]["utm"].items()} | ({"for": who} if who else {}))


def post_text(ad, lang="de"):
    """The text above the ad in the feed. Always names the city, never says we deliver there already."""
    i = 0 if lang == "de" else 1
    end = SETTINGS["primary_text_end" if SETTINGS["cities"][ad["city"]].get("launch") else "primary_text_end_other"][lang].format(what=fact("what", lang), cta=cta(ad)[lang], city=ad["city"] if lang == "de" else SETTINGS["cities"][ad["city"]]["en"])
    return (city_words(ad["primary_text"][i], ad["city"]) + "\n\n" if ad["primary_text"] else "") + end
