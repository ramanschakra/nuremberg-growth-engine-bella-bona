"""The learning loop: results of the 30 automatic ads in, ranking and ten new briefs out. The numbers in this case study are SIMULATED.
The new briefs have the same five fields as the first ones, so approved ones go straight back into the same automatic run.
python -m creative.learn simulate | rank | propose | make"""
import csv, random, sys
import yaml
from . import batch, checks, writer
from .common import DATA, HERE, OUT, SETTINGS, Ledger, load, now

RESULTS, PROPOSALS = HERE / "results_SIMULATED.csv", DATA / "proposals.yaml"
L = SETTINGS["learning"]
FIELDS = ["data", "id", "idea", "persona", "format", "spend_eur", "clicks", "signups", "qualified_leads"]


def ideas():
    """The ten jokes of the automatic run. idea -> buyer, angle, headline."""
    out = {}
    for a in batch.ads(b := batch.read(), b["batch"]): out.setdefault(a["idea"], dict(persona=a["persona"], angle=a["angle"], hook=a["hook"][0]))
    return out


def simulate(seed=12):
    """Invented results, the same every time, so the loop can be shown without spending on ads."""
    r, out = random.Random(seed), []
    b = batch.read(); pull = {i: r.uniform(.6, 1.7) for i in ideas()}; stopped = {x["id"] for x in load(OUT / b["batch"] / "batch.json", []) if x["state"] in ("failed", "blocked by checks")}
    for a in [*(a for a in batch.ads(b, b["batch"]) if a["id"] not in stopped), dict(id="control", idea="control", persona="all", format="video")]:
        q = pull.get(a["idea"], 1.0); spend = 60 if a["id"] != "control" else 180
        clicks = max(1, round(spend / r.uniform(1.6, 2.6) * q)); sign = sum(r.random() < .13 * q for _ in range(clicks)); lead = sum(r.random() < .45 for _ in range(sign))
        out.append(dict(data="SIMULATED", id=a["id"], idea=a["idea"], persona=a["persona"], format=a["format"], spend_eur=spend, clicks=clicks, signups=sign, qualified_leads=lead))
    with RESULTS.open("w", newline="") as f: w = csv.DictWriter(f, FIELDS); w.writeheader(); w.writerows(out)
    return out


def results():
    rows = list(csv.DictReader(RESULTS.open()))
    for r in rows:
        for k in ("spend_eur", "clicks", "signups", "qualified_leads"): r[k] = float(r[k])
        if r["data"] not in ("SIMULATED", "REAL"): raise ValueError("every row must say SIMULATED or REAL")
    return rows


def rank(rows, by="idea"):
    """Cost per qualified lead. All ideas are compared by the same measure: if one of them has too few leads, everybody is compared by
    cost per sign-up. Ideas without enough sign-ups are not ranked at all."""
    g = {}
    for r in rows:
        x = g.setdefault(r[by], dict(name=r[by], persona=r["persona"], spend=0, clicks=0, signups=0, leads=0))
        for a, b in (("spend", "spend_eur"), ("clicks", "clicks"), ("signups", "signups"), ("leads", "qualified_leads")): x[a] += r[b]
    enough = [x for x in g.values() if x["signups"] >= L["min_signups"]]; thin = [x for x in g.values() if x["signups"] < L["min_signups"]]
    measure = "leads" if enough and all(x["leads"] >= L["min_leads"] for x in enough) else "signups"
    for x in enough: x["cost"] = round(x["spend"] / x[measure], 2)
    return dict(measure={"leads": "cost per qualified lead", "signups": "cost per sign-up"}[measure], ranked=sorted(enough, key=lambda x: x["cost"]), too_thin=thin)


def explain(rows):
    r = rank(rows); kind = "SIMULATED" if any(x["data"] == "SIMULATED" for x in rows) else "real"
    control = next((x for x in r["ranked"] if x["name"] == "control"), None)
    out = [f"{kind} results. Measure: {r['measure']}."]
    out += [f"{i}. {x['name']}: EUR {x['cost']:.2f} ({x['signups']:.0f} sign-ups, {x['leads']:.0f} qualified leads)" + ("  <- " + L["control"] if x is control else " beats the control" if control and x["cost"] < control["cost"] else "") for i, x in enumerate(r["ranked"], 1)]
    out += [f"Too thin to judge: {x['name']} ({x['signups']:.0f} sign-ups)" for x in r["too_thin"]]
    return "\n".join(out)


