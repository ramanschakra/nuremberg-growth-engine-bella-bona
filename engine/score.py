"""Plain rules, no AI. Fit is yes or no; only buying signals earn points."""
import datetime as dt, math, re
from .evidence import number, sites
def age(d, today):
    try: return (today - dt.date.fromisoformat(d[:10])).days
    except (TypeError, ValueError): return None
def fresh(d, cfg, today):
    a = age(d, today)
    if a is None or a < -31 or a > cfg["freshness_days"]["half"]: return 0
    return 1 if a <= cfg["freshness_days"]["full"] else 0.5
from . import contacts
from .identify import MENU
WIDE = re.compile(r"weltweit|worldwide|global|international|gruppe|group|konzern|europa|länder", re.I)
OLD_DAYS = 730
def counted_on(e):
    """When a headcount was true: a year named with it, the source date, or the page's own publishing date. -> date text or None"""
    m = re.search(r"\b(?:bis|stand:?|ende|as of)\s+(?:\w+\s+)?(20\d\d)\b", e["quote"], re.I)
    return f"{m[1]}-12-31" if m else e.get("date") or e.get("published")
def outdated(e, today=None):
    a = age(counted_on(e), today or dt.date.today()); return a is not None and a > OLD_DAYS
def outdated_local(ev):
    """Old local headcounts, and undated copies of the same number on other pages."""
    L = [e for e in ev if e["field"] == "headcount_local" and number(e["value"])]; old = [e for e in L if outdated(e)]; n = {number(e["value"]) for e in old}
    return old + [e for e in L if e not in old and not counted_on(e) and number(e["value"]) in n]
def worst_case(ev, counted=None):
    """Lowest believable size of a local head office, from published numbers only. -> (number, how, evidence) or None
    Lowest published total, minus 10% for rounding or age, divided by the highest published number of offices.
    One assumption, always shown: the head office is not smaller than the average office."""
    T = [e for e in ev if e["field"] == "headcount_total" and number(e["value"])]
    n = max((e.get("n") or sites(e["quote"]) or 0 for e in ev if e["field"] in ("locations", "headcount_total")), default=0)
    said = n; n = max(n, (counted or {}).get("n", 0))
    if not T or n < 1 or (n == 1 and not counted): return None
    if n == 1 and not said: return None  # one address found is no proof of one office, and assuming two gave 202 people where there were 22. Such a company can still be B
    t = min(T, key=lambda e: number(e["value"])); total = number(t["value"])
    if WIDE.search(t["quote"]) and not (t.get("n") or sites(t["quote"])): return None  # a group-wide total cannot be divided by local offices
    low = int(total * 0.9 / n)
    return low, f"estimated, worst case {low}: {total} staff minus 10%, across {n} office{'s' if n > 1 else ''}{'' if said >= n else ' (addresses counted on its website)'}, assuming the head office is not below average", t
def headcount(ev, head_office_here=False, minimum=50, counted=None):
    """-> (low number, label, evidence). Published numbers only: a company-wide total counts only when a source says there is one site."""
    old = outdated_local(ev); ev = [e for e in ev if e not in old]
    pick = lambda f: max((e for e in ev if e["field"] == f), key=lambda e: number(e["value"]) or 0, default=None)
    l = pick("headcount_local")
    if l:
        rows = sorted((e for e in ev if e["field"] == "headcount_local" and number(e["value"])), key=lambda e: number(e["value"])); lo, hi = number(rows[0]["value"]), number(rows[-1]["value"])
        if hi > 1.5 * lo: return lo, f"conflicting, sources say {lo} to {hi}; lowest used", rows[0]
        tot = min((number(e["value"]) for e in ev if e["field"] == "headcount_total" and number(e["value"])), default=hi)
        if 0.6 * hi <= tot < hi: return tot, f"stated {hi}, but the whole company reports {tot}; lower used", l  # one office cannot exceed the company
        return hi, "stated", l
    t = pick("headcount_total"); n = max((e.get("n") or sites(e["quote"]) or 0 for e in ev if e["field"] in ("locations", "headcount_total")), default=0)
    if t and n == 1: return number(t["value"]), "stated, company has one site", t
    w = worst_case(ev, counted) if head_office_here else None
    if w: return w if w[0] >= minimum else (None, f"unknown, size to confirm (worst case {w[0]})", t)
    return None, "unknown", t
