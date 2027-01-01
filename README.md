# Nuremberg growth engine

Case study for Bella&Bona by Raman Chakraborty: from finding companies in the Nuremberg area to booking a test lunch. Built with AI coding tools (Claude and Codex).

| Folder | What it does |
|---|---|
| `engine/` | Lead engine: a city goes in, a ranked list of companies with sources comes out |
| `outreach/` | Outreach drafts and a simulated AI phone call in German. It can't send or dial. |
| `creative/` | Ad engine: a brief goes in, a finished German ad comes out |
| `planner/` | Lunch planner, live at https://lunch-planer-nuernberg.vercel.app/?lang=en |
| `n8n/` | The automations as n8n workflow exports (JSON), and the scripts that build them |
| `tests/`, `planner/test/` | Tests |

[HOW-TO-RUN.md](HOW-TO-RUN.md) explains the setup, each workflow and what can be changed without touching code.

## Good to know

- The lead, call and ad engines run on one computer. Only the planner is online.
- The workflows call small local Python services. Importing the JSON alone shows the steps but doesn't run them.
- The form for the newer draft writer, `n8n/outreachDrafts1.json`, has never been tested in n8n.
- `creative/results_SIMULATED.csv` holds invented ad results, used to show the learning step.
- In a fresh copy without keys on Linux, 521 of 531 Python tests and all 21 planner tests pass. The other 10 need an API key, the voice file, macOS, or data that is left out below.
- No company was contacted.

## Left out of this repository

- API keys, and the real Google Sheet and credential IDs. The exports have placeholders instead.
- Everything with real people's names or contact details: the company list, outreach drafts and call recording.
- The rows of the three files in `review/`. They hold facts and corrections checked outside the normal run, and some name real people. Only the headers are here, so a new Nuremberg run gives a different list from the submitted one.
- The earlier Git history and internal working notes.

The Bella&Bona logo in `creative/assets/` belongs to Bella&Bona and isn't shown in the ads. Other licences: `creative/assets/LICENCES.md`.
