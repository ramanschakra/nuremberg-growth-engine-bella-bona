"""Four messages per company. The AI writes labelled pieces; code decides whether a draft is accepted.
python -m outreach.drafts                 write what is missing
python -m outreach.drafts --only a.de     one company
python -m outreach.drafts --redo a.de     write one company again, or --redo all (approved or edited rows in the sheet stay protected)"""
import datetime as dt, difflib, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from .common import DATA, SETTINGS, Ledger, ask, load, now, save

FOLDER = DATA / "drafts"
TRIES = 3
KINDS = ["company_fact", "product", "question", "other"]
PIECE = dict(type="object", additionalProperties=False, required=["kind", "ref", "de", "en", "new_paragraph"], properties=dict(
    kind=dict(type="string", enum=KINDS), ref=dict(type="string"), de=dict(type="string"), en=dict(type="string"), new_paragraph=dict(type="boolean")))
MESSAGE = dict(type="object", additionalProperties=False, required=["step", "subject_de", "subject_en", "pieces"], properties=dict(
    step=dict(type="integer"), subject_de=dict(type="string"), subject_en=dict(type="string"), pieces=dict(type="array", items=PIECE)))
SCHEMA = dict(type="object", additionalProperties=False, required=["messages"], properties=dict(messages=dict(type="array", items=MESSAGE)))
VERDICT = dict(type="object", additionalProperties=False, required=["problems"], properties=dict(problems=dict(type="array", items=dict(
    type="object", additionalProperties=False, required=["step", "sentence", "why"], properties=dict(step=dict(type="integer"), sentence=dict(type="string"), why=dict(type="string"))))))
TOPICS = r"(?i)\bobst|getränk|\bkaffee|event|sommerfest|\bstelle(n)?\b|stellenanzeige|mitarbeitende|mitarbeiter|beschäftigt|\bwachs|dachterrasse|gutschein|yoga|\bhr-team"

LOWER = r"^(In|Im|Bei|Beim|Zu|Zum|Zur|Das|Dass|Dies|Diese|Der|Die|Wir|Ich|Mit|An|Am|Auf|Da|Für|Falls|Wenn|Weil|Vielleicht|Nach|Gern|Gerne|Noch|Unter|Neben|Auch|Als|Ein|Eine|Vor|Es|Rund|Etwa|Mir|Mich|Mein|Meine|Unser|Unsere|Wie|Wer|Kurz|Regelmäßige|Kostenlose|Frisches)\b"


def persona(c):
    return SETTINGS["personas"].get(c["contact_type"]) or SETTINGS["personas"]["default"]


def prompt(c, steps, feedback=None):
    p = persona(c)
    who = f"{c['contact']}, {c['contact_role']}" if c["contact"] else "unknown person"
    return "\n".join([
        "You write cold outreach DRAFTS in German for Bella&Bona, with a faithful English version of each piece beside it. Nothing is sent; a person reviews every draft.",
        "Style: how a thoughtful colleague writes. Short, plain, warm, formal Sie. No buzzwords, no exclamation marks, no flattery, no dashes as punctuation, no 'I hope this finds you well'. Natural German, not translated English.",
        "Don't explain the company to itself and never cite a source or say 'I found your job ad on...'. Mention a fact lightly, then move to lunch. A fact must lead logically to the lunch question; if the link is weak, say less.",
        f"Company: {c['short']}. Site we mean: {c['site']}. Reader: {who}. Likely worry of this reader: {p['worry']}",
        ("This reader probably doesn't decide about lunch. In step 1, ask who looks after lunch or office services. In later steps keep it easy to pass on." if p["ask_who"] else "This reader can plausibly speak about lunch or benefits for staff."),
        "COMPANY FACTS, the only things you may say about the company (id, type, quote from the source):", *[f"{f['id']} [{f['kind']}] {f['quote']}" for f in c["facts"]],
        "PRODUCT FACTS, the only things you may say about Bella&Bona (id, meaning):", *[f"{k}: {v['de']} / {v['en']}" for k, v in SETTINGS["product_facts"].items()],
        f"In step 3 use these product facts for the worry: {', '.join(p['answer'])}.",
        "Write each message as pieces, in reading order. kind=company_fact: says something about the company, ref = one fact id, stays strictly inside that quote. kind=product: says something about Bella&Bona or the offer, ref = one product fact id. kind=question: ends with a question mark, ref empty, assumes nothing about their lunch or canteen. kind=other: everything else such as a transition, ref empty, contains no facts at all.",
        "Rules: one sentence or two short ones per piece. Leave out greeting and sign-off, code adds them. Never say or imply that they have or lack a canteen, or that staff are unhappy; ask openly. Never use Herr or Frau. Prefer head count, food, benefits and events; use a job ad only when nothing else is left, and then without a gendered job title (say 'eine Stelle im Bereich ...'). The LinkedIn note must also make sense on its own: the fact and the reason to connect belong together. A single job ad means one open role, not 'you are growing'. Do not name numbers of open jobs. If you mention head count, use the exact number and place from the quote. No launch date, discount, tax, customers, ratings, delivery promises, or claims about effects, health, taste or sustainability. The meal goes to the office of the reader's company.",
        "Subjects for emails: 3 to 7 words, specific, no clickbait. LinkedIn has empty subjects.",
        "MESSAGES TO WRITE:", *[f"step {s['step']} ({s['channel']}, at most {s['max_chars'] - 80} characters, product facts {'allowed' if s['product'] else 'NOT allowed'}, company fact {s['fact']}): {s['goal']}" for s in steps],
        *(["Your last version was rejected. Fix exactly these problems and keep the rest:", *feedback] if feedback else [])])


