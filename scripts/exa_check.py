"""Exa on the same waiting companies as signal_search.py: news signals, and people. Prints what it finds; changes nothing in the list."""
import re, sys, json, requests, concurrent.futures as cf
from engine import run, export, search
from engine.identify import tokens
from scripts.signal_search import HIT, Q  # same words, same questions
H = {"x-api-key": search.env("EXA_API_KEY"), "Content-Type": "application/json"}; cost = []
def exa(q, **k):
    key = "exa:" + json.dumps([q, k], sort_keys=True); hit = run.STORE.get(key, 7)
    if hit is not None: return hit
    r = requests.post("https://api.exa.ai/search", headers=H, timeout=40, json=dict(query=q, numResults=8, contents=dict(text=dict(maxCharacters=15000)), **k))
    if not r.ok: return [dict(url=f"error {r.status_code}", text=r.text[:200])]
    d = r.json(); cost.append((d.get("costDollars") or {}).get("total", 0)); return run.STORE.put(key, d["results"])
if __name__ == "__main__":
    rid, skip, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); r = run.load(rid)
    L = [x for x in export.ordered(r["ranking"]) if x["group"] in "ABC" and not x["enough_signals"]][skip:skip + n]
    def one(x):
        tk = tokens(x["name"]); lead = "".join(tk[:2]) if tk and len(tk[0]) < 3 else (tk or [""])[0]; out = []; t = x.get("town") or r["city"]
        for q in (f"{x['name']} {t} " + Q[0], f"{x['name']} {t} " + Q[1]):
            for p in exa(q, startPublishedDate="2025-10-01T00:00:00.000Z"):
                txt = (p.get("title") or "") + "\n" + (p.get("text") or ""); own = lead in p["url"].lower().replace("-", "")
                L2 = [s.strip() for l in txt.split("\n") for s in re.split(r"(?<=[a-zäöüß][.!?])\s+(?=[A-ZÄÖÜ])", l)]
                good = [s for s in L2 if 25 < len(s) < 400 and HIT.search(s) and (own or lead in re.sub(r"\W", "", s.lower()))]
                if p["url"].startswith("error") or good: out.append((p["url"], (p.get("publishedDate") or "")[:10], good[:3] or [p["text"]]))
        ppl = [(p["url"][:90], (p.get("title") or "")[:90]) for p in exa(f"{x['name']} {t} Office Manager OR Personalleitung OR HR Ansprechpartner", excludeDomains=["linkedin.com", "xing.com"]) if lead in re.sub(r"\W", "", ((p.get("text") or "") + p["url"]).lower())]
        return x["name"], out, ppl
    with cf.ThreadPoolExecutor(3) as ex:
        for name, out, ppl in ex.map(one, L):
            print("##", name); seen = set()
            for u, d, g in out:
                if u in seen and not u.startswith("error"): continue
                seen.add(u); print("  ", d, u[:120]); [print("      -", s[:260]) for s in g]
            print("   people pages:", ppl[:5])
    print("exa cost $", round(sum(cost), 3), "in", len(cost), "searches")
