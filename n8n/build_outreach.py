"""Writes the two Build 2 workflows. They only read and write three tabs of Raman's own sheet; there is no box that can send anything.
python n8n/build_outreach.py"""
import json, pathlib
HERE = pathlib.Path(__file__).parent
ENV = dict(l.split("=", 1) for l in (HERE.parent / ".env").read_text().splitlines() if "=" in l and l.startswith("GOOGLE_"))
SHEET_ID, CRED = ENV.get("GOOGLE_SHEET_ID", "").strip(), ENV.get("GOOGLE_CREDENTIAL_ID", "").strip()
if not (SHEET_ID and CRED): raise SystemExit("GOOGLE_SHEET_ID or GOOGLE_CREDENTIAL_ID is missing in .env")
GOOGLE = dict(credentials=dict(googleApi=dict(id=CRED, name="Google Service Account account")), retryOnFail=True, maxTries=3, waitBetweenTries=3000)
DOC = dict(documentId=dict(__rl=True, mode="id", value=SHEET_ID), authentication="serviceAccount")


def node(name, typ, ver, x, y, params, notes=None, **k):
    return dict(id=name.lower().replace(" ", "-")[:40], name=name, type="n8n-nodes-base." + typ, typeVersion=ver, position=[x, y], parameters=params) | (dict(notes=notes, notesInFlow=True) if notes else {}) | k


def tab(t): return dict(sheetName=dict(__rl=True, mode="name", value=t), **DOC)


def workflow(id_, name, nodes, links):
    c = {}
    for a, b in links: c.setdefault(a, dict(main=[[]]))["main"][0].append(dict(node=b, type="main", index=0))
    f = HERE / (id_ + ".json")
    f.write_text(json.dumps(dict(id=id_, name=name, active=False, nodes=nodes, connections=c, settings=dict(executionOrder="v1")), ensure_ascii=False, indent=1))
    print(f.name, len(nodes), "boxes")


# 1. Once: make the tabs
start = node("Start", "manualTrigger", 1, 0, 200, {})
tabs = [node(f"Make tab {t}", "googleSheets", 4.7, 220 + 220 * i, 200, dict(operation="create", title=t, options={}, **DOC), "Goes on if it exists", onError="continueRegularOutput", executeOnce=True, alwaysOutputData=True, **{k: v for k, v in GOOGLE.items() if k == "credentials"}) for i, t in enumerate(["Outreach", "CRM", "Calls"])]
workflow("outreachTabs1", "Build 2: Make the tabs (once)", [start, *tabs], [(a["name"], b["name"]) for a, b in zip([start, *tabs], tabs)])

# 2. Every time: read a tab, let the outreach service decide, write only the changes
nodes = [node("Start by hand", "manualTrigger", 1, 0, 200, {}), node("After a call", "webhook", 2, 0, 400, dict(httpMethod="POST", path="outreach-sync", responseMode="lastNode", responseData="noData", options=dict(allowedOrigins="http://127.0.0.1:8770")), "Called by the call page on this Mac", webhookId="outreach-sync")]
nodes.append(node("From the call page?", "if", 2.2, 150, 400, dict(conditions=dict(options=dict(caseSensitive=True, leftValue="", typeValidation="loose", version=2), combinator="and", conditions=[
    dict(id="h", leftValue="={{ $json.headers['x-outreach'] || '' }}", rightValue="call-page", operator=dict(type="string", operation="equals")),
    dict(id="o", leftValue="={{ $json.headers['origin'] || '' }}", rightValue="", operator=dict(type="string", operation="empty", singleValue=True))]), options={}), "Other websites can't start this"))