def canteen_here(e, ev, c):
    """A large company's general page doesn't say whether this branch has the canteen. A local job ad or a line naming the town does."""
    if not c or c.get("head_office_here") or not (c.get("address") or {}).get("town") or "arbeitsagentur.de" in e["url"]: return True
    big = max((number(x["value"]) or 0 for x in ev if x["field"] == "headcount_total"), default=0); local = max((number(x["value"]) or 0 for x in ev if x["field"] == "headcount_local"), default=0)
    if not big or big <= 1.5 * local: return True
    town = re.sub(r"\W.*", "", (c.get("address") or {}).get("town") or "").lower(); t = (e["quote"] + " " + e["url"]).lower()
    return any(w in t for w in {town, town.replace("ü", "ue"), "nuremberg" if town == "nürnberg" else town})
def canteen(ev, c=None):
    """An own canteen outranks a subsidy ('own canteen with meal subsidy'). Benefits are read too, since job ads list canteens there."""
    rows = [x for f in ("canteen", "benefit") for x in ev if x["field"] == f and not x["quote"].strip().endswith("?") and not re.search(r"gemeinschaftsküche|teeküche|shared kitchen|in planung|geplant|vor ort in (?!" + (re.sub(r"\W.*", "", ((c or {}).get("address") or {}).get("town") or "") or "$") + r")[A-ZÄÖÜ]", x["quote"], re.I)]  # a question is not a fact
    rules = [("none", r"\b(?:keine?[nr]?|ohne|no|without)\s+(?:\w+\s+){0,2}(?:kantine|canteen|betriebsrestaurant|mitarbeiterrestaurant)(?![^.!?]*\?)|kantine\s+(?:gibt es|haben wir)\s+(?:nicht|keine)"),
        ("own or shared canteen", r"\b(?:betriebs|firmen|werks|haus)?kantinen?\b(?!\s*-?\s*zuschuss)|canteen|betriebsrestaurant|mitarbeiterrestaurant|personalrestaurant|\bmensa\b|\bcasino"),
        ("meal subsidy", r"kantinenzuschuss|essens?-?zuschuss|essensgeld|lunch.?card|sodexo|edenred|pluxee|essensgutschein"), ("other provider", r"foodji|smartes? kühlschrank|smunch|lieferdienst|catering|caterer")]
    elsewhere = None
    for label, rx in rules:
        for e in rows:
            if not re.search(rx, e["quote"], re.I): continue
            if label.startswith("own") and not canteen_here(e, ev, c): elsewhere = elsewhere or e; continue
            return label, e
    return ("unknown here, the company mentions one without naming the site", elsewhere) if elsewhere else ("unknown", None)
def worth_searching(c, ev, cfg):
    """Spend web searches only when the free pages have not already ruled the company out."""
    n = headcount(ev)[0]; total = max((number(e["value"]) or 0 for e in ev if e["field"] == "headcount_total"), default=None)
    ind = next((e["value"] for e in ev if e["field"] == "industry"), None)
    if n is None and not total and len(c.get("ads", [])) < 2 and not c.get("seed_pages") and not c.get("named"): return False  # nothing suggests 50+ people
    return not (canteen(ev, c)[0] == "own or shared canteen" or (ind and ind not in cfg["fit"]["industries"]) or (n is not None and n < cfg["fit"]["min_onsite"]) or (n is None and total and total < cfg["fit"]["min_onsite"]))
NOT_WORKPLACE = re.compile(r"werkstud|ausbildung|azubi|prakti|trainee|consultant|berater|beratung|entwickl|software|developer|engineer|vertrieb|sales|systeme", re.I)
def WORKPLACE(title, cfg):
    """An office or HR role in the company itself, not a trainee and not someone selling HR services."""
    t = re.sub(r"[-–/]+", " ", title.lower())
    return not NOT_WORKPLACE.search(t) and any(re.search(r"\b" + re.escape(w), t) for w in cfg["workplace_role_words"])
