"""The workflow steps. n8n calls them one by one; `python -m engine.run Nürnberg` runs them all."""
import json, re, sys, time, threading, yaml, concurrent.futures as cf
from .places import canonical, names
from . import care, contacts, jobs, news, search, osm, directories, sizes, store as st, identify, evidence, score, export, llm, fetch
ROOT = st.ROOT; STORE = st.Store(); LOCK = threading.Lock()
def config(): return yaml.safe_load((ROOT / "config.yaml").read_text())
def path(rid): return ROOT / "data" / "runs" / f"{rid}.json"
def load(rid):
    if not rid.replace("-", "").isalnum(): raise ValueError("bad run id")
    return json.loads(path(rid).read_text())
def save(r):
    with LOCK: path(r["id"]).parent.mkdir(parents=True, exist_ok=True); path(r["id"]).write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r
def new_id():
    """The start time, moved on by a second when another run already has it."""
    t = time.time()
    with LOCK:
        while path(i := time.strftime("%Y%m%d-%H%M%S", time.localtime(t))).exists(): t += 1
        path(i).parent.mkdir(parents=True, exist_ok=True); path(i).write_text("{}"); return i
def start(city, limit=10, radius=None, only=None, companies=None, base=None):
    """base = an earlier run with a smaller radius; its companies are not looked at again."""
    city = canonical(city)
    if not identify.geocode(STORE, city + ", Deutschland"): raise ValueError(f"City not found: {city}")
    return save(dict(id=new_id(), city=city, limit=int(limit), radius=int(radius or config()["search"]["radius_steps_km"][-1 if only and only.strip() else 0]), only=only, names=companies or ([only.strip()] if only and only.strip() else None), base=base, ai=llm.which(), started=time.strftime("%F %T"), log=[]))
def source_jobs(rid):
    r = load(rid); c = config()
    if r.get("names"): r["raw"] = {}; r["found"] = len(r["names"]); return save(r)  # a list of given companies needs no search
    o, rem, err = jobs.discover(STORE, r["city"], r["radius"], c)
    if r["only"]: o = [e for e in o if r["only"].lower() in e["name"].lower()]
    r["raw"] = dict(jobs=o); r["removed_by_name"] = len(rem); r["log"] += err; return save(r)
def _source(key, label, find):
    """One more place to look. If it fails, the run goes on without it and says so in the log."""
    def step(rid):
        r = load(rid)
        if r.get("only") or r.get("names"): return r  # one named company does not need the other sources
        try: r["raw"][key] = find(r)
        except Exception as e: r["raw"][key] = []; r["log"].append(f"{label} source failed: {type(e).__name__}")
        return save(r)
    return step
source_web = _source("web", "web search", lambda r: list(search.discover(STORE, r["city"], config()["search"]["topics"])))
source_map = _source("map", "map", lambda r: [x for x in osm.discover(STORE, r["city"], r["radius"]) if x["website_hint"]])
def _directories(r):
    ds, notes = directories.discover(STORE, r["city"], config()); r["log"] += notes; return ds
source_directories = _source("directories", "directory", _directories)
def merge(rid):
    """One list from all sources. Each company remembers every source that found it."""
    r = load(rid); c = config()
    if r.get("names"): r |= dict(found=len(r["names"]), removed_by_name=0, limit=len(r["names"]), employers=[jobs.by_name(STORE, r["city"], r["radius"], n) | dict(named=True) for n in r["names"]]); return save(r)
    raw = r["raw"]; o = raw["jobs"]; known = {jobs.norm(e["name"]): e for e in o}
    for e in o: e["found_in"] = ["job ads"]
    for n in raw.get("web", []):
        if jobs.excluded(n["name"], c["exclude_name_words"]): continue
        m = known.get(jobs.norm(n["name"]))
        if m: m["found_in"].append("web search"); m["seed_pages"] = n["seed_pages"]
        else: o.insert(0, jobs.by_name(STORE, r["city"], r["radius"], n["name"]) | dict(found_in=["web search"], seed_pages=n["seed_pages"]))
    for key, label in (("map", "map"), ("directories", "local directory")):
        for x in raw.get(key, []):
            k = jobs.norm(x["name"])
            if not k or jobs.excluded(x["name"], c["exclude_name_words"]): continue
            if k in known:
                m = known[k]
                if label not in m["found_in"]: m["found_in"].append(label)
                m.setdefault("website_hint", x.get("website_hint"))
            else: known[k] = x | dict(found_in=[label]); o.append(known[k])
    if r.get("base"):
        done, b = set(), r["base"]
        while b: x = load(b); done |= {jobs.norm(e["name"]) for e in x["employers"]}; b = x.get("base")
        o = [e for e in o if jobs.norm(e["name"]) not in done]
    r |= dict(found=len(o), employers=o); r.pop("raw"); return save(r)
