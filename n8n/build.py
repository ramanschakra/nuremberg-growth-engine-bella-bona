"""Writes n8n/lead-engine.json, so the workflow can be read and changed as code."""
import json, pathlib
N, C = [], {}
def node(name, typ, ver, x, y, params, notes=None, **k):
    N.append(dict(id=name.lower().replace(" ", "-")[:40], name=name, type="n8n-nodes-base." + typ, typeVersion=ver, position=[x, y], parameters=params) | (dict(notes=notes, notesInFlow=True) if notes else {}) | k); return name
def link(a, b, out=0):
    m = C.setdefault(a, dict(main=[]))["main"]
    while len(m) <= out: m.append([])
    m[out].append(dict(node=b, type="main", index=0))
def step(name, path, x, y, notes, body="={{ JSON.stringify({run: $json.run}) }}", **k):
    return node(name, "httpRequest", 4.2, x, y, dict(method="POST", url="http://127.0.0.1:8765/" + path, sendBody=True, specifyBody="json", jsonBody=body, options=dict(timeout=3600000)), notes, **k)
def when(name, x, y, expr, notes):
    return node(name, "if", 2.2, x, y, dict(conditions=dict(options=dict(caseSensitive=True, leftValue="", typeValidation="loose", version=2), combinator="and", conditions=[dict(id="c", leftValue=expr, rightValue="", operator=dict(type="boolean", operation="true", singleValue=True))]), options={}), notes)
form = node("Form: choose a city", "formTrigger", 2.2, 0, 300, dict(formTitle="Find companies for Bella & Bona", formDescription="Case-study prototype. It ranks companies and never contacts anyone.", path="lead-engine", responseMode="lastNode",
    formFields=dict(values=[dict(fieldLabel="City", placeholder="Nürnberg", requiredField=True), dict(fieldLabel="Companies to check", fieldType="number", placeholder="10 for a quick test, 2000 for a full run", requiredField=True), dict(fieldLabel="Only this company (optional)", placeholder="Leave empty for all")]), options={}), webhookId="lead-engine")
sched = node("Every Monday 07:00", "scheduleTrigger", 1.2, 0, 520, dict(rule=dict(interval=[dict(field="weeks", triggerAtDay=[1], triggerAtHour=7)])), "Switched off until Raman turns it on", disabled=True)
usual = node("Usual city", "set", 3.4, 220, 520, dict(mode="raw", jsonOutput=json.dumps({"City": "Nürnberg", "Companies to check": 2000, "Only this company (optional)": ""}, ensure_ascii=False), options={}), "City for the weekly run")
start = step("Start run", "start", 440, 300, "Checks that the city exists", "={{ JSON.stringify({city: $json['City'], limit: $json['Companies to check'], only: $json['Only this company (optional)']}) }}", onError="continueErrorOutput")
bad = node("City not found", "form", 1, 660, 520, dict(operation="completion", completionTitle="That didn't start", completionMessage="We couldn't find that city, or the lead engine isn't running. Please check the spelling and try again.", options={}), webhookId="lead-engine-error")
chain = [step("Source: job ads", "source_jobs", 660, 300, "Federal job agency"), step("Source: web search", "source_web", 880, 300, "Tavily, then OpenAI search"), step("Source: map", "source_map", 1100, 300, "OpenStreetMap"),
    step("Source: local directories", "source_directories", 1320, 300, "Set per city in config.yaml"), step("Merge and remove doubles", "merge", 1540, 300, "Remembers who found what"), step("Confirm companies", "confirm", 1760, 300, "Website, Impressum, address"),
    step("Read and check facts", "collect", 1980, 300, "AI reads, code checks every quote"), step("Find signals and canteens", "signals", 2200, 300, "Jobs, office moves, canteens"), step("Combine and rank", "combine", 2420, 300, "Groups A to D, then points")]
