// One entry in, two rows out: the lead and its follow-up task.
import {createHash, randomUUID} from "node:crypto";
import * as google from "./google.mjs";
import {berlin, isTest, judge, lunchDays, meals, onList, people} from "./sort.mjs";
import {texts} from "../public/texts.mjs";

export const INBOUND = ["lead_id", "received", "name", "company", "email", "role", "headcount", "wants_test_lunch", "priority", "qualified", "lunch_today", "people_per_day", "lunch_days", "meals_per_day", "meals_in_two_weeks", "company_share_eur", "has_to_convince", "ai_call_ok", "permission_text", "source", "campaign", "ad_id", "city", "language", "on_lead_list", "lead_rank", "buying_signals", "test_entry", "times_sent", "updated", "same_email_before"];
export const TASKS = ["task_id", "due", "priority", "status", "company", "contact", "email", "task", "what_to_say", "allowed_contact", "lead_id", "created", "updated", "my_notes"];

let queue = Promise.resolve();  // one at a time, so two quick clicks can't both think they are first
export function save(lead, settings) { const job = queue.then(() => store(lead, settings)); queue = job.catch(() => {}); return job; }

async function store(lead, {page, rules}) {
  const now = berlin(), today = now.slice(0, 10), L = o => o.en;
  const [inbound, tasks, companies] = await Promise.all([google.ready(rules.inbound_tab, INBOUND), google.ready(rules.task_tab, TASKS),
    google.read(rules.company_tab).then(t => t.rows).catch(e => { console.error("lead list not read:", e.message); return null; })]);
  // Only the same open page may change its own entry. Knowing someone's email address is not enough: that makes a new, marked row.
  const id = "in-" + createHash("sha256").update(lead.email + "|" + (lead.ref || randomUUID())).digest("hex").slice(0, 16);
  const old = inbound.rows.find(r => r.lead_id === id), before = inbound.rows.filter(r => r.lead_id !== id && String(r.email).toLowerCase() === lead.email).length;
  const hourAgo = berlin(new Date(Date.now() - 3600_000));
  if (!old && inbound.rows.filter(r => String(r.received) > hourAgo).length >= rules.max_new_per_hour) { const e = Error("too many new entries this hour"); e.code = 429; throw e; }
  const match = companies && onList(lead, companies), v = judge(lead, match, {page, rules}, today), p = lead.plan;
  const said = texts[lead.lang].form;
  const row = {
    lead_id: id, received: old?.received || now, name: lead.name, company: lead.company, email: lead.email, role: L(page.roles[lead.role]), headcount: lead.headcount,
    wants_test_lunch: lead.wants_test_lunch ? "yes" : "no", priority: v.priority, qualified: v.qualified, lunch_today: L(page.lunch_now[lead.lunch_now]),
    people_per_day: people(p), lunch_days: lunchDays(p), meals_per_day: meals(p), meals_in_two_weeks: p ? `${p.total[0]} to ${p.total[1]}` : "", company_share_eur: p ? `${p.cost[0]} to ${p.cost[1]} (at ${p.subsidy} per meal)` : "",
    has_to_convince: L(page.convince[lead.convince]), ai_call_ok: lead.ai_call_ok ? "yes" : "no",
    permission_text: [lead.wants_test_lunch && `${now} ticked: ${said.lunch}`, lead.ai_call_ok && `${now} ticked: ${said.call}`].filter(Boolean).join(" | "),
    source: lead.source || "direct", campaign: lead.campaign, ad_id: lead.ad, city: L(page.cities[lead.city]), language: lead.lang,
    on_lead_list: companies ? match ? "yes" : "no" : "not checked", lead_rank: match?.rank || "", buying_signals: String(match?.signals || "").slice(0, 1000),
    test_entry: isTest(lead, rules) ? "yes" : "no", times_sent: Number(old?.times_sent || 0) + 1, updated: now, same_email_before: before,
  };
  if (old) await google.change(rules.inbound_tab, inbound.head, old._row, row); else await google.add(rules.inbound_tab, inbound.head, row);
  // Raman's own columns, status and my_notes, are never overwritten.
  const task = {task_id: "task-" + id, due: v.due, priority: v.priority, company: lead.company, contact: `${lead.name}, ${row.role}`, email: lead.email, task: v.task + (before ? " The same email address sent another entry before: check which one is right." : ""), what_to_say: v.say, allowed_contact: v.channel, lead_id: id, updated: now};
  const had = tasks.rows.find(r => r.lead_id === id);
  if (had?.status === "nothing to do" && lead.wants_test_lunch) task.status = "open";  // first only the proposal, now a test lunch too
  if (had?.status === "open" && !lead.wants_test_lunch) task.status = "nothing to do";  // the request was taken back
  if (had) await google.change(rules.task_tab, tasks.head, had._row, task);
  else await google.add(rules.task_tab, tasks.head, {...task, status: lead.wants_test_lunch ? "open" : "nothing to do", created: now, my_notes: ""});
  return {id, priority: v.priority, repeat: !!old};
}
