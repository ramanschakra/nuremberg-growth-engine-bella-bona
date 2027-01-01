import sys
from collections import Counter
from engine import run
r=run.load(sys.argv[1]); print(Counter(c["status"] for c in r["companies"]),Counter(x["fit"] for x in r["ranking"]))
for x in r["ranking"]:
    if x["fit"] in ("yes","likely","possible"): print(x["fit"],x["score"],x["name"],"|",(x["address"] or {}).get("town","")[:20],(x["address"] or {}).get("km"),"|",x["headcount"],x["headcount_label"][:80],"|",x["industry"],x["canteen"],x["points"],"jobs",x["open_jobs"],x["decision_maker"],"|",(x["headcount_quote"] or "")[:170],"|",(x["headcount_source"] or "")[:70])
