"""What goes into the "Creatives" tab. n8n reads the tab, sends the rows here and writes back only what this returns.
Raman's two columns (decision, my_notes) are written once, for a new row, and never again."""
from .common import DATA, load, now, save
from .gallery import DECIDE, row

STATE = DATA / "sheet_state.json"
COLUMNS = ["creative_id", "decision", "state", "idea", "persona", "format", "platform", "hook", "hook_en", "post", "post_en", "call_to_action", "facts", "check_result", "notes", "cost_usd", "files", "link", "my_notes", "updated"]
WORDS = {"approve": "approved, not published (case study)", "change": "change requested", "reject": "rejected"}


def rows(recs, existing, state):
    """-> (rows to write, new state). Known rows get only the cells that changed."""
    have, out, state = {r["creative_id"]: r for r in existing if r.get("creative_id")}, [], {k: dict(v) for k, v in state.items()}
    for r in recs:
        old, s = have.get(r["id"]), state.setdefault(r["id"], {})
        said = str((old or {}).get("decision") or "").strip().lower()
        if said not in WORDS: said, s["decided"], s["version"] = "", None, None
        elif s.get("decided") != said: s.update(decided=said, version=r.get("version"))
        status = "blocked by checks" if r["state"] not in ("passed", DECIDE) else (DECIDE if r["state"] == DECIDE else "to review") if not said else WORDS[said] if s["version"] == r.get("version") else "the ad changed after your decision, please look again"
        want = {k: v for k, v in row(r).items() if k in COLUMNS} | dict(creative_id=r["id"], state=status)
        if not old: out.append(want | dict(decision="to review", my_notes="", updated=now())); continue
        diff = {k: v for k, v in want.items() if not _same(old.get(k), v)}
        if diff: out.append(dict(creative_id=r["id"]) | diff | dict(updated=now()))
    return out, state


def _same(a, b):
    a, b = ("" if x is None else str(x) for x in (a, b))
    try: return a == b or float(a) == float(b)
    except ValueError: return False


def sync(recs, existing):
    out, state = rows(recs, existing, load(STATE, {}))
    save(STATE, state)
    return out
