"""Re-read jobs and canteens for one run with the current rules, and print what moved."""
import sys, time
from collections import Counter
from engine import run
rid = sys.argv[1]; old = {x["name"]: x for x in run.load(rid)["ranking"]}; t = time.time(); r = run.signals(rid); R = r["ranking"]
print(round(time.time() - t), "s", [l for l in r["log"] if "signals failed" in l][-5:], Counter(x["group"] or "-" for x in R))
for x in R:
    o = old.get(x["name"], {})
    if (o.get("group") or "") != x["group"]: print("MOVED", o.get("group") or "-", ">", x["group"] or "-", x["name"][:40], "|", x["headcount_label"][:100], "|", x["canteen"], "|", x["fit_reasons"])
