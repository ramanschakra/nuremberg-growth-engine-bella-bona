// Decides what a new entry is worth and what should happen next. Plain rules, no AI.
import {DAYS} from "../public/plan.mjs";
const DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"], EN = ["Mon", "Tue", "Wed", "Thu", "Fri"];

const iso = d => d.toISOString().slice(0, 10);
const utc = s => new Date(s + "T12:00:00Z");
const plus = (s, n) => { const d = utc(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
export const berlin = (now = new Date()) => new Intl.DateTimeFormat("sv-SE", {timeZone: "Europe/Berlin", dateStyle: "short", timeStyle: "medium"}).format(now);

function easter(y) {
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
  const k = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - c % 4) % 7, m = Math.floor((a + 11 * h + 22 * k) / 451), n = h + k - 7 * m + 114;
  return `${y}-${String(Math.floor(n / 31)).padStart(2, "0")}-${String(n % 31 + 1).padStart(2, "0")}`;
}
export function dayOff(s) {  // weekends, public holidays in Nuremberg (15 August is a normal workday there), and the days between Christmas and New Year, as in Build 2
  const e = easter(+s.slice(0, 4)), md = s.slice(5), wd = utc(s).getUTCDay();
  return wd === 0 || wd === 6 || ["01-01", "01-06", "05-01", "10-03", "11-01"].includes(md) || md >= "12-24" || [-2, 1, 39, 50, 60].some(n => plus(e, n) === s);
}
export function nextWorkday(s) { do s = plus(s, 1); while (dayOff(s)); return s; }

const name = s => s.toLowerCase().replace(/&\s*co\b\.?/g, " ").replace(/&/g, " und ").replace(/\b(gmbh|ag|se|kg|ohg|ug|kgaa|mbh|co|e\.? ?v|gruppe|group|holding|deutschland|germany)\b\.?/g, " ").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const host = s => String(s || "").trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split(/[/?#:]/)[0];
export function onList(lead, companies) {  // the same web address, the same full name, or the only one with that name once GmbH, AG and so on are removed
  const at = lead.email.split("@")[1], n = name(lead.company);
  const same = companies.filter(c => n && name(String(c.company || "")) === n), full = s => String(s || "").trim().toLowerCase();
  return companies.find(c => { const h = host(c.website); return h && (at === h || at.endsWith("." + h)); }) || same.find(c => full(c.company) === full(lead.company)) || (same.length === 1 ? same[0] : null);
}
export const isTest = (lead, rules) => { const at = lead.email.split("@")[1]; return rules.test_email_domains.some(t => at === t || at.endsWith("." + t)); };

const DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const list = (a, or) => a.slice(0, -1).join(", ") + ` ${or} ` + a.at(-1);

export function judge(lead, match, {page, rules}, today) {
  const p = lead.plan, peak = p ? Math.max(...p.people) : lead.headcount;  // without a plan we only know the headcount
  const big = Math.min(lead.headcount, peak) >= rules.min_on_site, decides = rules.deciding_roles.includes(lead.role);
  const says = lead.lunch_now === "canteen", canteen = says || /^(yes|ja|likely)/i.test(String(match?.canteen || ""));
  const priority = !lead.wants_test_lunch ? "none" : !big ? "low" : canteen || !decides ? "medium" : "high";
  const notes = [];
  if (canteen && !says) notes.push(`our lead list says canteen "${match.canteen}", the visitor did not: ask if there is one`);
  if (says) notes.push("ask how happy people are with the canteen and which days or groups it does not suit");
  if (!decides) notes.push("ask who decides about lunch");
  if (lead.lunch_now === "delivery" || lead.lunch_now === "allowance") notes.push("ask what they would change about today's solution");
  if (lead.lunch_now === "unknown") notes.push("ask how lunch works today");
  if (p && peak > lead.headcount) notes.push("more people per day than headcount: check the numbers");
  if (!p && big) notes.push("ask how many people are in on each day");
  if (!big) notes.push(p && lead.headcount >= rules.min_on_site ? `at most ${peak} people are in on one day, fewer than ${rules.min_on_site}: only if there is room` : `fewer than ${rules.min_on_site} people on site: only if there is room`);
  if (match) notes.push(`on our lead list, rank ${match.rank || "unknown"}`);
  const task = !lead.wants_test_lunch ? "Do not contact. They only wanted the proposal."
    : `Answer the test lunch request by email.${notes.length ? " " + notes.map(n => n[0].toUpperCase() + n.slice(1)).join(". ") + "." : ""}`;
  // Short and human. The visitor's own numbers stand beside it in the sheet, they are not recited back.
  const en = lead.lang === "en", D = en ? DAYS_EN : DE, days = p ? p.days.map(d => D[d]) : [];
  const first = en ? `Hello ${lead.name}, thank you for asking about a test lunch in ${page.cities[lead.city].en}.` : `Hallo ${lead.name}, danke für eure Anfrage zum Test-Lunch in ${page.cities[lead.city].de}.`;
  const ask = says ? en ? " You already have a canteen. Who does it not suit so well, or on which days?" : " Ihr habt ja schon eine Kantine. Für wen oder an welchen Tagen passt sie nicht so gut?"
    : !decides ? en ? " Who decides about lunch at your company?" : " Wer entscheidet bei euch über das Mittagessen?"
    : !p ? en ? " On which days are most people in the office?" : " An welchen Tagen sind bei euch die meisten im Büro?"
    : days.length === 1 ? en ? ` Would a ${days[0]} suit you for a first try?` : ` Passt euch ein ${days[0]} zum Probieren?`
    : en ? ` Which day would suit you better for a first try: ${list(days, "or")}?` : ` Welcher Tag passt euch zum Probieren besser: ${list(days, "oder")}?`;
  return {
    priority, qualified: lead.wants_test_lunch && big && decides ? "yes" : "no",
    due: lead.wants_test_lunch ? nextWorkday(today) : "", task, say: lead.wants_test_lunch ? first + ask : "",
    channel: !lead.wants_test_lunch ? "none" : lead.ai_call_ok ? "email, or a call from the AI assistant" : "email only",
  };
}
export const people = p => p ? p.people.map((n, i) => `${EN[i]} ${n}`).join(", ") : "not filled in";
export const meals = p => p ? p.perDay.map(d => `${EN[d.day]} ${d.meals[0]}-${d.meals[1]}`).join(", ") : "";
export const lunchDays = p => p ? p.perDay.map(d => EN[d.day]).join(", ") : "";
