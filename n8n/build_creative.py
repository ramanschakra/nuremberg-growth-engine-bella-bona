"""Writes the Build 3 workflow: a form (one brief, or the whole batch) -> the creative service on this Mac -> the "Creatives" tab.
It touches no other tab and has no box that can publish an ad. python n8n/build_creative.py"""
import json, pathlib, sys
import yaml
HERE = pathlib.Path(__file__).parent; sys.path.insert(0, str(HERE.parent))
from creative import briefing, server  # noqa: E402  the form offers exactly what the engine can do
from creative.common import SETTINGS  # noqa: E402
ENV = dict(l.split("=", 1) for l in (HERE.parent / ".env").read_text().splitlines() if "=" in l and l.startswith("GOOGLE_"))
SHEET_ID, CRED = ENV.get("GOOGLE_SHEET_ID", "").strip(), ENV.get("GOOGLE_CREDENTIAL_ID", "").strip()
if not (SHEET_ID and CRED): raise SystemExit("GOOGLE_SHEET_ID or GOOGLE_CREDENTIAL_ID is missing in .env")
CREDS = dict(googleApi=dict(id=CRED, name="Google Service Account account")); RETRY = dict(retryOnFail=True, maxTries=3, waitBetweenTries=3000)
DOC = dict(documentId=dict(__rl=True, mode="id", value=SHEET_ID), authentication="serviceAccount"); TAB = dict(sheetName=dict(__rl=True, mode="name", value="Creatives"), **DOC)
URL = f"http://127.0.0.1:{server.PORT}"
HEAD = dict(sendHeaders=True, headerParameters=dict(parameters=[dict(name="X-Creative", value="n8n")]))


def node(name, typ, ver, x, params, notes=None, **k):
    return dict(id=name.lower().replace(" ", "-")[:40], name=name, type="n8n-nodes-base." + typ, typeVersion=ver, position=[x, 200], parameters=params) | (dict(notes=notes, notesInFlow=True) if notes else {}) | k


def choice(label, options, required=True): return dict(fieldLabel=label, fieldType="dropdown", fieldOptions=dict(values=[dict(option=o) for o in options]), requiredField=required)


people = list(dict.fromkeys(b["persona"] for b in briefing.read()["ideas"].values()))
form = node("New creative", "formTrigger", 2.2, 0, dict(path="creative-brief", formTitle="New Bella&Bona creative", formDescription="One brief, or all 30 briefs one after the other. Checks can stop an ad. Nothing is published. One brief takes about a minute, all 30 about ten.", responseMode="lastNode", formFields=dict(values=[
    choice("What to make", ["One brief", "All 30 briefs"]), dict(fieldLabel="Persona", placeholder="For example " + ", ".join(people) + ". Anyone else works too.", requiredField=False), dict(fieldLabel="Angle", fieldType="textarea", placeholder="What is the situation or the joke?", requiredField=False),
    dict(fieldLabel="Hook in German (optional)", requiredField=False), choice("Form and format", server.ready(), False), choice("City", list(SETTINGS["cities"]), False), choice("Colour", ["pink", "lime", "green", "red"], False), choice("Call to action", ["Test lunch", *SETTINGS["other_ctas"]], False)]), options={}), "Address: /form/creative-brief", webhookId="creative-brief")
body = """={{ JSON.stringify($json['What to make'] === 'All 30 briefs' ? {mode: 'batch'} : {mode: 'single', persona: $json['Persona'], angle: $json['Angle'], hook: $json['Hook in German (optional)'], layout: ($json['Form and format'] || '').split('/')[0], format: ($json['Form and format'] || '').split('/')[1], city: $json['City'], palette: $json['Colour'], cta: $json['Call to action'] === 'Test lunch' ? '' : $json['Call to action']}) }}"""
make = node("Make the ads", "httpRequest", 4.2, 240, dict(method="POST", url=URL + "/make", **HEAD, sendBody=True, specifyBody="json", jsonBody=body, options=dict(timeout=1800000)), "Checks can stop an ad", onError="continueErrorOutput")
tab = node("Make tab Creatives", "googleSheets", 4.7, 480, dict(operation="create", title="Creatives", options={}, **DOC), "Goes on if it exists", onError="continueRegularOutput", executeOnce=True, alwaysOutputData=True, credentials=CREDS)
read = node("Read Creatives", "googleSheets", 4.7, 720, dict(operation="read", options={}, **TAB), alwaysOutputData=True, executeOnce=True, credentials=CREDS, **RETRY)
decide = node("Decide Creatives", "httpRequest", 4.2, 960, dict(method="POST", url=URL + "/sheet", **HEAD, sendBody=True, specifyBody="json", jsonBody="={{ JSON.stringify({rows: $('Read Creatives').all().map(i => i.json)}) }}", options=dict(timeout=60000)), "Keeps decision and my_notes", executeOnce=True)
write = node("Write Creatives", "googleSheets", 4.7, 1200, dict(operation="appendOrUpdate", columns=dict(mappingMode="autoMapInputData", value={}, matchingColumns=["creative_id"], schema=[]), options=dict(cellFormat="RAW"), **TAB), "Only new or changed cells", credentials=CREDS, **RETRY)
RESULT = "$('Make the ads').first().json"
def names(k, title): return "{{ %s.%s.length ? '<br><br><b>%s</b><br>' + %s.%s.join('<br>') : '' }}" % (RESULT, k, title, RESULT, k)
done = dict(node("Show the result", "form", 1, 480, dict(operation="completion", completionTitle="={{ %s.made === 1 ? '1 ad' : %s.made + ' ads' }} finished" % (RESULT, RESULT), completionMessage="=<a href=\"{{ %s.gallery }}\" target=\"_blank\">Open the gallery</a> (on this Mac). The tab Creatives in the Google Sheet is up to date." % RESULT + names("a_person_must_decide", "A person must decide") + names("stopped", "Stopped by the checks or not made"), options={}), "After the tab is written", executeOnce=True, webhookId="creative-brief-done"), position=[480, 420])
failed = dict(node("That did not work", "form", 1, 480, dict(operation="completion", completionTitle="No ad was made", completionMessage="={{ String($json.error?.message || $json.error || 'The creative service on this Mac is not running.').replace(/^[^]*error[^:]*: *[^a-zA-Z]*(.*?)[^a-zA-Z.)]*$/, '$1') }}<br><br>Please go back and check the angle, the form and the city.", options={}), executeOnce=True, webhookId="creative-brief-error"), position=[480, 640])
start = dict(node("Only update the tab", "manualTrigger", 1, 240, {}), position=[240, 400])
nodes = [form, make, tab, read, decide, write, start, done, failed]          # boxes that hang on the same exit run from top to bottom, so the result page comes after the tab
links = {}
for a, b in [(form, make), (make, tab), (make, done), (start, tab), (tab, read), (read, decide), (decide, write)]: links.setdefault(a["name"], dict(main=[[]]))["main"][0].append(dict(node=b["name"], type="main", index=0))
links[make["name"]]["main"].append([dict(node=failed["name"], type="main", index=0)])
f = HERE / "creativeForm1.json"
f.write_text(json.dumps(dict(id="creativeForm1", name="Build 3: Make creatives", active=False, nodes=nodes, connections=links, settings=dict(executionOrder="v1")), ensure_ascii=False, indent=1))
print(f.name, len(nodes), "boxes")
