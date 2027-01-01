"""Decides what goes into the three Google Sheet tabs. n8n reads a tab, sends the rows here and writes back only what this returns.
Rule: Raman's words win. A row he edited or decided on is never overwritten by a new draft."""
import datetime as dt, hashlib, json, re, time
from .calls import scenario_of
from .common import DATA, load, now, save

STATE = DATA / "sheet_state.json"
OUTREACH = ["draft_id", "company", "contact", "step", "channel", "day", "subject_german", "german", "subject_english", "english", "sources", "approval", "state", "checks", "permission", "my_notes", "claude_review", "top_10", "made_by"]
CRM = ["domain", "company", "contact", "status", "next_step", "due_date", "last_call_summary", "last_call_id", "qualified", "do_not_contact", "permission", "simulated", "updated", "my_notes", "why_listed", "go_ahead_note"]
CALLS = ["call_id", "date", "company", "contact", "outcome", "booked_slot", "on_site_headcount", "current_lunch", "decision_maker", "objections", "qualified", "summary", "follow_up", "due_date", "minutes", "model", "recording", "simulated", "evidence", "scenario"]
APPROVED = "approved, not sent (case study)"
OWN_TEXT = "not reviewed by Claude: the text was changed in the sheet"  # claude_review is only Claude's reading, never an approval
TEXT = ["subject_german", "german", "subject_english", "english"]
WORDS = {"approve": "approve", "approved": "approve", "ok": "approve", "yes": "approve", "reject": "reject", "rejected": "reject", "no": "reject", "change": "change", "changes": "change"}


def print_of(row):
    """A fingerprint of the four text cells. Line breaks and spaces don't count, moving words between cells does."""
    return hashlib.sha256(json.dumps([re.sub(r"\s+", " ", str(row.get(k) or "")).strip() for k in TEXT]).encode()).hexdigest()[:16]


GONE = ("no longer in the top ten", "no longer approved for outreach")
BACK = "this company was off the list for a while, please approve again"
RESET = "the text changed after you approved it, please approve again"


def outreach_rows(drafts, existing, state, recheck=lambda row: [], clock=time.time, gone=GONE[0]):
    """-> (rows to write, new state). Existing rows get only the cells that changed."""
    have = {r["draft_id"]: r for r in existing if r.get("draft_id")}
    out, state = [], {k: dict(v) for k, v in state.items()}
    for d in drafts:
        checks = "; ".join((["REFUSED BY CHECKS: " + x for x in d["problems"]] or ["passed"]) + d["flags"])
        fresh = {k: d.get(k, "") for k in OUTREACH if k in d} | dict(approval="to review", state="to review" if not d["problems"] else "blocked by checks", checks=checks, permission="none", my_notes="")
        r = have.get(d["draft_id"])
        s = state.setdefault(d["draft_id"], {})
        if not r:  # the tab was read before another run wrote this row? Then don't write over what may be there by now
            if clock() - s.get("added", 0) > 180: out.append(fresh); s.update(written=[print_of(fresh)], approved=None, added=clock())
            continue
        now_fp, said = print_of(r), WORDS.get(str(r.get("approval") or "").strip().lower(), "to review")
        edited = now_fp not in s.get("written", [])  # every version we ever wrote, in case a write failed
        want = {}
        if said == "approve" and r.get("state") in GONE:  # an old approval doesn't come back to life by itself
            want = dict(approval="to review", state="to review", checks=BACK); s["approved"] = None
        elif said == "approve" and (s.get("approved") in (None, now_fp) or r.get("checks") == RESET):  # RESET in the sheet: he saw the notice and approved again
            again = recheck(r) if edited else d["problems"]
            if again: want = dict(state="blocked by checks", checks="; ".join("REFUSED BY CHECKS: " + x for x in again)); s["approved"] = None
            else: want = dict(state=APPROVED) | (dict(checks="your own text, passed the word checks") if edited else {}); s["approved"] = now_fp
        elif said == "approve":
            want = dict(approval="to review", state="to review", checks=RESET)  # the old fingerprint stays until the sheet shows the reset, in case this write fails
        elif said in ("reject", "change"):
            want = dict(state={"reject": "rejected", "change": "change requested"}[said]); s["approved"] = None
        else:
            s["approved"] = None
            if not edited and print_of(fresh) != now_fp:
                want = {k: v for k, v in fresh.items() if k not in ("approval", "my_notes")}; s["written"] = [*s.get("written", []), print_of(fresh)]
            elif not edited: want = dict(state=fresh["state"], checks=checks)
            elif r.get("checks") == RESET: want = {}
            else: want = dict(state="to review", checks="your own text, checked when you approve it")
        if d.get("claude_review") and r.get("state") not in GONE: want["claude_review"] = OWN_TEXT if edited else d["claude_review"] if said == "to review" or print_of(fresh) == now_fp else r.get("claude_review")
        if d.get("top_10") and r.get("state") not in GONE: want["top_10"] = d["top_10"]  # where the company stands now, says nothing about the text
        if d.get("made_by") and r.get("state") not in GONE: want["made_by"] = "edited in the sheet" if edited else d["made_by"] if print_of(fresh) == now_fp or "german" in want else r.get("made_by")
        want = {k: v for k, v in want.items() if str(r.get(k) or "") != str(v or "")}
        if want: out.append(dict(draft_id=d["draft_id"]) | want)
    for k, r in have.items():
        if k not in {d["draft_id"] for d in drafts} and r.get("state") not in GONE:
            out.append(dict(draft_id=k, state=gone)); state.get(k, {}).update(approved=None)
    return out, state


