import test, {before, after} from "node:test"; import assert from "node:assert/strict"; import {readFileSync} from "node:fs";
import {COMPANIES, fake, start} from "./fake-google.mjs"; import {bestDays, makePlan} from "../public/plan.mjs"; import {check} from "../lib/check.mjs"; import {judge, nextWorkday, onList} from "../lib/sort.mjs"; import {texts} from "../public/texts.mjs";
const settings = JSON.parse(readFileSync(new URL("../settings.json", import.meta.url), "utf8")), {page} = settings, sheet = fake({Companies: structuredClone(COMPANIES)});
let POST; before(async () => { await start(sheet); ({POST} = await import("../api/lead.mjs")); }); after(() => sheet.server.close());
const PLAN = {people: [35, 60, 55, 60, 15], days: [1, 3], share: 40, subsidy: 3};
const LEAD = {name: "Kim Beispiel", company: "Beispiel Nordlicht GmbH", email: "kim@nordlicht.example", role: "office", headcount: 80, convince: "management", lunch_now: "none", wants_test_lunch: true, ai_call_ok: true, city: "nuernberg", lang: "de", ref: "page-1-aaaaaaaaaaaa", source: "linkedin", campaign: "nuernberg-30", ad: "nuernberg-mikrowelle-notice", plan: PLAN};
const send = (d, h = {}) => POST(new Request("http://site.test/api/lead", {method: "POST", headers: {"content-type": "application/json", origin: "http://site.test", host: "site.test", ...h}, body: typeof d === "string" ? d : JSON.stringify(d)}));
const last = tab => sheet.rows(tab).at(-1);

