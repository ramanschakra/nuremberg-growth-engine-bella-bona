"""Runs the automatic size step on a copy and compares it with the sizes checked by hand. The real run and the list are only read.
python scripts/size_check.py 20261229-124618-all"""
import csv, json, pathlib, re, sys, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine import run, sizes, score, llm, search
rid = sys.argv[1]; r = run.load(rid); cfg = run.config(); city = r["city"]
hand = {h["company"]: h for h in csv.DictReader(open(run.ROOT / "review" / "hand_checks.csv")) if h["decision"] in ("local_size", "local_estimate") and h["city"] == city}
C = [c for c in r["companies"] if c["status"] == "confirmed"]; rank = {x["name"]: x for x in r["ranking"]}
def one(c):
    a = score.assess(c, c.get("evidence", []), cfg); x = rank[c["name"]]; h = next((v for k, v in hand.items() if run.same(k, c["name"])), None)
    if not (x["group"] or h): return None
    try: d = sizes.decide(run.STORE, c, city, cfg["fit"]["min_onsite"])
    except Exception as e: d = dict(headcount=None, why=f"failed: {type(e).__name__} {e}"[:200])
    return dict(name=c["name"], group=x["group"], before=a["headcount"], before_label=a["headcount_label"], hand=int(h["reason"].split()[0]) if h else None, hand_why=h["reason"] if h else None, hand_kind=h["decision"] if h else None, auto=d)
C.sort(key=lambda c: 0 if any(run.same(k, c["name"]) for k in hand) else 1 if not rank[c["name"]].get("headcount") else 2)  # the hand-checked ones first
R = []; out = run.ROOT / "data" / "size-check.json"
with cf.ThreadPoolExecutor(16) as ex:
    for f in cf.as_completed([ex.submit(one, c) for c in C]):
        if f.result(): R.append(f.result()); out.write_text(json.dumps(R, ensure_ascii=False, indent=1))  # saved as it goes, so an interrupted run keeps its results
for t, f in (("HAND", lambda x: x["hand"]), ("ENGINE HAD A NUMBER", lambda x: not x["hand"] and x["before"]), ("NO NUMBER SO FAR", lambda x: not x["hand"] and not x["before"])):
    L = [x for x in R if f(x)]; print(f"\n== {t}: {len(L)}, step found {sum(bool(x['auto'].get('headcount')) for x in L)}")
    for x in L: print(x["group"] or "-", x["name"][:34], "| known", x["hand"] or x["before"], "| auto", x["auto"].get("headcount"), "|", (x["auto"].get("label") or x["auto"].get("why") or "")[:130], "|", (x["auto"].get("source") or "")[:80])
print("\nAI spend so far", round(llm.spent(), 4), "search credit", search.exa_used())
