import page from "./settings.mjs";
import {texts} from "./texts.mjs";
import {bestDays, makePlan} from "./plan.mjs";

const q = new URLSearchParams(location.search), $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) k in e && k !== "list" ? e[k] = v : e.setAttribute(k, v); e.append(...kids.filter(x => x !== null)); return e; };
const S = {
  lang: q.get("lang") === "en" ? "en" : "de", city: Object.hasOwn(page.cities, q.get("city") || "") ? q.get("city") : page.city,
  people: [...page.example.people], days: bestDays(page.example.people), chosen: false, share: page.share.start, subsidy: page.subsidy.start, touched: false,
};
const ad = {source: q.get("utm_source") || "", campaign: q.get("utm_campaign") || "", ad: q.get("utm_content") || ""};
let T = texts[S.lang], shown = null;
const fill = s => s.replaceAll("{city}", page.cities[S.city][S.lang]).replaceAll("{price}", T.money([page.price.min, page.price.max])).replaceAll("{name}", page.contact.name).replaceAll("{email}", page.contact.email);
const ref = crypto.randomUUID();  // lets this open page correct its own entry, and nobody else's
const plan = () => S.days.length ? {...S, ...makePlan(S, page)} : null;
const inputs = () => ({people: [...S.people], days: [...S.days], share: S.share, subsidy: S.subsidy});
const valid = n => Number.isInteger(n) && n >= 0 && n <= page.max_people;

