"""Freezes the top companies and their sourced facts, so later changes to the ranking don't rewrite our messages.
python -m outreach.snapshot            first time
python -m outreach.snapshot --refresh  after a change to the ranking or to settings.yaml (refused once frozen)
python -m outreach.snapshot --freeze   no more changes"""
import csv, datetime as dt, re, sys
import yaml
from .common import DATA, ROOT, SETTINGS, domain, load, now, save

FILE = DATA / "snapshot.json"
USABLE = {"benefit", "food_perks", "team_events", "states_growth", "headcount_local", "office_change", "news"}


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"[*\ufeff]+", "", s or "")).strip(" -\n")


def fresh(date, today, days):
    return not date or (today - dt.date.fromisoformat(date[:10])).days <= days


def facts(row, company, extra, today, max_age):
    """Only facts with a quote and a link. Canteens, estimates and old news never become a statement in a message."""
    out, seen = [], set()

    def add(kind, quote, url, date):
        q = clean(quote)
        if not q or not url or any(q in s or s in q for s in seen) or any(re.search(p, q) for p in extra.get("no_facts", [])):
            return
        seen.add(q)
        out.append(dict(id=f"F{len(out) + 1}", kind=kind, quote=q, url=url, date=date))

    size_ok = row["headcount_basis"] == "stated"  # estimates and unconfirmed sizes stay out of messages
    for e in company.get("evidence", []):
        if e["field"] not in USABLE or not fresh(e.get("date"), today, max_age):
            continue
        if e["field"] in ("office_change", "news") and not e.get("date"):  # an undated move or expansion may be long over
            continue
        if e["field"] == "headcount_local" and not (size_ok and row["onsite_headcount"] in re.findall(r"\d+", e["quote"])):
            continue
        add({"benefit": "benefit", "headcount_local": "headcount"}.get(e["field"], e["field"]), e["quote"], e["url"], e.get("date"))
    links = row["signal_links"].split()
    ads = [a for a in company.get("ads", []) if a.get("title") and fresh(a.get("date"), today, 200)]
    ads = [dict(a, page=a.get("url") or a.get("link") or (f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{a['ref']}" if a.get("ref") else None)) for a in ads]
    site = extra.get("site") or row["town"]
    ads = [a for a in ads if a["page"] and (site in (a.get("town") or "") or site in a["title"] or a["page"] in links)]
    for a in sorted(ads, key=lambda a: (a["page"] not in links, a["title"]))[:2]:
        add("job_ad", f"Stellenanzeige: {clean(a['title'])}", a["page"], a.get("date"))
    for f in extra.get("facts", []):
        add(f["kind"], f["quote"], f["url"], f.get("date"))
    return out


def approved_rows():
    """Only what Raman approved. Stops, rather than guess, when the file is missing or has no approved company."""
    path = ROOT / SETTINGS["approved"]["csv"]
    if not path.exists(): raise SystemExit(f"{path.name} is missing. Nothing was changed.")
    with open(path, encoding="utf-8-sig") as f: rows = [r for r in csv.DictReader(f) if (r.get("ready_for_outreach") or "").strip().lower() == "yes"]
    if not rows: raise SystemExit(f"{path.name} has no company with ready_for_outreach = yes. Nothing was changed.")
    return rows


def current(snapshot):
    """The snapshot without companies that have left the approved file since. An unreadable or empty file changes nothing."""
    if not SETTINGS["approved_only"]: return snapshot
    try: ok = {domain(r["website"]) for r in approved_rows()}
    except SystemExit as e: print("approved list not used:", e, flush=True); return snapshot
    return snapshot | dict(companies=[c for c in snapshot["companies"] if c["domain"] in ok])


def build(today=None):
    today, only = today or dt.date.today(), SETTINGS["approved_only"]
    source = SETTINGS["approved" if only else "source"]
    rows = approved_rows() if only else list(csv.DictReader(open(ROOT / source["csv"], encoding="utf-8-sig")))
    run = load(ROOT / source["run"])
    if not run:
        raise SystemExit("The Build 1 run named in settings.yaml is missing")
    by_name = {c["name"]: c for c in run["companies"]}  # the name first: several companies can share a website
    extra = yaml.safe_load((ROOT / "outreach" / "companies.yaml").read_text()) or {}
    out = []
    for r in rows:
        d = domain(r["website"])
        if not only and (r["status"] != "lead" or d in SETTINGS["drop"]):  # Raman's approval outranks our own drop list
            continue
        x = extra.get(d, {})
        name = re.sub(r"^(Frau|Herrn?)\s+", "", x.get("contact") or r["decision_maker"])
        out.append(dict(domain=d, rank=int(r["rank"]), company=clean(r["company"]), short=x.get("short") or clean(r["company"]), site=x.get("site") or r["town"], group=r["group"],
                        contact=name.split(",")[0].strip() if name != "unknown" else None, contact_role=name.partition(",")[2].strip(), contact_type=x.get("contact_type") or r["decision_maker_type"],
                        contact_source=x.get("contact_source") or r["decision_maker_source"], canteen=r["canteen"], notes=r["notes"], why_listed=x.get("note", ""),
                        facts=facts(r, by_name.get(r["company"], {}), x, today, SETTINGS["max_fact_age_days"])))
        if len(out) == SETTINGS["top"]:
            break
    return dict(made=now(), source=source, frozen=False, companies=out)


def main(args):
    old = load(FILE)
    if "--freeze" in args:
        save(FILE, old | dict(frozen=True)); return print("Frozen")
    if old and old["frozen"]:
        raise SystemExit("The snapshot is frozen. Set frozen to false in " + str(FILE) + " to change it.")
    if old and "--refresh" not in args:
        raise SystemExit("There is a snapshot already. Use --refresh to replace it.")
    s = build(); save(FILE, s)
    for c in s["companies"]:
        print(f"{c['rank']}. {c['company']} | {c['contact']} ({c['contact_type']}) | {len(c['facts'])} facts")
        for f in c["facts"]: print("    ", f["id"], f["kind"], "|", f["quote"][:110])


if __name__ == "__main__": main(sys.argv[1:])
