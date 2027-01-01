"""Takeovers, mergers, funding and large investments of a listed company. One search each, plain code, dated pages only."""
import re, time
from . import fetch, search
from .evidence import MONTHS, event_date
from .identify import tokens
FIRM = r"(?:gmbh|\bag\b|institut|unternehmen|mehrheit|anteile|firma|spezialist\w*|systemhaus|hersteller|anbieter|büro)"
EVENT = re.compile(rf"(?:übernimmt|übernommen|übernahme|erwirbt|kauft)\b.{{0,120}}{FIRM}|{FIRM}.{{0,120}}(?:übernimmt|übernommen|übernahme|erwirbt|kauft)\b|mehrheit an|wird .{{0,40}}teil der|fusionier|zusammenschluss|finanzierungsrunde|funding round|series [a-d]\b|investiert .{{0,60}}(?:million|mio)|(?:million|mio)\w*\.? .{{0,60}}investi", re.I)
NOT = re.compile(r"\bno\b.{0,60}(?:funding|m&a|acquisition)|übernahme (?:der|von) (?:\w+ )?(?:haftung|geschäftsführung)|\w*leitung .{0,80}(?:übernimmt|übernommen)|übernimmt (?:die|den|das) (?:\w+ )?(?:leitung|wartung|bewertung|planung|geschäftsführung|verantwortung|haftung|aufgabe|kosten)|leitung .{0,40}übernimmt|\bwar\b.{0,60}übernahme|insolven", re.I)
def dated(store, p):
    """Date from the search result, the page's own data, or a date written near the top."""
    if p.get("date"): return p["date"]
    d = fetch.published(store, p["url"])
    if d: return d
    m = re.search(r"\b(\d{1,2})\.?\s+(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", (fetch.page(store, p["url"]).get("text") or "")[:1500], re.I)
    return f"{m[3]}-{MONTHS[m[2].lower()]:02d}-{int(m[1]):02d}" if m else None
def starts(line, today=None):
    """A day after today written in the sentence, such as "Zum 1. Januar 2027": announced, not yet in force."""
    import datetime as dt; today = today or dt.date.today()
    for d, m, y in re.findall(r"\b(\d{1,2})\.?\s+(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", line, re.I):
        v = f"{y}-{MONTHS[m.lower()]:02d}-{int(d):02d}"
        if v > today.isoformat(): return v
    return None
def event(line, name):
    """The line must name this company and describe an event, not a task somebody takes over."""
    tk = tokens(name); flat = re.sub(r"\W", "", line.lower()); lead = "".join(tk[:2]) if tk and len(tk[0]) < 3 else (tk or [""])[0]
    return bool(lead) and 25 < len(line) < 500 and lead in flat and bool(EVENT.search(line)) and not NOT.search(line)
def ours(url, text, c, city=""):
    """The page is on the company's own site or names its town, so news about another company with the same name is left out."""
    bare = lambda u: u.split("//")[-1].split("/")[0].split("?")[0].removeprefix("www."); host = bare(c.get("website") or ""); town = (c.get("address") or {}).get("town") or ""
    return bool(host) and (bare(url) == host or bare(url).endswith("." + host)) or any(t and t.lower() in text.lower() for t in (town, city))
def find(store, c, city=""):
    q = f'"{c["name"]}" {(c.get("address") or {}).get("town") or ""} News 2026 Investition Übernahme Neubau Erweiterung neuer Standort'; out = []
    for p in search.search(store, q, 8, 400):
        if search.SKIP.search(p["url"]) or re.search(r"\.pdf|geschichte|history", p["url"], re.I): continue
        pg = fetch.page(store, p["url"]); text = (pg.get("title") or "") + "\n" + (pg.get("text") or p.get("text") or "")
        line = next((s.strip() for l in text.split("\n") for s in re.split(r"(?<=[a-zäöüß][.!?])\s+(?=[A-ZÄÖÜ])", l) if event(s.strip(), c["name"])), None)
        if not line or not ours(p["url"], text, c, city) or any(e["quote"] == line[:400] for e in out): continue
        day = event_date(line) or dated(store, p); ahead = starts(line)
        if day and day > time.strftime("%F"): day = None  # that is the day it takes effect, not the day it was published
        out.append(dict(field="news", value="company news", quote=line[:400], url=p["url"], date=day, starts=ahead, title=pg.get("title")))
    return out