def discover(rid):
    for f in (source_jobs, source_web, source_map, source_directories, merge): r = f(rid)
    return r
def confirm(rid):
    r = load(rid); out = []; done = [0]; total = min(len(r["employers"]), r["limit"])
    def one(e):
        done[0] += 1
        if done[0] % 50 == 0: print(f"  confirming {done[0]} of {total}", flush=True)
        try:
            c = identify.confirm(STORE, e, r["city"], r["radius"])
            if c["status"] == "confirmed": evidence.pick_pages(STORE, c)
            return c
        except Exception as x: return dict(name=e["name"], ads=e["ads"], status="error", why=type(x).__name__)
    with cf.ThreadPoolExecutor(12) as ex: out = list(ex.map(one, r["employers"][:r["limit"]]))
    seen = {}
    for c in out:
        w = c.get("website") if c["status"] == "confirmed" else None
        if w in seen and w:
            a = seen[w]; a["ads"] += [x for x in c["ads"] if x not in a["ads"]]; a["found_in"] = sorted(set(a["found_in"] + c["found_in"])); a["seed_pages"] += c.get("seed_pages", []); c |= dict(status="duplicate", why=f"same website as {a['name']}")
        elif w: seen[w] = c
    r["companies"] = out; return save(r)
def collect(rid):
    r = load(rid)
    def one(c):
        try:
            if "evidence" not in c: c["evidence"], c["rejected"], c["pages"] = evidence.collect(STORE, c, r["city"])
            def add(level):  # adds facts, never removes earlier ones
                ev2, bad2, pages2 = evidence.collect(STORE, c, r["city"], level)
                have = {(e["field"], evidence.flat(e["quote"])) for e in c["evidence"]}
                c["evidence"] += [e for e in ev2 if (e["field"], evidence.flat(e["quote"])) not in have]; c["rejected"] += bad2; c["pages"] = pages2; c["searched"] = level
            if not c.get("searched") and score.worth_searching(c, c["evidence"], config()): add(1)
            r["log"] += [f"{c['name']}: {b['why']}" for b in c["rejected"] if b["why"].startswith("AI step failed")]
        except Exception as x: c["evidence"], c["rejected"], c["pages"] = c.get("evidence", []), c.get("rejected", []), c.get("pages", []); r["log"].append(f"{c['name']}: {type(x).__name__}")
    todo = [c for c in r["companies"] if c["status"] == "confirmed" and ("evidence" not in c or not c.get("searched"))]
    with cf.ThreadPoolExecutor(5 if llm.which() == llm.MODEL else 1) as ex: list(ex.map(one, todo))
    return save(r)
def recheck(r):
    """Apply today's rules to the saved quotes again, so a rule change never needs new page visits or AI calls."""
    for x in r["companies"]:
        if x["status"] != "confirmed": continue
        a = x.get("address") or {}; keep = []
        for e in x.get("evidence", []):
            if e["field"] in ("locations", "headcount_total"): e["n"] = evidence.sites(e["quote"], r["city"])
            if e["field"] == "news" or e["field"] in care.KINDS: keep.append(e); continue  # already tested by news.py
            if e["field"] == "person" and e.get("kind"): keep.append(e); continue  # already tested by contacts.py, with the brief's wider list of buyers
            why = evidence.check(e, dict(url=e["url"] or "", text=e["quote"], title=e.get("title")), r["city"], a.get("street") or "", a.get("town") or "", x["name"])
            if why: x.setdefault("rejected", []).append(e | dict(why=why))
            else: keep.append(e)
        x["evidence"] = keep
