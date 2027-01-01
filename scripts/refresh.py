"""Rebuild a run's evidence with today's rules, from saved pages, searches and AI answers. Prints companies that fit."""
import sys, time
from collections import Counter
from engine import run
rid = sys.argv[1]; r = run.load(rid)
for c in r["companies"]:
    for k in ("evidence", "rejected", "pages", "searched", "office_count", "head_office_here"): c.pop(k, None)
r["log"] = [l for l in r["log"] if "AI step" not in l]; run.save(r); t = time.time()
r = run.collect(rid); r = run.rank(rid); print(round(time.time() - t), "s", Counter(x["fit"] for x in r["ranking"]), "AI failures", sum("AI step" in l for l in r["log"]))
for x in r["ranking"]:
    if x["fit"] == "yes" or x["headcount"] and x["fit"] == "needs research": print(x["fit"], x["score"], x["name"], "|", x["headcount"], x["headcount_label"][:110], "|", x["industry"], x["canteen"], x["points"], x["found_in"], "|", (x["headcount_quote"] or "")[:180], "|", (x["headcount_source"] or "")[:75])