test("the sample office gives the numbers in the plan document", () => {
  assert.deepEqual(bestDays(PLAN.people), [1, 3]); const p = makePlan(PLAN, page);
  assert.deepEqual([p.perDay.map(d => d.meals), p.total, p.cost, p.quiet], [[[18, 30], [18, 30]], [72, 120], [216, 360], {day: 4, meals: [5, 8]}]);
  assert.deepEqual(makePlan({...PLAN, days: [1, 4]}, page).total, [46, 76]);
});
test("best days: spread out when equal, never an empty day", () => { assert.deepEqual(bestDays([50, 50, 50, 50, 50]), [1, 3]); assert.deepEqual(bestDays([0, 20, 0, 0, 0]), [1]); assert.deepEqual(bestDays([0, 0, 0, 0, 0]), []); });
test("a good entry becomes one lead and one task", async () => {
  const r = await send(LEAD), body = await r.json(); assert.equal(r.status, 200); assert.deepEqual(body, {ok: true});
  const a = last("Inbound"), t = last("Follow-ups");
  assert.equal(a.meals_in_two_weeks, "72 to 120"); assert.equal(a.ad_id, "nuernberg-mikrowelle-notice"); assert.equal(a.priority, "high"); assert.equal(a.qualified, "yes"); assert.equal(a.test_entry, "yes"); assert.equal(a.on_lead_list, "no");
  assert.match(a.permission_text, /KI-Assistentin/); assert.equal(t.lead_id, a.lead_id); assert.equal(t.status, "open"); assert.match(t.what_to_say, /Dienstag oder Donnerstag\?/);
});
test("sending again changes the entry, keeps one row and Raman's notes", async () => {
  const t = sheet.tabs["Follow-ups"], h = t[0]; t[1][h.indexOf("status")] = "answered"; t[1][h.indexOf("my_notes")] = "nice"; const n = sheet.rows("Inbound").length;
  await send({...LEAD, headcount: 90, email: "KIM@nordlicht.example"}); assert.equal(sheet.rows("Inbound").length, n); assert.equal(sheet.rows("Follow-ups").length, n);
  assert.equal(last("Inbound").headcount, 90); assert.equal(last("Inbound").times_sent, 2); assert.equal(last("Follow-ups").status, "answered"); assert.equal(last("Follow-ups").my_notes, "nice");
});
test("knowing an email address is not enough to change someone's entry or consent", async () => {
  const victim = sheet.rows("Inbound").find(r => r.email === LEAD.email), n = sheet.rows("Inbound").length;
  for (const ref of ["page-2-bbbbbbbbbbbb", undefined, {toString: null}]) assert.equal((await send({...LEAD, ref, name: "Alex Fremd", ai_call_ok: false, wants_test_lunch: false})).status, 200);
  assert.deepEqual(sheet.rows("Inbound").find(r => r.lead_id === victim.lead_id), victim); assert.equal(sheet.rows("Inbound").length, n + 3); assert.equal(last("Inbound").same_email_before, 3); assert.match(last("Follow-ups").task, /check which one/);
});
test("taking the request back closes the task", async () => {
  const d = {...LEAD, email: "a@zurueck.example"}; await send(d); assert.equal(last("Follow-ups").status, "open"); await send({...d, wants_test_lunch: false, ai_call_ok: false}); assert.deepEqual([last("Follow-ups").status, last("Follow-ups").allowed_contact], ["nothing to do", "none"]);
});
test("one sender is slowed down before the sheet is touched, new or known address alike", async () => {
  const from = {"x-real-ip": "203.0.113.9"}, d = {...LEAD, email: "a@schnell.example"}; for (let i = 0; i < settings.rules.max_per_visitor_in_10_minutes; i++) assert.equal((await send(d, from)).status, 200);
  const calls = sheet.calls; assert.equal((await send(d, from)).status, 429); assert.equal((await send({...d, email: "neu@schnell.example"}, from)).status, 429); assert.equal(sheet.calls, calls); assert.equal((await send(d)).status, 200);
});
test("few people in on every day is not a qualified lead, whatever the headcount", async () => {
  await send({...LEAD, email: "a@leer.example", plan: {...PLAN, people: [20, 20, 20, 20, 20]}}); assert.deepEqual([last("Inbound").priority, last("Inbound").qualified], ["low", "no"]); assert.match(last("Follow-ups").task, /at most 20 people/i);
});
test("the lead list never puts words in the visitor's mouth, and two similar names match nobody", () => {
  const say = (o, list) => judge(check({...LEAD, ...o}, page).lead, onList(check({...LEAD, ...o}, page).lead, list), settings, "2027-01-04").say;
  assert.doesNotMatch(say({company: "Haus Muster"}, [{company: "Haus Muster GmbH", canteen: "likely"}]), /Kantine/); assert.match(say({lang: "en"}, []), /Tuesday or Thursday\?/);
  const two = [{company: "Muster Nord GmbH"}, {company: "Muster Nord AG"}], lead = c => ({company: c, email: "a@x.example"}); assert.equal(onList(lead("Muster Nord AG"), two), two[1]); assert.equal(onList(lead("Muster Nord"), two), null);
  assert.ok(onList({company: "Y", email: "a@firma.test"}, [{company: "Z", website: "https://www.firma.test:443?x=1"}]));
});
test("two clicks at the same moment give one entry", async () => { const n = sheet.rows("Inbound").length; await Promise.all([1, 2, 3].map(() => send({...LEAD, email: "doppel@klick.example"}))); assert.equal(sheet.rows("Inbound").length, n + 1); });
test("sorting: small, canteen, no permission, unclear role", async () => {
  await send({...LEAD, email: "a@klein.example", headcount: 30}); assert.equal(last("Inbound").priority, "low"); assert.equal(last("Inbound").qualified, "no");
  await send({...LEAD, email: "a@kantine.example", lunch_now: "canteen"}); assert.equal(last("Inbound").priority, "medium"); assert.match(last("Follow-ups").task, /canteen/); assert.match(last("Follow-ups").what_to_say, /Kantine/);
  await send({...LEAD, email: "a@nurvorschlag.example", wants_test_lunch: false, ai_call_ok: true}); const t = last("Follow-ups"); assert.deepEqual([t.priority, t.status, t.allowed_contact, t.what_to_say], ["none", "nothing to do", "none", ""]); assert.match(t.task, /Do not contact/);
  await send({...LEAD, email: "a@nurvorschlag.example"}); assert.equal(last("Follow-ups").status, "open");
  await send({...LEAD, email: "a@rolle.example", role: "other"}); assert.equal(last("Inbound").qualified, "no"); assert.match(last("Follow-ups").what_to_say, /Wer entscheidet/);
});
test("known companies are recognised by address or name, and the visitor is not told", async () => {
  const r = await send({...LEAD, email: "x@nuernberg.bechtle.com", company: "Irgendwas"}); assert.equal(last("Inbound").lead_rank, "1"); assert.equal(last("Inbound").test_entry, "no"); assert.deepEqual(await r.json(), {ok: true});
  await send({...LEAD, email: "x@andere.example", company: "Kantinen Muster"}); assert.equal(last("Inbound").lead_rank, "7"); assert.equal(last("Inbound").priority, "medium");
  await send({...LEAD, email: "x@notbechtle.com", company: "Falsch"}); assert.equal(last("Inbound").on_lead_list, "no");
});
test("without a plan the example numbers are not saved as real", async () => { await send({...LEAD, email: "a@ohneplan.example", plan: undefined}); assert.equal(last("Inbound").people_per_day, "not filled in"); assert.match(last("Follow-ups").what_to_say, /An welchen Tagen/); });
test("bad entries are refused and nothing is saved", async () => {
  const n = sheet.rows("Inbound").length, bad = {name: " ", company: "", email: "kim@", role: "boss", headcount: 0, convince: "toString", lunch_now: "__proto__"}; bad.name = {toString: null}; assert.equal((await send({...LEAD, name: ["Kim", "B"]})).status, 422); assert.equal((await send({...LEAD, plan: 0})).status, 422);
  for (const [k, v] of Object.entries(bad)) { const r = await send({...LEAD, [k]: v}); assert.equal(r.status, 422, k); assert.deepEqual((await r.json()).fields, [k]); }
  for (const p of [{...PLAN, days: []}, {...PLAN, days: [1, 1]}, {...PLAN, days: [7]}, {...PLAN, people: [1, 2]}, {...PLAN, people: [1.5, 60, 1, 60, 1]}, {...PLAN, share: 41}, {...PLAN, subsidy: 99}, "x"]) assert.equal((await send({...LEAD, plan: p})).status, 422, JSON.stringify(p));
  for (const v of [80.5, "80", -1, 1e9, null]) assert.equal((await send({...LEAD, headcount: v})).status, 422);
  assert.equal((await send("{")).status, 400); assert.equal((await send("[]")).status, 422); assert.equal((await send("null")).status, 422); assert.equal((await send({...LEAD, name: "x".repeat(9000)})).status, 413);
  assert.equal((await send(LEAD, {origin: "http://evil.test"})).status, 403); assert.equal((await send(LEAD, {origin: ""})).status, 403); assert.equal((await send(LEAD, {"content-type": "text/plain"})).status, 415);
  assert.equal((await send({...LEAD, email: "bot@spam.example", homepage: "x"})).status, 200); assert.equal(sheet.rows("Inbound").length, n);
});
test("formulas and markup stay harmless text; saved totals are recalculated", async () => {
  await send({...LEAD, email: "a@formel.example", name: "=HYPERLINK(\"x\")", company: "@SUM(1)<b>", plan: {...PLAN, total: [9, 9], cost: [0, 0]}}); assert.equal(last("Inbound").name, "HYPERLINK(\"x\")"); assert.equal(last("Inbound").company, "SUM(1)<b>"); assert.equal(last("Inbound").meals_in_two_weeks, "72 to 120");
});
test("when the sheet is down the visitor is told", async () => { sheet.down = true; const r = await send({...LEAD, email: "a@aus.example"}); sheet.down = false; assert.equal(r.status, 502); assert.deepEqual(await r.json(), {ok: false, error: "saving"}); });
test("a missing lead list does not stop an entry", async () => { const c = sheet.tabs.Companies; delete sheet.tabs.Companies; assert.equal((await send({...LEAD, email: "a@ohneliste.example"})).status, 200); assert.equal(last("Inbound").on_lead_list, "not checked"); sheet.tabs.Companies = c; });
test("too many new entries in an hour are stopped", async () => { let r, i = 0; do r = await send({...LEAD, email: `n${i}@viele.example`}); while (r.status === 200 && ++i < 60); assert.equal(r.status, 429); assert.equal(sheet.rows("Inbound").length, settings.rules.max_new_per_hour); assert.equal((await send(LEAD)).status, 200); });
test("due dates skip weekends and holidays", () => assert.deepEqual(["2028-08-14", "2026-12-31", "2027-01-05", "2027-01-08", "2027-03-25", "2027-05-05", "2027-12-23"].map(nextWorkday), ["2028-08-15", "2027-01-04", "2027-01-07", "2027-01-11", "2027-03-30", "2027-05-07", "2028-01-03"]));
test("another city needs only the settings", () => { const l = check({...LEAD, city: "erlangen"}, page).lead; assert.match(judge(l, null, settings, "2027-01-04").say, /in Erlangen/); });
test("both languages have the same texts, and no dashes as punctuation", () => {
  const keys = o => Object.entries(o).flatMap(([k, v]) => v && typeof v === "object" && !Array.isArray(v) ? keys(v).map(x => k + "." + x) : [k]).sort(); assert.deepEqual(keys(texts.de), keys(texts.en)); assert.doesNotMatch(readFileSync(new URL("../public/texts.mjs", import.meta.url), "utf8"), /[\u2013\u2014]/);
  for (const T of [texts.de, texts.en]) for (const who of Object.keys(page.convince)) for (const x of [PLAN, {...PLAN, days: [1]}, {...PLAN, days: [0, 1, 2]}, {...PLAN, subsidy: 0}]) { const s = JSON.stringify(T.proposal({...x, ...makePlan(x, page)}, who)); assert.doesNotMatch(s, /undefined|NaN/); }
});