def hand_checks(r):
    """Decisions made after reading the sources, with who checked and where. Kept in one visible file, never hidden in the code."""
    import csv
    p = ROOT / "review" / "hand_checks.csv"; H = list(csv.DictReader(p.open())) if p.exists() else []
    for x, h in ((x, h) for x in r["ranking"] for h in H if same(h["company"], x["name"]) and h["city"] == r["city"]):
        x["hand_check"] = "; ".join(filter(None, [x.get("hand_check"), h["decision"] + ": " + h["reason"]]))
        if h["decision"] == "canteen" and x["group"]: x["group"], x["fit"], x["canteen"], x["canteen_source"] = "D", "has a canteen", "own or shared canteen", h["source"]
        if h["decision"] == "canteen_likely" and x["group"]: x["canteen"], x["canteen_source"] = "likely: " + h["reason"], h["source"]
        if h["decision"] == "size_unconfirmed" and x["group"] == "A": x["group"], x["fit"], x["headcount"], x["headcount_label"] = "B", "likely", None, "likely 50+, size to confirm: " + h["reason"]
        if h["decision"] in ("local_size", "local_estimate") and (x["group"] or x["fit_reasons"] == ["on-site headcount unknown"]):  # the reason starts with the number; an estimate says how it was worked out
            n = int(h["reason"].split()[0]); x["headcount"], x["headcount_label"], x["headcount_source"], x["confidence"] = n, "stated" if h["decision"] == "local_size" else f"estimated, worst case {n}: " + h["reason"].split(" ", 1)[1], h["source"], "medium"
            if x["group"] != "D": x["group"], x["fit"], x["fit_reasons"] = "A", "yes", []
        if h["decision"] == "needs_research": x["group"], x["fit"], x["fit_reasons"] = "", "needs research", [h["reason"]]
        if h["decision"] == "address" and x["address"]: x["address"] = x["address"] | dict(zip(("street", "plz", "town"), (v.strip() for v in h["reason"].split("|")))); g, centre = identify.geo_plz(STORE, x["address"]["plz"], x["address"]), identify.geocode(STORE, r["city"] + ", Deutschland"); x["address"]["km"] = round(identify.km(centre, g), 1) if g and centre else None
        if h["decision"] == "decision_maker":
            o = contacts.order(); at = lambda k: o.index(k) if k in o else len(o); k = contacts.kind(h["reason"]) or "unknown"
            if at(k) > at(x["decision_maker_type"]):  # the engine found somebody closer to the staff; a checked director stays as second contact
                if k == "Managing director": x["second_contact"], x["second_contact_source"] = h["reason"], h["source"]
                continue
            if x["decision_maker_type"] == "Managing director" and k != "Managing director": x["second_contact"], x["second_contact_source"] = x["decision_maker"], x["decision_maker_source"]
            x["decision_maker"], x["decision_maker_source"], x["decision_maker_type"] = h["reason"], h["source"], k
        if h["decision"] == "remove": x["fit"], x["group"], x["fit_reasons"] = "no", "", None; x["fit_reasons"] = [f"removed after reading the source ({h['checked_by']}): " + h["reason"]]
def website_changes(r):
    """Differences between a company's page now and its archived copy of about a year ago, each read in both versions."""
    import csv
    p = ROOT / "review" / "website_changes.csv"; H = list(csv.DictReader(p.open())) if p.exists() else []
    for x in r["companies"]:
        if "evidence" not in x: continue
        x["evidence"] = [e for e in x["evidence"] if e["field"] != "change"] + [dict(field="change", value=h["kind"], quote=f"Then: {h['then']}. Now: {h['now']}", url=h["url"], date=None, old_copy=h["old_copy"]) for h in H if same(h["company"], x["name"]) and h["city"] == r["city"]]
def drop_rejected(r):
    for x in r["companies"]:
        if x.get("evidence"): x["evidence"] = [e for e in x["evidence"] if not rejected(x["name"], e["url"] or "", r["city"]) and (e["field"] != "news" or news.event(e["quote"], x["name"]))]
