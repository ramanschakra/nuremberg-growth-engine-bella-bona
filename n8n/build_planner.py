"""Writes the Build 4 workflow: test entries from the live planner that agreed to an AI call appear on the call page. It calls nobody.
python n8n/build_planner.py"""
import json
from build_outreach import GOOGLE, HERE, node, tab, workflow

read = node("Read Inbound", "googleSheets", 4.7, 240, 200, dict(operation="read", options={}, **tab("Inbound")), alwaysOutputData=True, executeOnce=True, **GOOGLE)
give = node("Give to the call page", "httpRequest", 4.2, 480, 200, dict(method="POST", url="http://127.0.0.1:8770/sheet/inbound", sendBody=True, specifyBody="json", jsonBody="={{ JSON.stringify({rows: $('Read Inbound').all().map(i => i.json).filter(r => r.ai_call_ok === 'yes' && r.wants_test_lunch === 'yes' && r.test_entry === 'yes').map(({name, company, email, city, ai_call_ok, wants_test_lunch, test_entry, lunch_today, lunch_days}) => ({name, company, email, city, ai_call_ok, wants_test_lunch, test_entry, lunch_today, lunch_days}))}) }}", options=dict(timeout=20000)), "Only invented companies that ticked the AI call", executeOnce=True)
nodes = [node("Every minute", "scheduleTrigger", 1.2, 0, 100, dict(rule=dict(interval=[dict(field="minutes", minutesInterval=1)]))), node("Start by hand", "manualTrigger", 1, 0, 300, {}), read, give]
workflow("plannerCalls1", "Build 4: Hand call requests to the call page", nodes, [("Every minute", read["name"]), ("Start by hand", read["name"]), (read["name"], give["name"])])

# It runs every minute, so n8n must not keep a copy of the visitors' details from each run.
f = HERE / "plannerCalls1.json"; w = json.loads(f.read_text()); w["settings"] |= dict(saveDataSuccessExecution="none", saveDataErrorExecution="none", saveManualExecutions=False)
f.write_text(json.dumps(w, ensure_ascii=False, indent=1))