def propose(ledger=None):
    """Ten briefs for the next automatic run, each waiting for approved: true. The hooks pass the same word checks as finished ads."""
    ledger, city, known = ledger or Ledger(), batch.read()["briefs"][0]["city"], ideas()
    best = [x["name"] for x in rank(results())["ranked"] if x["name"] in known]
    if len(best) < 2: return []
    formats = [x["name"] for x in rank([r for r in results() if r["id"] != "control"], "format")["ranked"]] or ["image"]; people = list(dict.fromkeys(b["persona"] for b in known.values())); plan = []
    for i in best[:2]: plan += [dict(kind="new version", idea=i, persona=known[i]["persona"], angle=known[i]["angle"])] * L["versions"]
    for n in range(L["other_personas"]):
        i = best[n % 2]; plan.append(dict(kind="other persona", idea=i, persona=[p for p in people if p != known[i]["persona"]][n], angle=known[i]["angle"]))
    for n in range(L["new_ideas"]): plan.append(dict(kind="new idea", idea=None, persona=people[-1 - n], angle=""))
    old = "\n".join("- " + b["hook"] for b in known.values())
    ask = "\n".join(f"{n}: {p['kind']}. Reader: {p['persona']}. " + (f"Idea to vary, with a clearly different situation: {p['angle']} The headline that worked: {known[p['idea']]['hook']}" if p["angle"] else "Invent a new everyday lunch situation in an office that none of the old hooks uses.") for n, p in enumerate(plan))
    fake = dict(persona="see each line", city=city, joke_numbers=["12", "1"])
    item = dict(type="object", additionalProperties=False, required=["n", "angle", "hook"], properties=dict(n=dict(type="integer"), angle=dict(type="string", description="one English sentence that describes the idea"), hook=writer._pair("hook, German at most 60 characters")))
    schema = dict(type="object", additionalProperties=False, required=["briefs"], properties=dict(briefs=dict(type="array", items=item)))
    good, why = {}, []; ledger.ad = "learning"
    for _ in range(2):
        todo = [n for n in range(len(plan)) if n not in good]
        if not todo: break
        got = writer.use("text")("writer", writer._rules(fake) + f"\n\nThese hooks were written by people and set the bar for tone, length and clarity. Do not repeat them:\n{old}\n\nEach hook is ONE thing somebody could say or read out loud, a whole sentence or question, no line breaks, no lists, no form fields. A stranger must get it at once. If it needs the idea explained, write a simpler one.\n\nWrite one brief for each of these lines: {todo}\n{ask}" + ("\nRefused last time: " + "; ".join(why) if why else ""), schema, 4000, ledger)["briefs"]
        for b in got:
            if b["n"] not in todo or b["n"] in good: continue
            ad = dict(plan[b["n"]], angle=b["angle"], hook=[b["hook"]["de"], b["hook"]["en"]], joke_numbers=["12", "1"], format="image", copy={}, city=city)
            bad = (["a hook is one line of at most 60 characters"] if "\n" in ad["hook"][0] or len(ad["hook"][0]) > 62 else []) + checks.brief(ad) + [x for _, x in checks.words(ad, dict(hook=dict(text=ad["hook"][0], en=ad["hook"][1], kind="joke")))]
            if bad: why += bad
            else: good[b["n"]] = b
    out = [dict(approved=False, kind=p["kind"], based_on=p["idea"], hook_en=good[n]["hook"]["en"], brief=dict(buyer=p["persona"], format=formats[n % min(3, len(formats))], city=city, hook=good[n]["hook"]["de"], angle=good[n]["angle"])) for n, p in enumerate(plan) if n in good]          # the three best formats take turns
    DATA.mkdir(parents=True, exist_ok=True)
    PROPOSALS.write_text(f"# Proposed on {now()} from {results()[0]['data']} results. Nothing is made until you set approved: true, then: python -m creative.learn make\n" + yaml.safe_dump(dict(batch="next-round", title="Next round, from what worked", proposals=out), allow_unicode=True, sort_keys=False, width=200))
    return out


def approved():
    """The approved briefs in the shape of the automatic run."""
    b = yaml.safe_load(PROPOSALS.read_text()); return dict(batch=b["batch"], title=b["title"], briefs=[x["brief"] for x in b["proposals"] if x.get("approved") is True])


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "rank"
    if what == "simulate": print(len(simulate()), "simulated rows in", RESULTS.name)
    elif what == "rank": print(explain(results()))
    elif what == "propose": [print(f"{x['kind']}, {x['brief']['buyer']}, {x['brief']['format']}: {x['brief']['hook']}") for x in propose()]
    elif what == "make":
        b = approved()
        if b["briefs"]: f = DATA / "next-round.yaml"; f.write_text(yaml.safe_dump(b, allow_unicode=True, sort_keys=False, width=200)); batch.run(f)
        else: print("no proposal has approved: true, so nothing was made")