def remember(r):
    """Search results change from day to day. Facts found for the same website in the last full run are kept, with their sources and dates."""
    old = sorted((p for p in (ROOT / "data" / "runs").glob("*-all.json") if p.stem != r["id"] and p.stem < r["id"]), reverse=True); host = lambda c: (c.get("website") or "").split("//")[-1].removeprefix("www.")
    prev = next((o for o in (json.loads(p.read_text()) for p in old[:6]) if o["city"] == r["city"]), None)
    if not prev: return 0
    P = {host(c): c for c in prev["companies"] if c.get("evidence") and host(c)}; n = 0
    for c in r["companies"]:
        p = P.get(host(c)) if c.get("evidence") is not None or c["status"] == "confirmed" else None
        near = lambda x: (x.get("address") or {}).get("plz")
        if not p or not (same(p["name"], c["name"]) or near(p) and near(p) == near(c)): continue  # two companies can share one website
        fresh = {e["field"] for e in c.get("evidence") or [] if not e.get("remembered")}
        have = {(e["field"], e["quote"]) for e in c.get("evidence") or []}
        add = [e | dict(remembered=prev["id"]) for e in p["evidence"] if e["field"] != "change" and not (e["field"].startswith("headcount") and e["field"] in fresh) and (e["field"], e["quote"]) not in have]
        c["evidence"] = (c.get("evidence") or []) + add; n += len(add)
        if not c.get("office_count") and p.get("office_count"): c["office_count"] = p["office_count"]
    r["remembered_from"] = prev["id"]; return n
def find_sizes(rid):
    """Automatic size research for companies still without a number. Saved with each company; not part of the normal run yet."""
    r = load(rid); c = config(); open_ = {x["name"] for x in r.get("ranking", []) if not x.get("headcount") and (x["group"] or x["fit_reasons"] == ["on-site headcount unknown"])}
    def one(x):
        try: x["size_check"] = sizes.decide(STORE, x, r["city"], c["fit"]["min_onsite"])
        except Exception as e: r["log"].append(f"{x['name']}: size research failed, {type(e).__name__}")
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(one, [x for x in r["companies"] if x["status"] == "confirmed" and x["name"] in open_]))
    save(r); return rank(rid)
def rank(rid):
    r = load(rid); c = config(); recheck(r); drop_rejected(r); website_changes(r)
    def offices(x):  # only companies with a published total and no local number need an estimate
        E = x.get("evidence", []); T = [evidence.number(e["value"]) or 0 for e in E if e["field"] == "headcount_total"]
        if T and min(T) >= c["fit"]["min_onsite"] and len(score.outdated_local(E)) == sum(e["field"] == "headcount_local" for e in E):
            x["head_office_here"] = identify.head_office_here(STORE, x, r["city"], r["radius"])
            x["office_count"] = identify.count_offices(STORE, x) if x["head_office_here"] else None
    def dates(x):  # a local headcount without a date: read the date the page itself carries
        for e in x.get("evidence", []):
            if e["field"] == "headcount_local" and not e.get("date") and "published" not in e and e.get("url"): e["published"] = fetch.published(STORE, e["url"])
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(dates, [x for x in r["companies"] if x["status"] == "confirmed"]))
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(offices, [x for x in r["companies"] if x["status"] == "confirmed"]))
    r["ranking"] = score.rank([score.assess(x, x.get("evidence", []), c) for x in r["companies"] if x["status"] == "confirmed"]); found = {x["name"]: x["size_check"] for x in r["companies"] if x.get("size_check")}
    for x in r["ranking"]: sizes.apply(x, found.get(x["name"]))
    hand_checks(r); return save(r)
