"""Gate 2: ten named Nuremberg companies, checked by hand afterwards."""
from engine import run
N = ["netlogix GmbH", "msg systems AG", "SINC GmbH", "Ingentis Softwareentwicklung GmbH", "ING-DiBa AG", "novaCapta GmbH", "adorsys GmbH & Co. KG", "ASTRUM IT GmbH", "KUMAVISION AG", "SOFiSTiK AG"]
r = run.start("Nürnberg", companies=N)
for f in run.STEPS.values(): r = f(r["id"])
for c in r["companies"]:
    print("=====", c["name"], "|", c["status"], c.get("why", ""), "|", c.get("website"), c.get("found_by"), "|", (c.get("address") or {}).get("street"), (c.get("address") or {}).get("town"), "| ads", len(c["ads"]), c["tried"][:4] if c["status"] != "confirmed" and "tried" in c else "")
    for e in c.get("evidence", []): print("  OK ", e["field"], "|", e["value"][:70], "|", e["quote"][:150], "|", e["url"][:95], e["date"])
    for e in c.get("rejected", []): print("  BAD", e["field"], "|", e["value"][:45], "|", e["quote"][:90], "|", e["why"])
for x in r["ranking"]: print("->", x["name"], x["fit"], x["fit_reasons"], x["headcount"], x["headcount_label"], x["canteen"], x["decision_maker"], x["points"], x["confidence"])
print(r["log"], run.llm.spent(), run.evidence.search.used())
