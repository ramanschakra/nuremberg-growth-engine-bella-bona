"""Supporting signals from the company's own career pages and job ads: does it already pay for food and staff events, is it growing? Plain code, no AI, no cost.
They show interest in the staff today. They are not news, so they are worth less than a dated event."""
import re
from . import fetch
KINDS = {
    "food_perks": re.compile(r"(?:bezuschuss\w*|kostenlos\w*|kostenfrei\w*|gratis|frische[srn]?|free)\W+(?:\w+\W+){0,3}?(?:verpflegung|obst\w*|getränke\w*|kaffee|wasser|snacks?|müsli|frühstück\w*|mittagess\w*|lunch|fruit|drinks|coffee)|obstkorb|(?:getränke|kaffee|obst|snacks|drinks|coffee|fruit)\W+(?:\w+\W+){0,3}?(?:kostenlos|kostenfrei|gratis|for free|inklusive|zur freien verfügung)|essens(?:zuschuss|zulage|gutschein\w*|geld)|verpflegungszuschuss|restaurant(?:schecks?|gutschein\w*)|team(?:lunch|frühstück|essen)", re.I),
    "team_events": re.compile(r"(?:team|firmen|mitarbeiter|betriebs)[- ]?(?:events?|feiern?|feste?|ausfl[uü]g\w*|veranstaltungen)\b|sommerfeste?\b|weihnachtsfeiern?\b|company events", re.I),
    "states_growth": re.compile(r"\bwir wachsen\b|(?:stetig|stark|schnell|gesund|kontinuierlich|dynamisch)\w* wachsend\w*|wachsende\w* (?:unternehmen|team|firma)|wachstumskurs|wir expandieren|we(?:'re| are) growing|growing (?:company|team)", re.I)}
NOT = re.compile(r"advisory|service line|individuell wachs|kund(?:e|en|innen)\b|mandant|hotel|gäste|catering für|lebensmittelprodukt|für (?:ihr|dein) (?:event|fest)|spenden|sponsor|verein|\?$", re.I)
CAREER = re.compile(r"karriere|career|jobs?\b|stellen|arbeiten|arbeitgeber|benefit|bewerb|ausbildung|team|ueber-uns|über uns|about", re.I)
SKIP = re.compile(r"datenschutz|privacy|referenz|blog|news|kunden|\.pdf|\.jpg|login|partner|shop|produkt", re.I)
def read(text):
    """-> {kind: quote}; the first fitting line for each kind"""
    out = {}
    for l in (x.strip(" -*•·\t") for x in text.split("\n")):
        if 3 < len(l) < 600 and not NOT.search(l):
            for k, rx in KINDS.items():
                m = rx.search(l)
                if m and k not in out: out[k] = l[max(0, m.start() - 90):m.end() + 90].strip()
    return out
def find(store, c):
    from . import jobs
    own = fetch.host(c["home"]); home = fetch.page(store, c["home"]); out = {}
    ok = lambda p: [u for u, l in p.get("links", []) if fetch.host(u) == own and CAREER.search(u + " " + l) and not SKIP.search(u)]
    first = list(dict.fromkeys(ok(home)))[:6]; more = list(dict.fromkeys(u for f in first[:4] for u in ok(fetch.page(store, f)) if u not in first and re.search(r"karriere|career|benefit|arbeitgeber|jobs", u, re.I)))[:4]
    src = [(a, None) for a in c.get("ads", [])[:20]] + [(None, u) for u in first + more]
    for a, u in src:
        try:
            if a and a.get("ref"): u, t = jobs.ad_link(a["ref"]), fetch.html_text(jobs.detail(store, a["ref"]).get("stellenangebotsBeschreibung") or "")
            else: u = u or a["link"]; t = fetch.page(store, u).get("text") or ""
        except Exception: continue
        for k, q in read(t).items(): out.setdefault(k, dict(field=k, value=k, quote=q, url=u, date=(a or {}).get("date")))
        if len(out) == len(KINDS): break
    return list(out.values())
