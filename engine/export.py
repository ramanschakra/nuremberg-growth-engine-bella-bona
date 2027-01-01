import csv, pathlib
COLS = ["rank", "status", "group", "fit", "score", "confidence", "company", "website", "street", "postcode", "town", "distance_km", "industry", "onsite_headcount", "headcount_basis", "headcount_source", "canteen", "canteen_source", "decision_maker", "decision_maker_type", "decision_maker_source", "second_contact", "second_contact_source", "signal_count", "signals_named_in_brief", "signals", "signal_links", "open_local_jobs", "sources", "found_in", "notes"]
def row(i, r):
    a = r["address"] or {}
    n = len(r["signals"]); status = "has a canteen" if r.get("group") == "D" else "lead" if r.get("enough_signals") else f"waiting: {n} of 2 signals"
    return [i, status, r.get("group") or "", r["fit"], r["score"], r["confidence"], r["name"], r["website"], a.get("street"), a.get("plz"), a.get("town"), a.get("km"), r["industry"] or "unknown", r["headcount"] or "unknown", r["headcount_label"], r["headcount_source"],
        r["canteen"], r.get("canteen_source"), r["decision_maker"] or "unknown", r.get("decision_maker_type") or "unknown", r["decision_maker_source"], r.get("second_contact"), r.get("second_contact_source"), n, r.get('strong_signals', 0), "; ".join(f"{s['signal']} +{s['points']}: {s['why']}" for s in r["signals"]) or "none found yet", " ".join(s["url"] or "" for s in r["signals"]), r["open_jobs"], r["sources"], ", ".join(r["found_in"]), "; ".join(r["fit_reasons"] + (["checked by hand: " + r["hand_check"]] if r.get("hand_check") else []))]
def ordered(ranking):
    """The listed companies. First those with enough buying signals: A (size confirmed or safely estimated), then B, then C; inside each, companies with a likely canteen go last, then more different signals first and then more points. Then the waiting list, then D. Ties go to A, then to higher confidence."""
    L = [x for x in ranking if x["group"]]; conf = ["high", "medium", "low"]
    return sorted(L, key=lambda x: (4 if x["group"] == "D" else 3 if not x.get("enough_signals") else "ABC".index(x["group"]), str(x.get("canteen")).startswith("likely"), -(len(x["signals"]) if x.get("enough_signals") else 0), -x["score"], x["group"], conf.index(x["confidence"])))
def table(ranking, city):
    """The same list as the CSV, one dict per company, for the Google Sheet. n8n writes it as raw values, so nothing can run as a formula."""
    safe = lambda v: "" if v is None else v
    return [dict(city=city) | {k: safe(v) for k, v in zip(COLS, row(i, r))} for i, r in enumerate(ordered(ranking), 1)]
def write(rows, path):
    pathlib.Path(path).parent.mkdir(exist_ok=True, parents=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(COLS)
        for i, r in enumerate(rows, 1): w.writerow(["'" + str(c) if isinstance(c, str) and c[:1] in "=+-@" else c for c in row(i, r)])
    return str(path)
