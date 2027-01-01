"""Show which boxes ran in the last n8n runs."""
import json, sqlite3, sys
from engine.run import ROOT
d = sqlite3.connect(f"file:{ROOT}/.n8n-data/.n8n/database.sqlite?mode=ro", uri=True)
for i, s in d.execute("select id,status from execution_entity order by id desc limit ?", (int(sys.argv[1]) if len(sys.argv) > 1 else 3,)):
    x = json.loads(d.execute("select data from execution_data where executionId=?", (i,)).fetchone()[0])
    rd = next((x[int(v)] for o in x if isinstance(o, dict) for k, v in o.items() if k == "runData"), {}); print(i, s, " > ".join(rd))
