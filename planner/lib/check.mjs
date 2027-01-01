// What we accept from a stranger on the internet. Everything is rebuilt field by field; nothing unknown gets through.
import {DAYS, makePlan} from "../public/plan.mjs";

const clean = (v, max) => (typeof v === "string" ? v : "").normalize("NFC").replace(/[\p{Cc}\p{Cf}]+/gu, " ").replace(/\s+/g, " ").trim().slice(0, max);
// A cell that starts with = + - or @ could run as a formula if someone exports the sheet and opens it in Excel.
const text = (v, max) => clean(v, max).replace(/^[=+\-@＝＋－＠\s]+/, "");
const whole = (v, min, max) => typeof v === "number" && Number.isInteger(v) && v >= min && v <= max;
const step = (v, r) => typeof v === "number" && v >= (r.min ?? 0) && v <= r.max && Math.abs(v / r.step - Math.round(v / r.step)) < 1e-9;
const has = (o, k) => typeof k === "string" && Object.hasOwn(o, k);

export function check(raw, page) {
  const d = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {}, wrong = [];
  const out = {
    name: text(d.name, 80), company: text(d.company, 120), email: clean(d.email, 160).toLowerCase(),
    role: d.role, headcount: d.headcount, convince: d.convince, lunch_now: d.lunch_now,
    wants_test_lunch: d.wants_test_lunch === true, ai_call_ok: d.ai_call_ok === true,
    city: has(page.cities, d.city) ? d.city : page.city, lang: d.lang === "en" ? "en" : "de",
    ref: typeof d.ref === "string" && /^[\w-]{16,64}$/.test(d.ref) ? d.ref : "",
    source: text(d.source, 60), campaign: text(d.campaign, 80), ad: text(d.ad, 80),
  };
  if (out.name.length < 2) wrong.push("name");
  if (out.company.length < 2) wrong.push("company");
  if (!/^[a-z0-9][a-z0-9._%+-]*@([a-z0-9äöüß]([a-z0-9äöüß-]*[a-z0-9äöüß])?\.)+[a-zäöü]{2,}$/.test(out.email)) wrong.push("email");
  if (!has(page.roles, out.role)) wrong.push("role");
  if (!whole(out.headcount, 1, page.max_people)) wrong.push("headcount");
  if (!has(page.convince, out.convince)) wrong.push("convince");
  if (!has(page.lunch_now, out.lunch_now)) wrong.push("lunch_now");
  if (d.plan !== undefined && d.plan !== null) {
    const p = d.plan, people = Array.isArray(p.people) ? p.people : [], days = Array.isArray(p.days) ? p.days : [];
    const ok = people.length === 5 && people.every(n => whole(n, 0, page.max_people)) && days.length > 0 && days.length <= 5
      && days.every((n, i) => whole(n, 0, 4) && people[n] > 0 && (i === 0 || n > days[i - 1])) && step(p.share, page.share) && step(p.subsidy, page.subsidy);
    if (ok) { const inputs = {people: [...people], days: [...days], share: p.share, subsidy: p.subsidy}; out.plan = {...inputs, ...makePlan(inputs, page)}; }
    else wrong.push("plan");
  }
  return {ok: !wrong.length, wrong, lead: out};
}
export {DAYS};
