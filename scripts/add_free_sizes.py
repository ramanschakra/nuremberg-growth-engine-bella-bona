"""Add sizes from free_sizes.json after reading each quote. add_free_sizes.py RUN; the companies read and accepted are listed here."""
import json, sys
from engine import run, evidence
OK = {"A. SCHWEIZER GmbH": ("headcount_total", 200), "GfE Metalle und Materialien GmbH": ("headcount_total", 500), "Dehn Instatec GmbH": ("headcount_total", 400), "Frankonia EMC-Test-Systems GmbH": ("headcount_total", 160), "Metz Consumer Electronics GmbH": ("headcount_local", 150),
      "Loesch Verpackungstechnik": ("headcount_total", 400), "Pantel Elektronik": ("headcount_total", 70), "Quanos Solutions GmbH": ("headcount_total", 300), "Salbaum": ("headcount_total", 80), "Schmetterling International GmbH u. Co. KG": ("headcount_total", 250), "neumeier AG": ("headcount_total", 170), "infoteam Software AG": ("headcount_total", 300), "SIMM Spielwaren GmbH": ("headcount_local", 60)}
r = run.load(sys.argv[1]); H = json.load(open(run.ROOT / "data" / "free_sizes.json"))
for c in r["companies"]:
    if c["name"] in OK and c["name"] in H:
        f, n = OK[c["name"]]; q = next((h for h in H[c["name"]] if str(n) in h[1]), None)
        if q and not any(e["field"] == f and evidence.flat(e["quote"]) == evidence.flat(q[1]) for e in c["evidence"]): c["evidence"].append(dict(field=f, value=str(n), quote=q[1], url=q[2], date=None, n=evidence.sites(q[1], r["city"]))); print("added", c["name"], n)
run.save(r)
