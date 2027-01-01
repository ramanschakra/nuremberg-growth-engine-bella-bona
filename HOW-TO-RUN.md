# How to run the builds

Everything except the lunch planner runs on one computer (built on macOS). You need your own keys: none are included.

## What is in here

- Tests are in `tests/` and `planner/test/`.
- `n8n/`: seven workflow exports, plus one untested (below)
  - `lead-engine.json`: a city goes in, a ranked list comes out. For Nuremberg it can also read facts recorded by hand in `review/hand_checks.csv`, which is empty here. It also has a schedule for Mondays at 7:00, which is switched off.
  - `update-sheet.json`: writes the list to the Google Sheet
  - `go-ahead.json`: checks each company again after a person says yes
  - `outreachTabs1.json`, `outreachSync1.json`: create and update the outreach, CRM and call tabs
  - `creativeForm1.json`: an ad brief goes in, a finished ad comes out
  - `plannerCalls1.json`: passes test entries that allowed an AI call to the call page

The code also has a newer draft writer (`outreach/writer.py`, rules in `outreach/rules.yaml`). In trials with five companies, 18 of 24 messages passed its checks the first time, 4 after a retry, and 2 stayed flagged. Its n8n form, `n8n/outreachDrafts1.json`, has never been tested in n8n.

The workflows call small local Python services, so importing the JSON alone shows the steps but won't run them.

## Set up

1. In this folder, run `python3 -m venv .venv` and `.venv/bin/pip install -r requirements.txt`.
2. Run `.venv/bin/playwright install chromium`.
3. Copy `.env.example` to `.env` and add your own keys. The ad voices need the Piper voice file named in `creative/assets/LICENCES.md`.
4. Install n8n in the folder `.n8n-app`, import the seven workflows, and choose your own Google account and sheet in them.

## Start

- Lead engine and n8n: `./start.sh`, then open http://localhost:5678/form/lead-engine
- Call page: `.venv/bin/python -m outreach.server`, then open http://127.0.0.1:8770
- Ad engine: `.venv/bin/python -m creative.server`, then open http://localhost:5678/form/creative-brief
- Lunch planner: see `planner/README.md`

## Change something without touching code

- **City:** type it in the lead engine form
- **Buyer, angle or format of an ad:** type it in the ad form
- **Scoring, radius, industries:** `config.yaml`
- **Call rules:** `outreach/settings.yaml`
- **Planner prices, roles and city:** `planner/settings.json`