def body(c, m, lang):
    """Greeting and sign-off come from settings, so the AI can't guess Herr or Frau."""
    text = ""
    for p in m["pieces"]:
        text += ("\n\n" if p["new_paragraph"] and text else " " if text else "") + p[lang].strip()
    if lang == "de":  # after "Guten Tag ...," German goes on in lower case, except for nouns, names and Sie/Ihr
        text = re.sub(LOWER, lambda m: m.group(0).lower(), text)
    greeting = SETTINGS["greeting"][lang].format(name=c["contact"]) if c["contact"] else {"de": "Guten Tag,", "en": "Hello,"}[lang]
    if m["step"] in {s["step"] for s in SETTINGS["sequence"] if s["channel"] == "LinkedIn"}:
        return f"{greeting} {text}"
    return f"{greeting}\n\n{text}\n\n{SETTINGS['closing'][lang]}\n{SETTINGS['sender']}"


def numbers(s):
    return re.findall(r"\d+(?:[.,]\d+)?", s)


def text_problems(text, own_words=True):
    """Word-level rules. Also used on text that Raman edits in the sheet."""
    rules = dict(SETTINGS["never"]["everywhere"]) | (SETTINGS["never"]["our_words"] if own_words else {})
    return [f"{name}: '{m.group(0)}'" for name, rx in rules.items() if (m := re.search(rx, text))]


def edited_problems(row):
    """Text that Raman typed: both languages, nothing empty."""
    bad = [f"the {lang} text is empty or nearly empty" for lang in ("german", "english") if len(str(row.get(lang) or "").strip()) < 40]
    return bad + text_problems("\n".join(str(row.get(k) or "") for k in ("subject_german", "german", "subject_english", "english")))