def signals(rid):
    """Only for companies that fit: all their open local jobs, their career page, and one search for office moves. Then rank again."""
    r = rank(rid); fit = {x["name"]: x["fit"] for x in r["ranking"] if x["fit"] in ("yes", "likely", "possible")}; today = time.strftime("%F")
    def one(c):
        try:
            town = (c.get("address") or {}).get("town") or r["city"]; rx = names(r["city"]) + "|" + names(town)
            single = max((evidence.sites(e["quote"], r["city"]) or 0 for e in c["evidence"]), default=0) == 1 and (c.get("office_count") or {}).get("n", 1) == 1  # one office must be stated, not guessed
            ads = jobs.by_name(STORE, r["city"], r["radius"], c["name"])["ads"] + jobs.career_page(STORE, c["home"], rx, single, today); have = {jobs.title_key(a["title"]) for a in c["ads"]}
            c["ads"] = [a for a in c["ads"] if a.get("ref")]; have = {jobs.title_key(a["title"]) for a in c["ads"]}  # career-page jobs are read again each time
            c["ads"] += [a for a in ads if jobs.title_key(a["title"]) not in have]
            if c.get("searched", 0) < 2 and c["name"] in fit:
                ev2, bad2, _ = evidence.collect(STORE, c, r["city"], 2); have = {(e["field"], evidence.flat(e["quote"])) for e in c["evidence"]}
                c["evidence"] += [e for e in ev2 if (e["field"], evidence.flat(e["quote"])) not in have]; c["rejected"] += bad2; c["searched"] = 2
            c["evidence"] += evidence.from_ads(STORE, c, r["city"])
            if c["name"] in fit and c.get("canteen_searched") != 2 and score.canteen(c["evidence"], c)[0] != "own or shared canteen":
                c["evidence"] += evidence.find_canteen(STORE, c, r["city"], score.canteen(c["evidence"], c)[0].startswith("unknown")); c["canteen_searched"] = 2
            have = {evidence.flat(e["quote"]) for e in c["evidence"] if e["field"] == "person"}
            if c["name"] in fit: c["evidence"] = [e for e in c["evidence"] if e["field"] not in care.KINDS] + care.find(STORE, c)
            if c["name"] in fit: c["evidence"] += [e for e in contacts.find(STORE, c) if evidence.flat(e["quote"]) not in have]
            for e in c["evidence"]:  # an undated move on a news page: read the date the page itself carries
                if e["field"] == "office_change" and not e["date"] and e["url"] and not re.search(r"geschichte|history|ueber-uns|about|unternehmen/?$", e["url"]): e["date"] = fetch.published(STORE, e["url"])
        except Exception as x: r["log"].append(f"{c['name']}: signals failed, {type(x).__name__}")
    with cf.ThreadPoolExecutor(5) as ex: list(ex.map(one, [c for c in r["companies"] if c["status"] == "confirmed" and c["name"] in fit]))
    save(r); return company_news(rid)
def same(a, b):
    """The same company under slightly different names, such as Paessler and Paessler AG."""
    k = lambda n: re.sub(r"\W", "", re.sub(r"\b(?:gmbh|ag|se|eg|kg|co|ohg|mbb|partg|kgaa|e\.? ?v)\b|&", " ", identify.slug(n.lower()))); return k(a) == k(b) and bool(k(a))
def rejected(name, url, city):
    """News hits somebody read and found to be wrong, with the reason, in review/rejected_news.csv."""
    import csv
    p = ROOT / "review" / "rejected_news.csv"
    return p.exists() and any(h["city"] == city and same(h["company"], name) and h["url_contains"] in url for h in csv.DictReader(p.open()))
def company_news(rid):
    """One news search for each of the highest companies on the list, then rank again."""
    r = rank(rid); cfg = config(); top = [x["name"] for x in export.ordered(r["ranking"]) if x["group"] in ("A", "B", "C")][:cfg.get("news_for_top", 25)]
    def one(c):
        try:
            c["evidence"] = [e for e in c["evidence"] if e["field"] != "news"] + [e for e in news.find(STORE, c, r["city"]) if not rejected(c["name"], e["url"], r["city"])]
        except Exception as x: r["log"].append(f"{c['name']}: news failed, {type(x).__name__}")
    with cf.ThreadPoolExecutor(5) as ex: list(ex.map(one, [c for c in r["companies"] if c["status"] == "confirmed" and c["name"] in top]))
    save(r); return rank(rid)
def finish(rid):
    r = load(rid); r["csv"] = export.write(export.ordered(r["ranking"]), ROOT / "output" / f"{r['city']}-{r['id']}.csv"); r["finished"] = time.strftime("%F %T"); return save(r)
