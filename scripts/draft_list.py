"""Write one run's list as output/Nuremberg-leads-draft.csv."""
import sys
from engine import run, export
L = export.ordered(run.load(sys.argv[1])["ranking"])
print(export.write(L, run.ROOT / "output" / "Nuremberg-leads-draft.csv"), len(L)); print([(x["name"], x["group"], x["score"], x["confidence"]) for x in L[:11]])