def assess(c, ev, cfg, today=None):
    today = today or dt.date.today(); pts, reasons = {}, []
    hc, label, hev = headcount(ev, c.get("head_office_here", False), cfg["fit"]["min_onsite"], c.get("office_count")); can, cev = canteen(ev, c); ind = next((e for e in ev if e["field"] == "industry"), None)
    fail, unknown = [], []
    if c.get("status") != "confirmed": fail.append(c.get("why") or "company not confirmed")
    if hc is None: unknown.append("on-site headcount")
    elif hc < cfg["fit"]["min_onsite"]: fail.append(f"only {hc} people on site")
    if not ind: unknown.append("industry")
    elif ind["value"] not in cfg["fit"]["industries"]: fail.append("industry not in the brief")
    def add(k, share, why, e):
        if share: pts[k] = round(cfg["signals"][k] * share); reasons.append(dict(signal=k, points=pts[k], why=why, url=e.get("url"), date=e.get("date")))
    for e in (x for x in ev if x["field"] == "office_change"):
        k = "office_new_or_larger" if re.search(r"größer|erweiter|eröffn|larger|expand|open|zusätzlich", e["quote"], re.I) else "office_move"
        if not {"office_new_or_larger", "office_move"} & set(pts): add(k, fresh(e["date"], cfg, today), e["quote"][:160], e)
    from .jobs import title_key, ad_link
    ads, refs = {}, set()
    for a in c.get("ads", []):  # one job is one reference and one title; undated or old ads do not count
        g = age(a.get("date"), today)
        if g is None or g > cfg["freshness_days"]["half"] or (a.get("ref") and a["ref"] in refs): continue
        if re.search(r"initiativ|unsolicited", a["title"] or "", re.I): continue  # not an open job
        ads.setdefault(title_key(a["title"]), a); refs.add(a.get("ref"))
    tot = [number(e["value"]) for e in ev if e["field"] == "headcount_total" and number(e["value"])]
    if hc or tot:
        base = max(tot) if not hc else number(hev["value"]) if label.startswith("estimated") else hc  # worst case for hiring is the largest possible office
        need = max(cfg["hiring_rule"]["minimum"], math.ceil(base * cfg["hiring_rule"]["share_of_onsite"]))
        if len(ads) >= cfg["hiring_rule"]["minimum"]:
            a = next(iter(ads.values())); add("hiring_growth", 1 if len(ads) >= need else cfg["hiring_rule"]["partial"], f"{len(ads)} different open local jobs, {need} needed for full points" + (", measured against the full company total" if label.startswith("estimated") or not hc else ""), dict(url=a.get("link") or ad_link(a["ref"]), date=a["date"]))
    for t, a in ads.items():
        if WORKPLACE(t, cfg):
            add("workplace_role", 1, a["title"], dict(url=a.get("link") or ad_link(a["ref"]), date=a["date"])); break
    od = next((e for e in ev if e["field"] == "office_days"), None)
    if od: add("office_days", 1, od["quote"][:160], od)
    nb = next((e for e in ev if e["field"] == "benefit" and re.search(r"\bneu(?:e[nrs]?)?\b|ab sofort|einführ|eingeführt|\bnew\b", e["quote"], re.I) and not re.search(r"küche|kitchen|snack|kaffee|backduft", e["quote"], re.I) and re.search(r"benefit|zuschuss|jobrad|bike|fitness|wellpass|egym|gesundheit|altersvorsorge|essen|lunch|mittag|ticket|kita|urlaub|krankenversicherung|mobilität", e["quote"], re.I)), None)
    if nb: add("new_benefits", fresh(nb["date"], cfg, today), nb["quote"][:160], nb)
    nw = max((e for e in ev if e["field"] == "news"), key=lambda e: 1 if (e.get("starts") or "") > today.isoformat() else fresh(e["date"], cfg, today), default=None)
    if nw: add("company_news", 1 if (nw.get("starts") or "") > today.isoformat() else fresh(nw["date"], cfg, today), nw["quote"][:160] + (f" (from {nw['starts']})" if nw.get("starts") else ""), nw)
    ch = {e["value"]: e for e in ev if e["field"] == "change"}
    if "new_benefits" in ch and "new_benefits" not in pts: add("new_benefits", 0.5, ch["new_benefits"]["quote"][:200], ch["new_benefits"])  # half: new within a year, exact day unknown, and it may only be newly published
    if "office_move" in ch and not {"office_new_or_larger", "office_move"} & set(pts): add("office_move", 0.5, ch["office_move"]["quote"][:200], ch["office_move"])  # half: moved within the last year, exact day unknown
    if "shrinking" in ch: ev = [e for e in ev if e["field"] != "states_growth"]
    for k in cfg.get("supporting_signals", []):
        e = next((e for e in ev if e["field"] == k), None)
        if e: add(k, 1, e["quote"][:160], e)
    order = contacts.order(); found = [e | dict(kind=contacts.kind(e["value"])) for e in ev if e["field"] == "person"]
    d = c.get("director")
    if d and contacts.is_name(re.sub(r"^((Dr|Prof|Dipl)[\w.\-]*\s*(\([A-Z]+\)\s*)?)+", "", d["name"]).strip()): found.insert(0, dict(value=d["name"] + ", " + d["role"], url=d["source"], kind="Managing director"))
    found = [e for e in found if e["kind"] in order]; found.sort(key=lambda e: order.index(e["kind"])); best = found[0] if found else None; boss = next((e for e in found[1:] if e["kind"] == "Managing director"), None) if best and best["kind"] != "Managing director" else None; who = best and dict(name=best["value"], url=best["url"], kind=best["kind"])
    totals = [number(e["value"]) for e in ev if e["field"] == "headcount_total" and number(e["value"])]
    old = max(outdated_local(ev), key=lambda e: number(e["value"]), default=None)
    alone = c.get("head_office_here") and totals and (c.get("office_count") or {}).get("n") == 1 and min(totals) * 0.9 >= cfg["fit"]["min_onsite"]
    likely = not fail and unknown == ["on-site headcount"] and ((c.get("head_office_here") and totals and min(totals) >= cfg["fit"].get("likely_total", 100)) or alone or (old and number(old["value"]) >= cfg["fit"]["min_onsite"]))
    if likely and old and number(old["value"]) >= cfg["fit"]["min_onsite"]: label, hev = f"likely 50+, size to confirm: {number(old['value'])} people here in {counted_on(old)[:4]}, too old to rely on", old
    elif likely: label = f"likely 50+, size to confirm: head office here, {min(totals)} staff in total" + (f" across {n} offices" if (n := max([e.get("n") or 0 for e in ev] + [(c.get("office_count") or {}).get("n", 0)])) > 1 else "")
    possible = not likely and not fail and unknown == ["on-site headcount"] and totals and min(totals) >= cfg["fit"].get("likely_total", 100) and len(ads) >= cfg["fit"].get("branch_min_jobs", 3)
    if possible: label = f"possible 50+, size to confirm: {min(totals)} staff in total, {len(ads)} open jobs here"
    group = "" if fail else "A" if not unknown else "B" if likely else "C" if possible else ""
    unhappy = next((e for e in ev if e["field"] in ("canteen", "benefit") and re.search(r"kantine\W+(?:\w+\W+){0,4}?(?:schließt|geschlossen|schließung|eingestellt)|(?:schließt|schließung|ende)\W+(?:\w+\W+){0,3}?kantine|canteen\W+(?:\w+\W+){0,3}?clos", e["quote"], re.I)), None)
    parked = bool(group) and can == "own or shared canteen" and not unhappy  # a canteen lowers the priority, it never deletes a company
    if parked: group = "D"
    known = sum([bool(c.get("address")), hc is not None, can != "unknown", bool(who)])
    return dict(group=group, name=c["name"], website=c.get("website"), address=c.get("address"), headcount=hc, headcount_label=label, headcount_source=hev and hev["url"], headcount_quote=hev and hev["quote"],
        industry=ind and ind["value"], canteen=can, canteen_source=cev and cev["url"], decision_maker=who and who["name"], decision_maker_source=who and who["url"], decision_maker_type=who["kind"] if who else "unknown", second_contact=boss and boss["value"], second_contact_source=boss and boss["url"],
        fit="no" if fail else "has a canteen" if parked else "likely" if likely else "possible" if possible else "needs research" if unknown else "yes", fit_reasons=fail + (["has a canteen, no sign they are unhappy with it"] if parked else ["canteen is closing"] if unhappy else []) + [u + " unknown" for u in unknown], score=sum(pts.values()), points=pts, signals=reasons, enough_signals=len(pts) >= cfg.get("min_signals", 2), strong_signals=len(set(pts) - set(cfg.get("supporting_signals", []))),
        confidence=["low", "low", "low", "medium", "high"][known], sources=len({e["url"] for e in ev}), open_jobs=len(ads), found_in=c.get("found_in", []))
def rank(rows):
    c = {"high": 0, "medium": 1, "low": 2}
    return sorted(rows, key=lambda r: ({"yes": 0, "likely": 1, "possible": 2, "has a canteen": 3, "needs research": 4, "no": 5}[r["fit"]], -r["score"], r["canteen"] != "none", r["headcount_label"].startswith("estimated"), c[r["confidence"]], -(r["headcount"] or 0), r["name"]))