def combine(ids):
    """One list from a run and its wider rings. The same website is kept once, from the inner ring."""
    R = [load(i) for i in ids]; out = R[-1] | dict(id=R[0]["id"] + "-all", last_ring=R[-1]["id"], found=sum(r.get("found") or 0 for r in R), limit=sum(r["limit"] for r in R), companies=[], employers=[e for r in R for e in r["employers"]], log=[l for r in R for l in r["log"]]); seen = set()
    for r in R:
        for c in r["companies"]:
            w = (c.get("website") or c["name"]).split("//")[-1].removeprefix("www.")
            if c["status"] == "confirmed" and w in seen: continue
            if c["status"] == "confirmed": seen.add(w)
            out["companies"].append(c | dict(ring_km=r["radius"]))
    remember(out); save(out); return rank(out["id"])
def rings(r):
    """This run and the smaller circles it was built on, inner circle first."""
    out = [r["id"]]
    while r.get("base"): r = load(r["base"]); out.insert(0, r["id"])
    return out
def combine_rings(rid):
    ids = rings(load(rid)); return rank(rid) if len(ids) == 1 else combine(ids)
def listed(r): return sum(x["group"] in ("A", "B", "C") and bool(x.get("enough_signals")) for x in r.get("ranking", []))
def next_radius(r):
    """The next wider circle, or None: the target is met, there is no wider circle, or this was only a small test."""
    c = config(); wider = [k for k in c["search"]["radius_steps_km"] if k > r["radius"]]
    test = r.get("only") or r.get("names") or r["limit"] < r.get("found", 0)
    return wider[0] if wider and not test and listed(r) < c["target_companies"] else None
def widen(rid):
    r = load(rid); k = next_radius(r)
    if not k: raise ValueError("no wider search needed")
    return start(r["city"], r["limit"], k, base=rid.removesuffix("-all") if not r.get("last_ring") else r["last_ring"])
STEPS = dict(source_jobs=source_jobs, source_web=source_web, source_map=source_map, source_directories=source_directories, merge=merge, confirm=confirm, collect=collect, signals=signals, combine=combine_rings, finish=finish)
EXTRA = dict(widen=widen, discover=discover, rank=rank, find_sizes=find_sizes)  # used by the workflow when needed, not in every run
def summary(r):
    s = dict(run=r["id"], city=r["city"], radius=r["radius"], ai=r["ai"], ai_spend_total_usd=round(llm.spent(), 4), employers_found=r.get("found"), removed_by_name=r.get("removed_by_name"), log=r["log"][:5])
    if "companies" in r:
        s["checked"] = {k: sum(c["status"] == k for c in r["companies"]) for k in {c["status"] for c in r["companies"]}}
        s["facts_kept"] = sum(len(c.get("evidence", [])) for c in r["companies"]); s["facts_rejected"] = sum(len(c.get("rejected", [])) for c in r["companies"])
    if "ranking" in r: s["fit"] = sum(x["fit"] == "yes" for x in r["ranking"]); s["listed"] = listed(r); s["groups"] = {g: sum(x["group"] == g for x in r["ranking"]) for g in "ABCD"}; s["next_radius"] = next_radius(r); s["top"] = [dict(company=x["name"], group=x["group"], fit=x["fit"], score=x["score"], signals=[g["signal"] for g in x["signals"]]) for x in export.ordered(r["ranking"])[:10]]
    if "csv" in r: s["csv"] = r["csv"]
    s["full_run"] = not (r.get("only") or r.get("names") or r["limit"] < 1000)  # a small test must not overwrite the shared list
    return s
if __name__ == "__main__":
    a = sys.argv; r = start(a[1], a[2] if len(a) > 2 else 10, only=a[3] if len(a) > 3 else None)
    while True:
        for n, f in list(STEPS.items())[:-1]: r = f(r["id"]); print("done:", n, flush=True)
        if not next_radius(r): break
        r = widen(r["id"]); print("widening to", r["radius"], "km", flush=True)
    r = finish(r["id"])
    print(json.dumps(summary(r), ensure_ascii=False, indent=1))