def sync_outreach(drafts, existing, recheck, gone=GONE[0]):
    rows, state = outreach_rows(drafts, existing, load(STATE, {}), recheck, gone=gone)
    save(STATE, state)
    return rows


def approvals(drafts, existing, changes):
    """How far each company's four messages are, after this sync."""
    now_state = {r["draft_id"]: r.get("state") for r in existing if r.get("draft_id")} | {r["draft_id"]: r["state"] for r in changes if "state" in r}
    return {co: [now_state.get(d["draft_id"]) for d in drafts if d["draft_id"].split("#")[0] == co] for co in {d["draft_id"].split("#")[0] for d in drafts}}


def crm_rows(companies, states, calls, existing, today=None, gone=GONE[0]):
    """One row per company. A call result outranks the drafts. my_notes belongs to Raman and is never written after the first time."""
    today = today or dt.date.today()
    have = {r["domain"]: r for r in existing if r.get("domain")}
    last, blocked, out = {}, {c["domain"] for c in calls if c["do_not_contact"]}, []
    for c in sorted(calls, key=lambda c: c["started"]): last[c["domain"]] = c
    test = {c["domain"]: dict(domain=c["domain"], company=c["company"], contact=c["contact"]) for c in calls}
    listed = [dict(domain=c["domain"], company=c["company"], contact=f"{c['contact'] or 'unknown'}, {c['contact_role']}", why_listed=c.get("why_listed", ""), go_ahead_note=c.get("go_ahead_note", "")) for c in companies]
    for c in listed + [t for d, t in test.items() if d not in {x["domain"] for x in listed}]:
        d, call, st = c["domain"], last.get(c["domain"]), states.get(c["domain"], [])
        ok, open_ = st.count(APPROVED), sum(x not in (APPROVED, "rejected") for x in st)
        row = c | dict(status=f"drafts: {ok} approved (not sent), {open_} open", next_step="Review the open drafts" if open_ else "Nothing to do: sending is not part of the case study", due_date=today.isoformat() if open_ else "",
                       last_call_summary="", last_call_id="", qualified="", do_not_contact="no", permission="none", simulated="")
        if call:
            row |= dict(status=call["status"], next_step=call["follow_up"], due_date=call["due_date"], last_call_summary=call["summary"], last_call_id=call["call_id"], qualified=call["qualified"], simulated="SIMULATED")
        if d in blocked:
            row |= dict(status="do not contact (SIMULATED)", next_step="None. Never contact again", due_date="", do_not_contact="yes")
        r = have.get(d)
        if not r: out.append(row | dict(updated=now(), my_notes="")); continue
        if d not in blocked and str(r.get("do_not_contact")).lower() == "yes": continue  # set by hand in the sheet: hands off
        if r.get("due_date") and r.get("status") == row["status"] and not call: row["due_date"] = r["due_date"]
        diff = {k: v for k, v in row.items() if str(r.get(k) or "") != str(v)}
        if diff: out.append(dict(domain=d) | diff | dict(updated=now()))
    listed_now = {c["domain"] for c in listed} | set(test)
    for d, r in have.items():  # replaced companies stay in the tab, but ask for nothing
        if d not in listed_now and r.get("status") not in GONE and str(r.get("do_not_contact")).lower() != "yes":
            out.append(dict(domain=d, status=gone, next_step="None", due_date="", updated=now()))
    return out


def same(a, b):
    """The sheet gives 2 back for 2.0."""
    a, b = ("" if x is None else str(x) for x in (a, b))
    try: return a == b or float(a) == float(b)
    except ValueError: return False


def call_rows(calls, existing):
    """New calls, and changed cells of known ones (a refusal can arrive late)."""
    have, out = {r["call_id"]: r for r in existing if r.get("call_id")}, []
    for c in {c["call_id"]: c for c in calls}.values():
        row, r = {k: c.get(k, "") for k in CALLS} | dict(scenario=scenario_of(c)), have.get(c["call_id"])
        diff = row if not r else {k: v for k, v in row.items() if not same(r.get(k), v)}
        if diff: out.append(dict(call_id=c["call_id"]) | diff)
    return out
