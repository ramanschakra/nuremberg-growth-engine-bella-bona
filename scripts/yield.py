"""How many companies publish a local staff number? Takes an even sample from the job-ad list."""
import sys
from engine import run, jobs
n = int(sys.argv[1]); o, _, _ = jobs.discover(run.STORE, "Nürnberg", 15, run.config()); step = max(1, len(o) // n)
r = run.start("Nürnberg", n); r["employers"] = o[::step][:n]; r["found"] = len(o); run.save(r)
for f in ("confirm", "collect", "rank", "finish"): r = run.STEPS[f](r["id"]); print(f, flush=True)
from collections import Counter
print(Counter(c["status"] for c in r["companies"]), Counter(c.get("why") for c in r["companies"] if c["status"] != "confirmed").most_common(6))
print("local number known:", sum(x["headcount"] is not None for x in r["ranking"]), "of", len(r["ranking"]))
for x in r["ranking"]:
    if x["headcount"]: print(" ", x["name"], x["headcount"], x["headcount_label"], x["industry"], x["canteen"], x["score"], x["points"], "|", (x["headcount_quote"] or "")[:170], "|", (x["headcount_source"] or "")[:80])
print("company totals only:", [(c["name"], e["value"][:25]) for c in r["companies"] for e in c.get("evidence", []) if e["field"] == "headcount_total"][:20])
print(r["log"][:5], run.llm.spent(), run.evidence.search.used())