def check(c, m, step):
    """Every reason to refuse a draft. An empty list means it passed."""
    bad, known = [], {f["id"]: f for f in c["facts"]}
    used = [p for p in m["pieces"] if p["kind"] == "company_fact"]
    for p in m["pieces"]:
        both, where = p["de"] + " " + p["en"], f"'{p['de'][:60]}'"
        if not p["de"].strip() or not p["en"].strip():
            bad.append(f"{where}: a language is missing")
        if p["kind"] == "company_fact":
            f = known.get(p["ref"])
            if not f:
                bad.append(f"{where}: no such company fact {p['ref']!r}"); continue
            bad += [f"{where}: {n} is not in the source quote" for n in numbers(both) if n not in numbers(f["quote"])]
            stems = {w[:5].lower() for w in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", f["quote"])}
            if not stems & {w[:5].lower() for w in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", p["de"])}:
                bad.append(f"{where}: shares no word with its source quote")
            bad += [f"{where}: {x}" for x in text_problems(both, own_words=False)]
        else:
            bad += [f"{where}: {x}" for x in text_problems(both)]
            bad += [f"{where}: number {n} is not allowed" for n in numbers(both) if n not in SETTINGS["allowed_numbers"]]
            if p["kind"] == "product" and p["ref"] not in SETTINGS["product_facts"]:
                bad.append(f"{where}: no such product fact {p['ref']!r}")
            if p["kind"] == "question" and not p["de"].strip().endswith("?"):
                bad.append(f"{where}: labelled as a question but isn't one")
            if p["kind"] == "other" and (c["short"].lower() in p["de"].lower() or re.search(TOPICS, p["de"])):
                bad.append(f"{where}: talks about the company without a source")
    allowed = step["product"]
    if not allowed and any(p["kind"] == "product" and p["ref"] != "launch" for p in m["pieces"]):
        bad.append("this message must not pitch the product")
    if step["fact"] == "required" and not used:
        bad.append("no company fact, so it could go to anyone")
    if step["channel"] == "email" and not (m["subject_de"].strip() and m["subject_en"].strip()):
        bad.append("the subject is missing")
    bad += [f"subject: {x}" for x in text_problems(m["subject_de"] + " " + m["subject_en"])]
    bad += [f"subject: number {n} is not allowed" for n in numbers(m["subject_de"] + m["subject_en"])]
    n = len(body(c, m, "de"))
    if n > step["max_chars"]:
        bad.append(f"{n} characters, at most {step['max_chars']}")
    if step["step"] == 1 and persona(c)["ask_who"] and not re.search(r"(?i)\bwer\b|\b(an|bei) wen\b|\bwem\b|ansprechp|zuständig|richtige (person|stelle)", body(c, m, "de")):
        bad.append("this reader probably doesn't decide: ask who looks after lunch")
    if step["step"] == 1 and "?" not in body(c, m, "de"):
        bad.append("the first message asks nothing")
    return bad


def second_look(c, messages, ledger=None):
    """Another, cheaper AI compares each statement with its quote. It can only reject, never approve on its own."""
    known = {f["id"]: f["quote"] for f in c["facts"]} | {k: v["de"] for k, v in SETTINGS["product_facts"].items()}
    lines = [f"step {m['step']} | {p['kind']} | SENTENCE: {p['de']} | SOURCE: {known.get(p['ref'], 'none')}" for m in messages for p in m["pieces"]]
    r = ask("checker", "Check outreach drafts written by Bella&Bona, a lunch supplier. Product sources describe Bella&Bona. Company sources come from the reader's own company, so 'Sie', 'Ihr' and 'bei Ihnen' mean that company, and a benefit or event listed there is one it has. Report a sentence ONLY if (a) it states something about the company or product that its SOURCE does not say, or (b) a question or 'other' sentence asserts as fact that the company has or lacks a canteen, is growing, or has a problem. "
            "The topic of every message is lunch, so adding the words lunch, meal, office or team to a product sentence is fine. Paraphrase, leaving things out, polite phrases, saying why one writes, and open questions are fine. If nothing is wrong return an empty list.\n" + "\n".join(lines), VERDICT, 3000, ledger)
    return [(p["step"], f"'{p['sentence'][:80]}': {p['why']}") for p in r["problems"]]


def write_company(c, ledger=None, steps=None):
    """Up to three tries. Passed messages are kept, only rejected ones are written again."""
    todo, done, feedback, history = list(steps or SETTINGS["sequence"]), {}, None, []
    for attempt in range(TRIES):
        got = {m["step"]: m for m in ask("writer", prompt(c, todo, feedback), SCHEMA, 7000, ledger)["messages"]}
        problems = {s["step"]: check(c, got[s["step"]], s) if s["step"] in got else ["missing"] for s in todo}
        for step, why in second_look(c, [got[s["step"]] for s in todo if s["step"] in got], ledger):
            problems.setdefault(step, []).append(why)
        for s in todo:
            if s["step"] in got:
                done[s["step"]] = dict(got[s["step"]], problems=problems[s["step"]])
        history.append({k: v for k, v in problems.items() if v})
        todo = [s for s in todo if problems[s["step"]]]
        if not todo: break
        feedback = [f"step {s['step']}: {x}" for s in todo for x in problems[s["step"]]] + ["Rejected text: " + json.dumps([done[s["step"]] for s in todo if s["step"] in done], ensure_ascii=False)]
    return dict(domain=c["domain"], company=c["company"], made=now(), facts=c["facts"], rejected_before=history, messages=[done[k] for k in sorted(done)])


def made_by(d, m):
    """Said openly for every text: which engine run, or that Claude wrote it by hand."""
    if d.get("written_by"): return "hand-written by Claude"
    if d.get("made_by"): return f"new engine, {dt.date.fromisoformat(d['made'][:10]):%-d %B %Y}, no hand edits"
    return "engine first version, reworded by Claude" if d.get("reworded") or re.search(r"(?i)^changed|text changed", m.get("claude_review") or "") else "engine, no hand edits"


def rows(snapshot):
    """One row per draft, as it goes into the sheet."""
    out = []
    for c in snapshot["companies"]:
        d = load(FOLDER / f"{c['domain']}.json")
        if not d: continue
        links = {f["id"]: f for f in d.get("facts", c["facts"])}  # the facts as they were when this was written
        for m in d["messages"]:
            s = next(x for x in SETTINGS["sequence"] if x["step"] == m["step"])
            used = [links[p["ref"]] for p in m["pieces"] if p["kind"] == "company_fact" and p["ref"] in links]
            out.append(dict(draft_id=f"{c['domain']}#{m['step']}", company=c["company"], contact=f"{c['contact'] or 'unknown'}, {c['contact_role']}", step=m["step"], channel=s["channel"], day=s["day"],
                            subject_german=m["subject_de"], german=body(c, m, "de"), subject_english=m["subject_en"], english=body(c, m, "en"),
                            sources="\n".join(dict.fromkeys(f"{f['quote'][:160]} | {f['url']}" for f in used)) or "no company fact used", problems=m["problems"], claude_review=m.get("claude_review", ""), top_10=c.get("top_10", ""), made_by=made_by(d, m), masked=mask(c, body(c, m, "de"))))
    for r in out:  # the "could go to anyone" test: how close is it to the same step for another company, names removed?
        near = max(((difflib.SequenceMatcher(None, r["masked"], o["masked"], autojunk=False).ratio(), o["company"]) for o in out if o["step"] == r["step"] and o is not r), default=(0, ""))
        r["flags"] = ([f"generic: {near[0]:.0%} the same as {near[1]}"] if near[0] >= 0.75 else []) + (["generic: no company fact"] if r["sources"] == "no company fact used" else [])
    return out


def mask(c, text):
    for w in sorted({c["short"], c["company"], c["site"], c["contact"] or ""}, key=len, reverse=True):
        text = text.replace(w, "X") if w else text
    return text.replace(SETTINGS["sender"], "")


def main(args):
    snapshot = load(DATA / "snapshot.json")
    if not snapshot: raise SystemExit("Run python -m outreach.snapshot first")
    pick = args[args.index("--only") + 1] if "--only" in args else args[args.index("--redo") + 1] if "--redo" in args else None
    step = int(args[args.index("--step") + 1]) if "--step" in args else None
    ledger = Ledger()

    def one(c):
        f = FOLDER / f"{c['domain']}.json"
        if (pick and pick != "all" and c["domain"] != pick) or (f.exists() and "--redo" not in args): return
        old = load(f)
        if step and old:  # one message again, the other three stay; its facts keep their own numbers
            d = write_company(c | dict(facts=[x | dict(id=f"N{i}") for i, x in enumerate(c["facts"], 1)]), ledger, [s for s in SETTINGS["sequence"] if s["step"] == step])
            d["messages"] = sorted([m for m in old["messages"] if m["step"] != step] + d["messages"], key=lambda m: m["step"])
            d["facts"] = [x for x in old.get("facts", []) if not x["id"].startswith("N")] + d["facts"]
        else:
            d = write_company(c, ledger)
        save(f, d)
        print(f"{c['company']}: {sum(not m['problems'] for m in d['messages'])} of {len(d['messages'])} passed, rejected on the way: {[sorted(h) for h in d['rejected_before']]}; Build 2 spend ${ledger.spent():.4f}", flush=True)
    with ThreadPoolExecutor(5) as pool: list(pool.map(one, snapshot["companies"]))


if __name__ == "__main__": main(sys.argv[1:])