// The week: one column of dots per day
const COLS = 6, R = 6, GAP = 16;
function dots(n, eat, unit, rows) {
  const count = Math.ceil(n / unit), eating = Math.round(eat / unit), ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${COLS * GAP} ${rows * GAP}`); svg.setAttribute("aria-hidden", "true");
  for (let i = 0; i < count; i++) { const c = document.createElementNS(ns, "circle"); c.setAttribute("cx", (i % COLS) * GAP + GAP / 2); c.setAttribute("cy", rows * GAP - Math.floor(i / COLS) * GAP - GAP / 2); c.setAttribute("r", R); if (i < eating) c.setAttribute("class", "eat"); svg.append(c); }
  return svg;
}
function buildDays() {
  $("days").replaceChildren(...T.short.map((short, i) => {
    const box = el("div", {className: "day"}, el("div", {className: "dots"}));
    const input = el("input", {type: "number", min: 0, max: page.max_people, step: 1, value: S.people[i], inputMode: "numeric", "aria-label": T.planner.people.replace("{day}", T.days[i])});
    input.addEventListener("input", () => { const n = input.value === "" ? 0 : Number(input.value); input.setAttribute("aria-invalid", String(!valid(n))); if (!valid(n)) return; S.people[i] = n; S.touched = true; S.days = S.chosen ? S.days.filter(d => S.people[d] > 0) : bestDays(S.people); draw(); });
    input.addEventListener("focus", () => input.select());
    const b = el("button", {type: "button", "aria-label": T.planner.choose.replace("{day}", T.days[i])}, short);
    b.addEventListener("click", () => { S.chosen = S.touched = true; S.days = S.days.includes(i) ? S.days.filter(d => d !== i) : [...S.days, i].sort(); draw(); });
    box.append(input, b); return box;
  }));
}
function draw() {
  const max = Math.max(1, ...S.people), unit = [1, 2, 5, 10, 20, 50, 100].find(u => max / u <= COLS * 14), rows = Math.max(4, Math.ceil(Math.ceil(max / unit) / COLS));
  [...$("days").children].forEach((box, i) => {
    const on = S.days.includes(i), b = box.querySelector("button");
    box.classList.toggle("on", on); b.setAttribute("aria-pressed", on); b.disabled = !S.people[i];
    box.querySelector(".dots").replaceChildren(dots(S.people[i], S.people[i] * S.share / 100, unit, rows)); box.querySelector(".dots").style.width = "100%"; box.querySelector(".dots").style.maxWidth = "6.2rem";
  });
  $("example").textContent = S.touched ? T.planner.yours : T.planner.example;
  $("key").textContent = T.planner.dotEats + " " + T.planner.dot(unit);
  $("shareO").textContent = `${S.share} %`.replace(" ", S.lang === "de" ? " " : ""); $("subsidyO").textContent = S.subsidy ? T.eur(S.subsidy) : T.planner.none;
  $("share").setAttribute("aria-valuetext", $("shareO").textContent); $("subsidy").setAttribute("aria-valuetext", $("subsidyO").textContent);
  const p = plan(), lo = Math.max(0, S.share - page.share.margin), hi = Math.min(100, S.share + page.share.margin);
  $("shareN").textContent = T.planner.shareNote(lo, hi);
  const best = bestDays(S.people, S.days.length || 2), reset = best.length && best.join() !== S.days.join() ? el("button", {type: "button", className: "plain", onclick: () => { S.chosen = false; S.days = bestDays(S.people, S.days.length || 2); draw(); }}, T.planner.best) : null;
  if (!p && shown) proposal();
  if (!p) return $("result").replaceChildren(el("p", {}, T.result.none), ...(reset ? [reset] : []));
  const span = [Math.min(...p.perDay.map(d => d.meals[0])), Math.max(...p.perDay.map(d => d.meals[1]))];
  const row = (v, k) => el("div", {}, el("dt", {}, k), el("dd", {}, v));
  $("result").replaceChildren(...[el("h2", {}, T.result.h(p)), el("p", {}, T.result.sub),
    el("dl", {}, row(T.range(span), T.result.perDay), row(T.range(p.total), T.result.meals), row(T.money(p.cost), T.result.company), row(T.money(p.employee), T.result.employee)),
    p.quiet ? el("p", {}, T.result.quiet(p.quiet.day, p.quiet.meals)) : null, reset,
    el("a", {className: "go", href: "#request"}, T.result.next),
    el("p", {className: "small"}, fill(T.result.fees) + " ", el("a", {href: S.lang === "de" ? "https://bellabona.com/tax-benefits" : "https://bellabona.com/en/tax-benefits", rel: "noopener", target: "_blank"}, T.result.tax))].filter(Boolean));
  if (shown) proposal();
}

// The form
const keep = {};
function field(name, label, props, wide) {
  const e = props.options ? el("select", {id: name, name}, el("option", {value: ""}, T.form.pick), ...Object.entries(props.options).map(([k, v]) => el("option", {value: k}, v[S.lang]))) : el("input", {id: name, name, ...props});
  e.value = keep[name] ?? ""; e.setAttribute("aria-describedby", name + "-e"); e.addEventListener("input", () => { keep[name] = e.value; e.removeAttribute("aria-invalid"); $(name + "-e").textContent = ""; });
  return el("div", {className: "f" + (wide ? " wide" : "")}, el("label", {htmlFor: name}, label), e, el("span", {className: "err", id: name + "-e"}));
}
const tick = (name, label, help) => { const i = el("input", {type: "checkbox", id: name, checked: !!keep[name]}); i.addEventListener("change", () => keep[name] = i.checked); return el("div", {className: "tick wide"}, i, el("label", {htmlFor: name}, label), el("small", {}, help)); };
function buildForm() {
  const F = T.form; keep.convince ??= Object.hasOwn(page.convince, q.get("for") || "") ? q.get("for") : "management";
  const seg = el("fieldset", {className: "wide"}, el("legend", {}, F.convince), el("div", {className: "seg"}, ...Object.entries(page.convince).map(([k, v]) => { const i = el("input", {type: "radio", name: "convince", value: k, checked: keep.convince === k}); i.addEventListener("change", () => { keep.convince = k; if (shown) proposal(); }); return el("label", {}, i, v[S.lang]); })));
  const trap = el("div", {className: "trap", "aria-hidden": "true"}, el("input", {id: "homepage", name: "homepage", tabIndex: -1, autocomplete: "off"}));
  const send = el("button", {className: "go", id: "send"}, F.send);
  $("form").replaceChildren(seg, field("name", F.name, {autocomplete: "name", maxLength: 80}), field("company", F.company, {autocomplete: "organization", maxLength: 120}), field("email", F.email, {type: "email", autocomplete: "email", maxLength: 160}), field("headcount", F.headcount, {type: "number", min: 1, max: page.max_people, step: 1, inputMode: "numeric"}),
    field("role", F.role, {options: page.roles}), field("lunch_now", F.now, {options: page.lunch_now}), tick("wants_test_lunch", F.lunch, F.lunchHelp), tick("ai_call_ok", F.call, F.callHelp), trap,
    el("details", {className: "wide"}, el("summary", {}, F.privacy), el("p", {}, fill(F.privacyText))), el("div", {className: "wide", id: "fail", role: "alert"}), el("div", {className: "wide"}, send));
}
const values = () => ({name: $("name").value.trim(), company: $("company").value.trim(), email: $("email").value.trim(), role: $("role").value, headcount: Number($("headcount").value), convince: keep.convince, lunch_now: $("lunch_now").value, wants_test_lunch: $("wants_test_lunch").checked, ai_call_ok: $("ai_call_ok").checked, city: S.city, lang: S.lang, homepage: $("homepage").value, ref, ...ad, ...(S.touched && S.days.length ? {plan: inputs()} : {})});
function complain(fields) {
  for (const f of fields) if ($(f + "-e")) { $(f).setAttribute("aria-invalid", "true"); $(f + "-e").textContent = T.form.errors[f]; }
  const other = fields.filter(f => !$(f + "-e")); $("fail").replaceChildren(...(other.length ? [el("p", {className: "fail"}, other.map(f => T.form.errors[f] || f).join(" "))] : []));
  const first = fields.find(f => $(f + "-e")); if (first) $(first).focus();
}
function precheck(v) {
  return [["name", v.name.length > 1], ["company", v.company.length > 1], ["email", /^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/.test(v.email)], ["headcount", Number.isInteger(v.headcount) && v.headcount >= 1 && v.headcount <= page.max_people], ["role", !!v.role], ["lunch_now", !!v.lunch_now], ["plan", !$("days").querySelector("[aria-invalid=true]")]].filter(x => !x[1]).map(x => x[0]);
}
$("form").addEventListener("submit", async e => {
  e.preventDefault(); const v = values(), wrong = precheck(v), F = T.form; complain(wrong); if (wrong.length) return;
  $("send").disabled = true; $("send").textContent = F.sending;
  let r = null, d = {}; try { r = await fetch("api/lead", {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(v)}); d = await r.json(); } catch {}
  $("send").disabled = false; $("send").textContent = T.form.send;
  if (r?.ok && d.ok) return open(v, !v.plan ? v.wants_test_lunch ? "lunchOnly" : "noPlan" : v.wants_test_lunch ? "savedLunch" : "saved");
  if (r?.status === 422) return complain(d.fields || []);
  $("fail").replaceChildren(el("div", {className: "fail"}, el("p", {}, r?.status === 429 ? F.busy : F.failed), el("button", {type: "button", className: "plain", onclick: () => open(v, "unsaved")}, F.anyway)));
});

// The one-page proposal
function open(v, state) { $("fail").replaceChildren(); shown = {v, state, day: new Date()}; proposal(); $("done").hidden = false; $("done").scrollIntoView(); $("done").focus({preventScroll: true}); }
function proposal() {
  const {v, state, day} = shown, D = T.done, p = S.touched ? plan() : null;
  const changed = state !== "unsaved" && JSON.stringify(p ? inputs() : null) !== JSON.stringify(v.plan ?? null);  // the numbers on screen are no longer the saved ones
  const said = el("p", {className: "state", role: "status"}, D[changed ? "changed" : state]);
  if (!p) return $("done").replaceChildren(said);
  const x = T.proposal(p, keep.convince), t = T.table, date = day.toLocaleDateString(S.lang === "de" ? "de-DE" : "en-GB", {day: "numeric", month: "long", year: "numeric"});
  const sheet = el("article", {className: "sheet"}, el("h2", {}, x.title), el("p", {className: "meta"}, `${v.company} · ${t.owner}: ${v.name} · ${t.date}: ${date}`), ...x.paragraphs.map(s => el("p", {}, s)),
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, t.day), el("th", {}, t.people), el("th", {}, t.meals))), el("tbody", {}, ...p.perDay.map(d => el("tr", {}, el("td", {}, T.days[d.day]), el("td", {}, String(d.people)), el("td", {}, T.range(d.meals)))))),
    el("h3", {}, t.askH), el("ul", {}, ...t.ask.map(s => el("li", {}, s))), el("p", {className: "fine"}, fill(t.assumption)));
  const copy = el("button", {type: "button", className: "plain"}, D.copy);
  copy.addEventListener("click", async () => { try { await navigator.clipboard.writeText([x.title, `${v.company}, ${t.owner}: ${v.name}, ${date}`, ...x.paragraphs, p.perDay.map(d => `${T.days[d.day]}: ${t.people} ${d.people}, ${t.meals} ${T.range(d.meals)}`).join("\n"), t.askH + ":\n" + t.ask.map(s => "- " + s).join("\n"), fill(t.assumption)].join("\n\n")); copy.textContent = D.copied; } catch { copy.textContent = D.copyFailed; } });
  $("done").replaceChildren(said, el("div", {className: "tools"}, el("button", {type: "button", className: "go", onclick: () => window.print()}, D.print), copy), sheet);
}

function words() {
  T = texts[S.lang]; document.documentElement.lang = S.lang; document.title = T.title;
  $("note").textContent = T.note; $("lang").textContent = T.other; $("lang").setAttribute("aria-label", T.otherLabel); $("lang").lang = S.lang === "de" ? "en" : "de";
  $("h1").textContent = T.h1; $("lead").textContent = fill(T.lead); $("skip").textContent = T.skip; $("ph").textContent = T.planner.h; $("shareL").textContent = T.planner.share; $("subsidyL").textContent = T.planner.subsidy; $("fh").textContent = T.form.h; $("fp").textContent = T.form.p;
  buildDays(); buildForm(); draw();
}
for (const [id, r, k] of [["share", page.share, "share"], ["subsidy", {min: 0, ...page.subsidy}, "subsidy"]]) { Object.assign($(id), {min: r.min, max: r.max, step: r.step}); $(id).value = S[k]; $(id).addEventListener("input", () => { S[k] = Number($(id).value); S.touched = true; draw(); }); }
$("lang").addEventListener("click", () => { S.lang = S.lang === "de" ? "en" : "de"; words(); });
words();
