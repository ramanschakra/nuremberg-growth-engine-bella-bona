"""Writes the words that a brief leaves open. Several hooks, ranked by a second model; then the texts the layout needs, German first."""
import json
from .common import FACTS, SETTINGS
from . import briefing, checks
from .providers import use

RULES = """You write ads for Bella&Bona, which delivers lunch to offices in Germany. Reader: {persona}. City: {city}.
Voice: dry, warm, observational office humour. Everyday objects and situations speak for themselves. Short, spoken German that a German copywriter would be happy to sign. No exclamation marks, no advertising German, no wordplay that needs explaining, no emojis, no dashes as punctuation.
Every line must make sense at once to somebody who reads it for the first time, and must show something you could really see or hear in an office. Concrete beats clever. If a line only works after thinking, or an object gets an abstract quality that means nothing, throw it away. The lines belong to one story and follow from each other.
Speak to people as "ihr/euch/euer", never "Sie", never "du" (colleagues talking to each other in a chat may say du).
Hard rules: a joke never claims anything about Bella&Bona. Never mention price, quality, health, sustainability, discounts, tax, dates, customers, reviews or effects. Never invent people, names or quotes from people. If the idea is about something the list below does not cover, such as evenings or shifts, tell the joke but never suggest that Bella&Bona solves it. Numbers only from this list: {numbers}.
For orientation, this is all that is true about the company (it is added to the ad separately, do not repeat it): {facts}
Avoid these words entirely: jeden Tag, täglich, bald, lecker, gesund, frisch, nachhaltig, garantiert, spart, Rabatt.{tone}"""


def _rules(ad): return RULES.format(persona=ad["persona"], city=ad["city"], numbers=", ".join(ad["joke_numbers"]) or "none", facts=" ".join(briefing.fact(f) for f in FACTS), tone="\nThe tone, shown by lines from other ads. Write in this tone, never reuse a line or its joke: " + " / ".join(ad["tone"]) if ad.get("tone") else "")


def _pair(about): return dict(type="object", additionalProperties=False, required=["de", "en"], description=about, properties=dict(de=dict(type="string"), en=dict(type="string")))


def hooks(ad, ledger, about="", n=5):
    """-> (best hook, all of them with the reason). Only when the brief gives none."""
    got = use("text")("writer", _rules(ad) + f"\n\nIdea: {ad['angle']}\nThe hook is the headline of this form, so it must fit it and read like the real thing: {about}\nWrite {n} clearly different hooks, German with English beside it. At most 60 characters each. Each must stop somebody scrolling and make sense without a picture.",
                      dict(type="object", additionalProperties=False, required=["hooks"], properties=dict(hooks=dict(type="array", items=_pair("hook")))), 2500, ledger)["hooks"]
    got = [h for h in got if not checks.words(ad, dict(hook=dict(text=h["de"], en=h["en"], kind="joke"))) and not checks.company(dict(h=[h["de"], h["en"]]))] or got      # a refused hook is never the winner while another one is fine
    r = use("text")("checker", f"Reader: {ad['persona']} in a German office. Idea: {ad['angle']}\nThe hook is the headline of this form: {about}\nRank these ad hooks. Best first: fits the form, understood in one second, true to office life, funny without trying hard, natural German. Give the order as numbers and one short reason for the first place.\n" + "\n".join(f"{i}: {h['de']}" for i, h in enumerate(got)),
                    dict(type="object", additionalProperties=False, required=["order", "reason"], properties=dict(order=dict(type="array", items=dict(type="integer")), reason=dict(type="string"))), 1500, ledger)
    order = [i for i in dict.fromkeys(r["order"]) if 0 <= i < len(got)] or [0]
    return [got[order[0]]["de"], got[order[0]]["en"]], dict(ranked=[got[i]["de"] for i in order], reason=r["reason"])


def plan(ad, options, ledger, refused=""):
    """The first step of the automatic run: which form fits this brief, what the headline means in English, and what the picture shows. options: form -> (what it is, needs a picture)."""
    pic = any(p for _, p in options.values())
    p = _rules(ad) + f"\n\nBrief. Buyer: {ad['persona']}. Angle: {ad['angle']} Headline: {ad['hook'][0]}\nFormat: {ad['format']}\nChoose the form in which this joke works best:\n" + "\n".join(f"- {k}: {a}{' Needs a picture.' if q else ''}" for k, (a, q) in options.items())
    p += "\n\nhook_en: the headline in plain English. reason: one short English sentence for your choice."
    if pic: p += "\npicture: only if the form needs a picture, otherwise empty. English, at most 60 words: one object or a small arrangement of objects that tells half of the joke without words. If the headline names a thing, that thing is the main object. Say what it is, how it stands and what is odd about it. Things only: no people, hands, faces, letters, numbers, screens with text, logos. Do not describe style or colours." + (f" Your last description was refused because it asks for words in the picture ({refused}). Describe it without any." if refused else "")
    props = dict(layout=dict(type="string", enum=list(options)), hook_en=dict(type="string"), reason=dict(type="string"), picture=dict(type="string"))
    return use("text")("writer", p, dict(type="object", additionalProperties=False, required=list(props), properties=props), 2500, ledger)


def texts(ad, about, slots, ledger, complaints=()):
    """slots: name -> {max, about}. complaints: what the checks refused last time."""
    ask = {k: _pair(f"{s['about']} German: at most {s['max']} characters.") for k, s in slots.items()}
    seen = f"The reader sees this picture beside your texts: {ad['plan']['picture']} Your texts go with it and never point to a thing as if it were in the picture when it is not.\n" if (ad.get("plan") or {}).get("picture") else ""
    have = "\n".join(f"{k}: {v[0]}" for k, v in (dict(hook=ad["hook"]) | ad["copy"]).items() if v and k not in slots)
    p = _rules(ad) + f"\n\nIdea: {ad['angle']}\nThis layout: {about}\nFormat: {ad['format']}\n{seen}Already fixed, fits together with your texts, do not repeat:\n{have}\n\nWrite these texts, German first, English meaning beside it:\n" + "\n".join(f"- {k} (at most {s['max']} characters): {s['about']}" for k, s in slots.items())
    if complaints: p += "\n\nThe last version was refused. Fix exactly this:\n" + "\n".join("- " + c for c in complaints)
    got = use("text")("writer", p, dict(type="object", additionalProperties=False, required=list(ask), properties=ask), 4000, ledger)
    return {k: [v["de"].strip(), v["en"].strip()] for k, v in got.items()}
