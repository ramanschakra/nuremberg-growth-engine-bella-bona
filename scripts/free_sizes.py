"""Look for a published headcount on the own pages of companies where only the size is missing. Plain code, no AI, no cost."""
import concurrent.futures as cf, json, re, sys, time
from engine import run, fetch, care
RX = re.compile(r"(?:(?:rund|über|mehr als|ca\.?|etwa|circa|knapp|insgesamt|aktuell|über|more than|over|around|about)\s+)?(\d{1,2}[.,]\d{3}|\d{2,5})\s*\+?\s*(?:\w+[- ]){0,2}?(?:mitarbeit\w*|beschäftigt\w*|angestellt\w*|kolleg\w*|köpfe|team ?mitglied\w*|employees|people|spezialist\w*|expert\w*)", re.I)
def one(c):
    own = fetch.host(c["home"]); home = fetch.page(run.STORE, c["home"]); hits = []
    links = [u for u, l in home.get("links", []) if fetch.host(u) == own and re.search(r"ueber|über|about|unternehmen|company|karriere|career|wir\b|profil|zahlen", u + " " + l, re.I) and not care.SKIP.search(u)]
    for u in [c["home"]] + list(dict.fromkeys(links))[:5]:
        for l in (fetch.page(run.STORE, u).get("text") or "").split("\n"):
            m = RX.search(l)
            if m and len(l) < 500 and 50 <= int(re.sub(r"\D", "", m[1])) <= 20000 and not re.search(r"kunden|unternehmen mit|betriebe mit|firmen mit|ab \d+ mitarb|von \d+ bis|bis zu|mandant", l, re.I): hits.append((int(re.sub(r"\D", "", m[1])), l.strip()[:260], u))
    return c["name"], hits[:4]
r = run.load(sys.argv[1]); C = {c["name"]: c for c in r["companies"]}; t = time.time(); out = {}
L = [C[x["name"]] for x in r["ranking"] if not x["group"] and C[x["name"]]["status"] == "confirmed" and x["fit_reasons"] == ["on-site headcount unknown"]]
with cf.ThreadPoolExecutor(24) as ex:
    F = [ex.submit(one, c) for c in L]
    for f in cf.as_completed(F):
        try: n, h = f.result()
        except Exception: continue
        if h: out[n] = h
json.dump(out, open(run.ROOT / "data" / "free_sizes.json", "w"), ensure_ascii=False, indent=1); print(len(L), "checked", len(out), "with a number", round(time.time() - t), "s")
