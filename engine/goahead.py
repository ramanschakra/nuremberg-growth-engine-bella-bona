"""After Raman writes yes next to a company in the sheet: a closer look at size, canteen and distance, then the handover to the outreach.
Answers live in data/go_ahead.json, so refreshing the list never loses them. Nothing here can contact a company."""
from collections import Counter
import csv, datetime as dt, json, re, threading, time
from . import evidence, export, fetch, identify, run, score, search
FILE, OUT = run.ROOT / "data" / "go_ahead.json", run.ROOT / "output" / "approved-for-outreach.csv"
LOCK = threading.Lock()
YES, NO, ANYWAY = r"yes|y|ja|ok|okay|go|go ahead", r"no|n|nein", r"(?:yes|ja) (?:anyway|trotzdem)"
COLS = ["go_ahead", "closer_check", "ready_for_outreach", "closer_check_notes"]
def answer(v):
    v = " ".join(str(v or "").lower().split()).rstrip(".!").strip()  # "yes?" is not a yes
    return "" if not v else "yes anyway" if re.fullmatch(ANYWAY, v) else "yes" if re.fullmatch(YES, v) else "no" if re.fullmatch(NO, v) else "?"
def book(): return json.loads(FILE.read_text()) if FILE.exists() else dict(run=None, busy_until=0, companies={})
def store(b): FILE.write_text(json.dumps(b, ensure_ascii=False, indent=1))
def key(city, name): return f"{city}|{name}".lower().strip()
def columns(b, city, name):
    """The four extra columns for one company, as they should stand in the sheet."""
    s = b["companies"].get(key(city, name)) or {}; return {c: s.get(c, "") for c in COLS}
def with_answers(table, b=None):
    """The list for the sheet, with the answers and checks next to the company's name."""
    b = b or book(); out = []
    for r in table:
        x = {}
        for k, v in r.items():
            x[k] = v
            if k == "company": x |= columns(b, r["city"], v)
        out.append(x)
    return out
def showing(run_id):
    """The run being written to the sheet. It only counts once the refresh has finished."""
    with LOCK: b = book(); b["next"] = run_id; store(b)
def keep(rows):
    """Called just before the sheet is emptied. New answers are saved; for the next minutes nothing is checked, because rows are moving."""
    with LOCK:
        b = book(); n = 0
        for r in rows:
            if not r.get("company") or "go_ahead" not in r: continue
            k = key(r.get("city"), r["company"]); s = b["companies"].get(k, {}); said = str(r.get("go_ahead") or "").strip()
            if said != s.get("go_ahead", ""): b["companies"][k] = s | dict(go_ahead=said, closer_check="", ready_for_outreach="", closer_check_notes="", done=None); n += 1  # an older result never fits a new answer
        b["busy_until"] = time.time() + 120; store(b); return dict(kept=n)
def free():
    """The refresh is finished."""
    with LOCK: b = book(); b["busy_until"] = 0; b["run"] = b.pop("next", None) or b["run"]; store(b)
    return dict(ok=True)
LOCAL_ONLY = re.compile(r"\*[^\n]{0,30}(?:standort|location|je nach)", re.I)  # "Kantine*", with a footnote that it depends on the office
SITE = re.compile(r"(\d[\d.,]*)\s+Employees \(site\)")
def directory_size(pages, name, town):
    """'50 Employees (site)' in the Bavarian company database. It has no date, so it can raise a doubt but never confirms a size."""
    t = identify.tokens(name); best = None
    for p in pages:
        m = SITE.search(p.get("text") or ""); head = (p.get("title") or "") + " " + p["url"]
        if m and t and all(x in identify.slug(head.lower()) or x in head.lower() for x in t[:2]) and re.search(rf"\b{re.escape(town)}\b", p["text"], re.I):
            n = evidence.number(m[1])
            if n and (best is None or n > best[0]): best = (n, p["url"])
    return best
