"""Add newly confirmed companies from reconfirm.py to the run, skipping websites already in it."""
import sys, json
from engine import run
rid = sys.argv[1]; r = run.load(rid); again = json.load(open(f"data/runs/{rid}-again.json"))
have = {c["website"].removeprefix("https://www.").removeprefix("https://"): c for c in r["companies"] if c["status"] == "confirmed"}; new = {c["name"]: c for c in again}; added = 0
for i, c in enumerate(r["companies"]):
    if c["status"] != "needs_review" or c["name"] not in new: continue
    n = new[c["name"]]
    if n["status"] == "confirmed":
        w = n["website"].removeprefix("https://www.").removeprefix("https://")
        if w in have: have[w]["found_in"] = sorted(set(have[w]["found_in"]) | set(n["found_in"])); n = n | dict(status="duplicate")
        else: have[w] = n; added += 1
    r["companies"][i] = n
run.save(r); print("added", added, "confirmed now", len(have))