enough = when("Need a wider search?", 2640, 300, "={{ !!$json.next_radius }}", "Under 50 in A, B and C")
widen = step("Search a wider circle", "widen", 2640, 80, "15, then 25, then 40 km")
save = step("Save the list", "finish", 2860, 300, "A CSV on this Mac")
ENV = dict(l.split("=", 1) for l in (pathlib.Path(__file__).parents[1] / ".env").read_text().splitlines() if "=" in l and l.startswith("GOOGLE_"))
SHEET = dict(documentId=dict(__rl=True, mode="id", value=ENV.get("GOOGLE_SHEET_ID", "").strip()), sheetName=dict(__rl=True, mode="name", value="Companies"), authentication="serviceAccount")
CRED = ENV.get("GOOGLE_CREDENTIAL_ID", "").strip()  # the id n8n gave the saved key, not the key itself
if not (SHEET["documentId"]["value"] and CRED) and "--no-sheet" not in __import__("sys").argv: raise SystemExit("GOOGLE_SHEET_ID or GOOGLE_CREDENTIAL_ID is missing in .env, so the sheet steps would be switched off. Add them, or use --no-sheet.")
OFF = dict(disabled=True) if not (SHEET["documentId"]["value"] and CRED) else dict(credentials=dict(googleApi=dict(id=CRED, name="Google Service Account account")), onError="continueErrorOutput")
full = when("Full run?", 3080, 80, "={{ !!$json.full_run }}", "Small tests don't touch the sheet")
clear = node("Empty the Google Sheet", "googleSheets", 4.7, 3300, 80, dict(operation="clear", clear="specificRows", startIndex=1, rowsToDelete=2001, **SHEET), "The next box writes the header again", **OFF)
rows = step("Get the rows", "sheet_rows", 3520, 80, "Same list as the CSV", "={{ JSON.stringify({run: $('Save the list').first().json.run}) }}")
fill = node("Fill the Google Sheet", "googleSheets", 4.7, 3740, 80, dict(operation="append", columns=dict(mappingMode="autoMapInputData", value={}, matchingColumns=[], schema=[]), options=dict(cellFormat="RAW"), **SHEET), "One row per company", **OFF)
ALL = "={{ JSON.stringify({rows: $('%s').all().map(i => i.json)}) }}"  # by name: with "execute once" $input holds only the first row
seen = node("Read your answers", "googleSheets", 4.7, 3520, 80, dict(operation="read", options={}, **SHEET), "The go_ahead column", alwaysOutputData=True, **OFF)
keep = step("Keep your answers", "keep_answers", 3740, 80, "So a new list can't lose them", ALL % "Read your answers")
free = step("Refresh finished", "sheet_done", 4620, 80, "Closer checks may run again", "={{ JSON.stringify({}) }}")
ready = step("Check the rows", "sheet_rows", 3300, 80, "The sheet is only emptied once the new rows are there")
for x in N:
    if x["name"] in (clear, rows, fill): x["position"][0] += 660
    if x["name"] in (clear, rows, fill, seen, keep, free): x.update(retryOnFail=True, maxTries=3, waitBetweenTries=3000)
    if x["name"] in (clear, rows, seen, keep, free): x["executeOnce"] = True
asked = when("Started from the form?", 3080, 300, "={{ $('Form: choose a city').isExecuted }}", "The weekly run has no page to show")
done = node("Show the result", "form", 1, 3300, 300, dict(operation="completion", completionTitle="={{ $json.listed }} companies found around {{ $json.city }} (up to {{ $json.radius }} km)",
    completionMessage="={{ 'Confirmed: ' + $json.groups.A + ', likely: ' + $json.groups.B + ', possible: ' + $json.groups.C + ', with a canteen: ' + $json.groups.D + '<br><br>' + $json.top.map((c, i) => (i + 1) + '. ' + c.company + ' (' + c.group + '): ' + c.score + ' points').join('<br>') }}<br><br>Facts kept: {{ $json.facts_kept }}. Facts rejected: {{ $json.facts_rejected }}.", options={}), webhookId="lead-engine-done")
link(form, start); link(sched, usual); link(usual, start); link(start, chain[0]); link(start, bad, 1)
for a, b in zip(chain, chain[1:]): link(a, b)
link(chain[-1], enough); link(enough, widen, 0); link(enough, save, 1); link(widen, chain[0]); link(save, full); link(full, ready, 0); link(ready, seen); link(seen, keep); link(keep, clear); link(clear, rows); link(rows, fill); link(fill, free); link(save, asked); link(asked, done, 0)
p = pathlib.Path(__file__).parent / "lead-engine.json"; old = json.loads(p.read_text())
p.write_text(json.dumps(old | dict(nodes=N, connections=C), ensure_ascii=False, indent=1)); print(len(N), "boxes")