def look(st, r, c, x, cfg):
    """-> (problems, things to know). Only quotes that pass the engine's own checks count."""
    bad, know = [], []; a = x["address"] or {}; town = re.split(r"[ ,]", a.get("town") or r["city"])[0]; own = fetch.host(c["home"]); t = identify.tokens(c["name"]); low = cfg["fit"]["min_onsite"]
    pages = []; q = [f'Key to Bavaria company database company details {c["name"]} {town} Employees (site)', f'"{c["name"]}" {town} Mitarbeiter am Standort Beschäftigte', f'{c["name"]} {town} Kantine Mittagessen Betriebsrestaurant Cafeteria']
    for s in q: pages += [p for p in search.search(st, s, 8) if not search.SKIP.search(p["url"]) and not run.rejected(c["name"], p["url"], r["city"])]
    if not pages: know.append("no web search was possible, so only saved facts were used")
    full = lambda x: all(w in x.lower() or w in identify.slug(x.lower()) for w in t[:2])  # "Noris Betriebsrestaurant" is not "noris network"
    named = [p for p in pages if fetch.host(p["url"]) == own or full((p.get("title") or "") + " " + p["url"]) and evidence.about_company("", p, c)]; where = (a.get("street") or "", a.get("town") or "", c["name"])
    new = [f | dict(url=p["url"], date=p.get("date")) for p in named for f in evidence.local_staff([p], r["city"], where[0], where[1]) if not evidence.check(f, p, r["city"], *where)]
    size, label, _ = (x["headcount"], x["headcount_label"], None)
    if not size and new and not x.get("hand_check", "").startswith("size_unconfirmed"):
        n, l, e = score.headcount(new, False, low)
        if n: size, label = n, "stated"; know.append(f"size found: {n} ({e['url']})")
    fresh = score.headcount(new, False, low)[0] if new else None
    if x["headcount"] and fresh and fresh < low: bad.append(f"another source says {fresh} people here")
    d = directory_size(pages, c["name"], town)
    if size and size < low: bad.append(f"only {size} people at this office")
    elif not size: bad.append("local size not confirmed: " + re.sub(r"^.*?size to confirm:?\s*", "", label))
    else: know.append(f"{size} people here ({'estimate' if label.startswith('estimated') else 'stated'})")
    if d: (bad if d[0] <= low else know).append(f"an undated company database gives {d[0]} people here ({d[1]})")
    food = []
    for p in named:
        for l in re.split(r"\n|(?<=[a-zäöüß)][.!?])\s+", p.get("text") or ""):
            depends = re.search(r"(?:kantine|canteen|restaurant|mensa)\w*\s?\*", l, re.I) and LOCAL_ONLY.search(p["text"]); l = l.strip(" -*•#"); f = dict(field="canteen", value=l[:200], quote=l[:400])
            if not depends and 6 < len(l) < 400 and re.search(evidence.AD_FACTS["canteen"], l, re.I) and (fetch.host(p["url"]) == own or full(l + " " + (p.get("title") or ""))) and not evidence.check(f, p, r["city"], *where): food.append(f | dict(url=p["url"], date=p.get("date")))
    can, e = score.canteen(food, c)  # new evidence of a canteen beats what the list says
    if not can.startswith(("own", "likely")) and x["canteen"] not in ("unknown", ""): can, e = x["canteen"], None
    link = f" ({(e or {}).get('url') or x.get('canteen_source') or ''})".replace(" ()", "")
    if can.startswith(("own", "likely")) or "without naming the site" in can: bad.append(("has a canteen" if can.startswith("own") else "may have a canteen: " + re.sub(r"^likely: |^unknown here, ", "", can)) + link)
    elif can == "none": know.append("no canteen, stated" + link)
    elif can.startswith("unknown"): know.append("no canteen information found, ask on the first call")
    else: know.append(f"lunch today: {can}{link}")
    km, far = a.get("km"), cfg.get("closer_check", {}).get("far_km", 30)
    if km is None: bad.append("distance unknown")
    elif km > far: bad.append(f"{km} km away, more than {far}")
    else: know.append(f"{km} km away")
    know.append("share of staff on-site unknown"); return bad, know
def check(rows, look=look):
    """Every new answer in the sheet once. -> only the rows that changed, matched by company name."""
    with LOCK:
        b = book()
        if b["busy_until"] > time.time() or not b["run"]: return []
        r = run.load(b["run"]); X = {x["name"]: x for x in r["ranking"] if x["group"]}; C = {c["name"]: c for c in r["companies"]}; cfg = run.config(); out = []; twice = Counter(q.get("company") for q in rows)
        for q in rows:
            name = q.get("company")
            if name not in X or q.get("city") != r["city"] or "go_ahead" not in q or twice[name] > 1: continue
            k = key(r["city"], name); s = b["companies"].get(k, {}); said = answer(q["go_ahead"]); s["go_ahead"] = str(q["go_ahead"] or "").strip()
            if (said, r["id"]) != (s.get("done"), s.get("run")):
                if said in ("yes", "yes anyway"):
                    if s.get("looked") != r["id"] or "bad" not in s:
                        try: s["bad"], s["know"] = look(run.STORE, r, C[name], X[name], cfg); s["looked"] = r["id"]; s.pop("tries", None)
                        except Exception as e:
                            s["tries"] = s.get("tries", 0) + 1; last = s["tries"] >= 3
                            s |= dict(closer_check="failed", ready_for_outreach="no", closer_check_notes=f"The check stopped ({type(e).__name__}). " + ("Clear your answer and write yes to try again." if last else "It tries again by itself."))
                            if last: s |= dict(done=said, run=r["id"])
                            b["companies"][k] = s; store(b); out.append(dict(company=name) | {c: s[c] for c in COLS[1:]}); continue
                    ok = not s["bad"] or said == "yes anyway"; info = "; ".join(s["know"])
                    s |= dict(closer_check="passed" if not s["bad"] else "you approved it anyway" if ok else "please decide", ready_for_outreach="yes" if ok else "no",
                        closer_check_notes=(("Problems: " + "; ".join(s["bad"]) + ". ") if s["bad"] else "") + ("Write 'yes anyway' to go on, or 'no'. " if not ok else "") + "Also: " + info + f". Checked {dt.date.today().isoformat()}.")
                elif said == "no": s |= dict(closer_check="stopped by you", ready_for_outreach="no", closer_check_notes="")
                elif said == "?": s |= dict(closer_check="please write yes, no or yes anyway", ready_for_outreach="no", closer_check_notes="")
                else: s |= dict(closer_check="", ready_for_outreach="", closer_check_notes=""); s.pop("bad", None); s.pop("tries", None)
                s["done"], s["run"] = said, r["id"]
            b["companies"][k] = s
            if any(str(q.get(c) or "") != s.get(c, "") for c in COLS[1:]): out.append(dict(company=name) | {c: s.get(c, "") for c in COLS[1:]})
        store(b); handover(b, r); return out
def handover(b, r):
    """The approved companies, for the outreach."""
    L = [x for x in with_answers(export.table(r["ranking"], r["city"]), b) if x["ready_for_outreach"] == "yes" and answer(x["go_ahead"]) in ("yes", "yes anyway") and b["companies"][key(r["city"], x["company"])].get("done") == answer(x["go_ahead"])]; OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["city", *export.COLS, *COLS]); w.writeheader(); w.writerows({k: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for k, v in x.items()} for x in L)
    return len(L)
