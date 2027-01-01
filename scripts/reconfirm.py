"""Try the not-confirmed companies of a run again after the matching rules changed. Writes a separate file; merge() adds them."""
import sys, json, concurrent.futures as cf
from collections import Counter
from engine import run, identify
rid = sys.argv[1]; r = run.load(rid); todo = [c for c in r["companies"] if c["status"] == "needs_review"]
hints = {e["name"]: e for e in r["employers"]}
def one(c):
    try: return identify.confirm(run.STORE, hints.get(c["name"], c), r["city"], r["radius"])
    except Exception as x: return c | dict(why=f"error: {type(x).__name__}")
with cf.ThreadPoolExecutor(6) as ex: out = list(ex.map(one, todo))
json.dump(out, open(f"data/runs/{rid}-again.json", "w"), ensure_ascii=False)
print(len(todo), Counter(c["status"] for c in out)); print([(c["name"], c["website"]) for c in out if c["status"] == "confirmed"][:60])