# A second, small workflow: send a saved list to the sheet again, for example after corrections
sent = json.loads(json.dumps({n["name"]: n for n in N})); a, b, c, r1, k1, f1 = (sent[k] for k in ("Empty the Google Sheet", "Get the rows", "Fill the Google Sheet", "Read your answers", "Keep your answers", "Refresh finished"))
for n, x in ((r1, 440), (k1, 660), (a, 880), (b, 1100), (c, 1320), (f1, 1540)): n["position"] = [x, 300]; n.pop("onError", None)
b["parameters"]["jsonBody"] = "={{ JSON.stringify({run: $('Form: saved run').first().json['Saved run']}) }}"
f2 = dict(id="form-saved-run", name="Form: saved run", type="n8n-nodes-base.formTrigger", typeVersion=2.2, position=[0, 300], webhookId="update-sheet", parameters=dict(formTitle="Update the Google Sheet", formDescription="Replaces the rows in the sheet with a saved run. No searching, no cost.", path="update-sheet", responseMode="lastNode", formFields=dict(values=[dict(fieldLabel="Saved run", placeholder="20261229-103342-all", requiredField=True)]), options={}))
chk = json.loads(json.dumps(b)); chk.update(id="check-saved-run", name="Check the saved run", position=[220, 300], notes="Stops here if it doesn't exist, before anything is cleared")
end = dict(id="done-sheet", name="Done", type="n8n-nodes-base.form", typeVersion=1, position=[1760, 300], webhookId="update-sheet-done", parameters=dict(operation="completion", completionTitle="The sheet is updated", completionMessage="={{ $('Get the rows').all().length + ' companies written' }}", options={}))
seq = [f2, chk, r1, k1, a, b, c, f1, end]; a["executeOnce"] = True; b["executeOnce"] = True; end["executeOnce"] = True
C2 = {x["name"]: dict(main=[[dict(node=y["name"], type="main", index=0)]]) for x, y in zip(seq, seq[1:])}
(pathlib.Path(__file__).parent / "update-sheet.json").write_text(json.dumps(old | dict(id="leadEngineSheet1", name="Build 1: Update the Google Sheet", nodes=seq, connections=C2), ensure_ascii=False, indent=1)); print("update-sheet:", len(seq), "boxes")

# A third workflow: after a yes in the sheet, look closer at that company and write the answer next to it
G = dict(credentials=OFF["credentials"], retryOnFail=True, maxTries=3, waitBetweenTries=3000) if "credentials" in OFF else dict(disabled=True)
def plain(name, typ, ver, x, y, params, notes=None, **k): node(name, typ, ver, x, y, params, notes, **k); return N.pop()
g1 = plain("Every minute", "scheduleTrigger", 1.2, 0, 200, dict(rule=dict(interval=[dict(field="minutes", minutesInterval=1)])), "Looks for a new yes or no")
g2 = plain("Start by hand", "manualTrigger", 1, 0, 400, {})
g3 = plain("Read the go_ahead column", "googleSheets", 4.7, 240, 300, dict(operation="read", options=dict(dataLocationOnSheet=dict(values=dict(rangeDefinition="specifyRangeA1", range="A:L"))), **SHEET), "Only you fill it in: yes, no or yes anyway", executeOnce=True, alwaysOutputData=True, **G)
g4 = plain("Closer check", "httpRequest", 4.2, 480, 300, dict(method="POST", url="http://127.0.0.1:8765/go_ahead", sendBody=True, specifyBody="json", jsonBody=ALL % "Read the go_ahead column", options=dict(timeout=900000)), "Size, canteen, distance. Only new answers", executeOnce=True)
g5 = plain("Write the result", "googleSheets", 4.7, 720, 300, dict(operation="update", columns=dict(mappingMode="autoMapInputData", value={}, matchingColumns=["company"], schema=[]), options=dict(cellFormat="RAW"), **SHEET), "Next to the company. Passed ones go to the outreach", **G)
C3 = {a["name"]: dict(main=[[dict(node=b["name"], type="main", index=0)]]) for a, b in ((g1, g3), (g2, g3), (g3, g4), (g4, g5))}
(pathlib.Path(__file__).parent / "go-ahead.json").write_text(json.dumps(old | dict(id="leadEngineGoAhead1", name="Build 1: Check the companies you approve", nodes=[g1, g2, g3, g4, g5], connections=C3, settings=dict(executionOrder="v1", saveDataSuccessExecution="none", saveManualExecutions=True)), ensure_ascii=False, indent=1)); print("go-ahead: 5 boxes")
