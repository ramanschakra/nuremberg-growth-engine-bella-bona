"""Targeted signal search on a few waiting companies. Prints candidate sentences to read; changes nothing in the list."""
import re, sys, json, concurrent.futures as cf
from engine import run, export, search, fetch, llm, news
from engine.identify import tokens
Q = ("neuer Standort Umzug neues Büro Neubau Firmenzentrale eröffnet 2026", "Finanzierung Übernahme Investition Homeoffice Rückkehr Büro Mitarbeiter Benefits neu 2026")
HIT = re.compile(r"umzug|umgezogen|zieht .{0,40}(?:um\b|nach)|bezieh|bezogen|neue[rnsm]? (?:\w+ )?(?:standort|büro|firmensitz|firmenzentrale|gebäude|niederlassung|räum)|neubau|spatenstich|richtfest|eröffn|erweiter|finanzierungsrunde|investier|übernimmt|übernommen|übernahme|bürotag|tage .{0,20}büro|präsenz|essenszuschuss|neue benefits", re.I)
if __name__ == "__main__":
    rid, skip, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    r = run.load(rid); L = [x for x in export.ordered(r["ranking"]) if x["group"] in "ABC" and not x["enough_signals"]][skip:skip + n]; before = llm.spent()
    def one(a):
        x, q = a; tk = tokens(x["name"]); lead = "".join(tk[:2]) if tk and len(tk[0]) < 3 else (tk or [""])[0]; out = []
        try:
            for p in search.search(run.STORE, f'"{x["name"]}" {x.get("town") or r["city"]} {q}'):
                if search.SKIP.search(p["url"]): continue
                lines = [s.strip() for l in p["text"].split("\n") for s in re.split(r"(?<=[a-zäöüß][.!?])\s+(?=[A-ZÄÖÜ])", l)]; own = lead in p["url"].lower().replace("-", "")
                good = [s for s in lines if 25 < len(s) < 400 and HIT.search(s) and (own or lead in re.sub(r"\W", "", s.lower()))]
                if good: out.append((p["url"], news.dated(run.STORE, p), good[:3]))
        except Exception as e: out.append(("failed", type(e).__name__, []))
        return x["name"], out
    print([(x["name"], list(x["points"])) for x in L])
    with cf.ThreadPoolExecutor(5) as ex:
        for name, out in ex.map(one, [(x, q) for x in L for q in Q]):
            print("##", name)
            for u, d, g in out: print("  ", d, u[:110]); [print("      -", s[:260]) for s in g]
    print("cost $", round(llm.spent() - before, 3), "total", round(llm.spent(), 3))
