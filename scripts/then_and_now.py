"""Fetch each listed company's page of about a year ago from the Internet Archive, one request at a time, and save it next to today's text.
then_and_now.py RUN. Resumable: pages already saved are skipped. Stops after three refusals in a row, so the free service is not overloaded."""
import json, re, sys, time, requests
from engine import run, fetch, care
OUT = run.ROOT / "data" / "then_and_now.json"; D = json.loads(OUT.read_text()) if OUT.exists() else {}
WHEN, PAUSE = "20251215", 5
r = run.load(sys.argv[1]); C = {c["name"]: c for c in r["companies"]}; refused = 0
order = sorted((x for x in r["ranking"] if x["group"] in ("A", "B", "C")), key=lambda x: (x["strong_signals"] != 1, -x["score"]))  # one strong signal first: these need only one more
def pages(c):
    own = fetch.host(c["home"]); L = [(u, l) for u, l in fetch.page(run.STORE, c["home"]).get("links", []) if fetch.host(u) == own and not re.search(r"\.pdf|\.jpg|datenschutz|login", u, re.I)]
    pick = lambda rx: next((u for u, l in L if re.search(rx, u + " " + l, re.I)), None)
    return list(dict.fromkeys(u for u in ((c.get("address") or {}).get("source"), pick(r"benefit|arbeitgeber|karriere|career|jobs"), pick(r"ueber-uns|über uns|about|unternehmen|company")) if u and fetch.host(u) == own))
for x in order:
    for u in pages(C[x["name"]]):
        if u in D: continue
        time.sleep(PAUSE)
        try: q = requests.get(f"https://web.archive.org/web/{WHEN}id_/{u}", timeout=30, headers={"User-Agent": fetch.UA})
        except requests.RequestException as e: refused += 1; print("refused", type(e).__name__, u, flush=True); time.sleep(60); q = None
        if q is not None and q.status_code in (429, 503): refused += 1; print("busy", q.status_code, flush=True); time.sleep(60)
        elif q is not None:
            refused = 0; m = re.search(r"/web/(\d{8})", q.url); ok = q.ok and "html" in q.headers.get("content-type", "")
            D[u] = dict(company=x["name"], saved=m[1] if m and ok else None, status=q.status_code, then=fetch.html_text(q.content.decode(q.encoding if q.encoding and q.encoding.lower() != "iso-8859-1" else "utf-8", "replace")) if ok else "", now=fetch.page(run.STORE, u).get("text") or "")
            OUT.write_text(json.dumps(D, ensure_ascii=False)); print(x["name"][:24], q.status_code, D[u]["saved"], len(D[u]["then"]), u[:80], flush=True)
        if refused >= 3: sys.exit("stopped: the archive refused three times in a row")
print("done", len(D))
