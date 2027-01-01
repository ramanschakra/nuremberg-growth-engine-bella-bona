# Build 4: lunch-day planner

A public page where an office enters how many people are in on each weekday. It suggests the best lunch days, a range of meals and the company's cost. A visitor can then ask for the proposal or a test lunch. Each entry becomes one lead and one follow-up task in our Google Sheet.

## How it works

1. The page (`public/`) does the arithmetic in `plan.mjs`. Nothing is sent until the form is submitted.
2. `api/lead.mjs` is the only server function. It takes one entry and answers only yes or no. It has no way to read entries back.
3. `lib/check.mjs` rebuilds the entry field by field and recalculates the plan on the server.
4. `lib/sort.mjs` sets priority, due date and a suggested reply with plain rules, no AI.
5. `lib/save.mjs` writes the tabs `Inbound` and `Follow-ups`. An entry can only be corrected from the page that sent it. The same email from another page makes a new row, marked in `same_email_before`, so nobody can change someone else's entry or consent. `status` and `my_notes` belong to Raman (one exception: the status switches between "open" and "nothing to do" when the person adds or takes back the request).
6. The n8n workflow `plannerCalls1` hands entries to the Build 2 call page. Only test entries with an invented `.example` address that asked for a test lunch and ticked the AI call get through. Nobody is called or emailed automatically.

## Change things

Edit `settings.json`: city, roles, prices, limits, contact. `page` is public, `rules` stays on the server. Texts are in `public/texts.mjs`. `?city=erlangen` and `?lang=en` work in the address.

## Run

- `npm test`: tests against a stand-in for Google, no real sheet is touched
- `npm start`: the site at http://127.0.0.1:8790. It uses the stand-in unless `GOOGLE_SERVICE_ACCOUNT_JSON` is set.

On Vercel it needs `GOOGLE_SHEET_ID` and `GOOGLE_SERVICE_ACCOUNT_JSON`. The sheet must be shared with that service account.