links = [("After a call", "From the call page?")]
for i, (t, key, path, why) in enumerate([("Outreach", "draft_id", "outreach", "Keeps approvals and edits"), ("CRM", "domain", "crm", "Status, next step, due date"), ("Calls", "call_id", "calls", "One row per call, never twice")]):
    y = 100 + 200 * i
    read = node(f"Read {t}", "googleSheets", 4.7, 300, y, dict(operation="read", options={}, **tab(t)), alwaysOutputData=True, executeOnce=True, **GOOGLE)
    merge = node(f"Decide {t}", "httpRequest", 4.2, 540, y, dict(method="POST", url=f"http://127.0.0.1:8770/sheet/{path}", sendBody=True, specifyBody="json", jsonBody=f"={{{{ JSON.stringify({{tab: '{t}', rows: $('Read {t}').all().map(i => i.json)}}) }}}}", options=dict(timeout=60000)), why, executeOnce=True)
    write = node(f"Write {t}", "googleSheets", 4.7, 780, y, dict(operation="appendOrUpdate", columns=dict(mappingMode="autoMapInputData", value={}, matchingColumns=[key], schema=[]), options=dict(cellFormat="RAW"), **tab(t)), "Only new or changed cells", **GOOGLE)
    nodes += [read, merge, write]
    links += [("Start by hand", read["name"]), ("From the call page?", read["name"]), (read["name"], merge["name"]), (merge["name"], write["name"])]
workflow("outreachSync1", "Build 2: Update outreach, CRM and calls", nodes, links)

# 3. The form: companies in, checked drafts in the tab. It ends at "to review"; nothing here can send
field = lambda label, **k: dict(fieldLabel=label, requiredField=False) | k
menu = lambda *o: dict(fieldType="dropdown", fieldOptions=dict(values=[dict(option=x) for x in o]))
form = node("Which companies", "formTrigger", 2.2, 0, 200, dict(path="write-drafts", formTitle="Write the outreach drafts", formDescription="Writes and checks four messages per company. Nothing is sent. Allow about two minutes per company and keep the Mac awake.", responseMode="lastNode", formFields=dict(values=[
    field("Companies", fieldType="textarea", placeholder="Names from the lead list, separated by commas. Or: top10. Or: approved (every company with ready_for_outreach = yes that has no drafts yet)", requiredField=True),
    field("Write for another persona", **menu("As in the lead list", "Office manager", "HR lead", "Finance", "Managing director", "Recruiting", "Management assistant", "Workplace or facility")),
    field("Put the drafts in the sheet", **menu("Yes, as to review", "No, only write and check them"), requiredField=True)]), options={}), "Address: /form/write-drafts", webhookId="write-drafts")
engine = node("Write and check the drafts", "httpRequest", 4.2, 260, 200, dict(method="POST", url="http://127.0.0.1:8770/drafts/write", sendBody=True, specifyBody="json", jsonBody="={{ JSON.stringify({companies: $json['Companies'], persona: ($json['Write for another persona'] || '').startsWith('As in') ? '' : ($json['Write for another persona'] || ''), fill_sheet: ($json['Put the drafts in the sheet'] || '').startsWith('Yes')}) }}", options=dict(timeout=7200000)), "Facts, three versions, checks, marks, retries")
asked = node("For the sheet?", "if", 2.2, 520, 200, dict(conditions=dict(options=dict(caseSensitive=True, leftValue="", typeValidation="loose", version=2), combinator="and", conditions=[dict(id="s", leftValue="={{ $json.in_sheet }}", rightValue="", operator=dict(type="boolean", operation="true", singleValue=True))]), options={}))
read, merge, write = [json.loads(json.dumps(next(n for n in nodes if n["name"] == x))) for x in ("Read Outreach", "Decide Outreach", "Write Outreach")]
for n, x in ((read, 780), (merge, 1020), (write, 1260)): n["position"] = [x, 100]
write["alwaysOutputData"] = True
done = node("Result", "set", 3.4, 1520, 200, dict(mode="raw", jsonOutput="={{ JSON.stringify($('Write and check the drafts').first().json) }}", options={}), "How many passed, how many are flagged", executeOnce=True)
f = HERE / "outreachDrafts1.json"
one = lambda a, *b: {a: dict(main=[[dict(node=x, type="main", index=0)] for x in b])}
f.write_text(json.dumps(dict(id="outreachDrafts1", name="Build 2: Write the drafts", active=False, nodes=[form, engine, asked, read, merge, write, done], connections=one(form["name"], engine["name"]) | one(engine["name"], asked["name"]) | one(asked["name"], read["name"], done["name"]) | one(read["name"], merge["name"]) | one(merge["name"], write["name"]) | one(write["name"], done["name"]), settings=dict(executionOrder="v1")), ensure_ascii=False, indent=1))
print(f.name, 7, "boxes")
