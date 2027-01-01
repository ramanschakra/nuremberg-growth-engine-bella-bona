"""Build 2 service, on this Mac only (127.0.0.1:8770): the call page, and the decisions n8n asks for before it writes the sheet.
It has no function that can send a message or dial a number. The voice call runs between this browser and OpenAI.
python -m outreach.server"""
import datetime as dt, http.server, json, os, pathlib, re, subprocess, sys, threading, time, uuid
from urllib.parse import parse_qs, urlparse
import requests
from . import calls, drafts, export, sheet, snapshot as snap, summary, timing, writer
from .common import DATA, ROOT, SETTINGS, Ledger, SpendLimit, env, load, save

PORT, C = 8770, SETTINGS["call"]
OPENAI = "https://api.openai.com/v1/realtime/calls"
LIVE, LOCK = {}, threading.RLock()


def scenarios():
    """What the call page offers: the first script has its own opening, the natural one has two scenarios."""
    return {k: v for k, v in C["scenarios"].items() if (k == "first") == (C["script"] == "first")}


def instructions(company, today, scenario=None):
    facts = "\n".join("- " + v["de"] for v in SETTINGS["product_facts"].values())
    s, days = C["slots"], ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    calendar = ", ".join(f"{days[(today + dt.timedelta(d)).weekday()]} {today + dt.timedelta(d)}" for d in range(s["min_days_ahead"], 22) if calls.check_slot(str(today + dt.timedelta(d)), s["from"], today)[0])
    return (pathlib.Path(__file__).parent / "scripts" / (C["script"] + ".md")).read_text().format(contact=company["contact"], company=company["name"], town=company["town"], opening=opening(company, scenario), situation=pick(scenario).get("situation", "") + (f"\nIm Lunch-Planer auf der Website hat die Person angegeben: {company['told']}. Nutze das nur, um nicht noch einmal danach zu fragen. Zähl es nicht auf." if company.get("told") and scenario != "surprise" else ""), start=pick(scenario).get("start", ""), facts=facts, calendar=calendar,
        today=f"{days[today.weekday()]}, {today}", first=s["from"], last=s["to"], canteen=C["objections"]["canteen"]["de"], too_expensive=C["objections"]["too_expensive"]["de"], address=C["address"][C["say_ihr_to_the_team"]], rules="\n".join("- " + r for r in C["rules"]))


INBOUND = DATA / "inbound.json"


def companies():
    """The invented companies from the settings, plus test entries from the Build 4 planner that ticked "the AI assistant may call me"."""
    return C["test_companies"] + load(INBOUND, [])


def from_planner(rows):
    """n8n sends the sheet tab "Inbound". Only invented companies (.example addresses) that agreed to an AI call get through."""
    keep, lunch = {}, {"Everyone sorts out their own": "jede Person kümmert sich selbst", "We have a canteen": "es gibt eine Kantine", "We already get deliveries": "es wird schon geliefert", "We have meal vouchers or an allowance": "es gibt Gutscheine oder einen Zuschuss"}
    days = {"Mon": "Montag", "Tue": "Dienstag", "Wed": "Mittwoch", "Thu": "Donnerstag", "Fri": "Freitag"}
    plain = lambda v: re.sub(r"[^\w .&'-]", "", str(v or ""))[:60].strip()  # a stranger's words must not become instructions for the voice
    short = lambda v, words: " ".join(plain(v).split()[:words])  # long enough for a name, too short for a request
    for r in rows:
        dom = str(r.get("email") or "").rpartition("@")[2].lower()
        if any(str(r.get(k)) != "yes" for k in ("ai_call_ok", "wants_test_lunch", "test_entry")) or not dom.endswith(".example") or not plain(r.get("name")) or not plain(r.get("company")): continue
        if dom in {c["domain"] for c in C["test_companies"]}: continue
        told = [f"Mittagessen heute: {lunch[r['lunch_today']]}" if r.get("lunch_today") in lunch else "", "mögliche Lunch-Tage: " + ", ".join(days[d] for d in str(r.get("lunch_days") or "").split(", ") if d in days) if r.get("lunch_days") else ""]
        keep[dom] = dict(name=short(r["company"], 5) + " (TEST)", domain=dom, contact=short(r["name"], 3), town={"Nuremberg": "Nürnberg"}.get(r.get("city"), plain(r.get("city"))), told="; ".join(t for t in told if t), planner=True)
    if list(keep.values()) != load(INBOUND, []): save(INBOUND, list(keep.values()))
    return [dict(ready=len(keep))]


def pick(scenario): return scenarios()[scenario or next(iter(scenarios()))]
def opening(company, scenario=None): return pick(scenario)["opening"].format(contact=company["contact"])


def fn(name, about, **props):
    return dict(type="function", name=name, description=about, parameters=dict(type="object", properties=props, required=list(props), additionalProperties=False))


TOOLS = [fn("note_answer", "Silently save one new thing the prospect said, in the prospect's own words. Speak your answer first, then call this in the same response.", field=dict(type="string", enum=["onsite_headcount", "current_lunch", "decision_maker", "objection", "not_now"]), value=dict(type="string", description="headcount: digits only. decision_maker: full name and role as said. objection: canteen, too_expensive, or their own words. not_now: their reason for waiting")),
         fn("propose_tasting", "Check a slot before reading it back.", date=dict(type="string", description="YYYY-MM-DD"), time=dict(type="string", description="HH:MM, 24 hours")),
         fn("confirm_tasting", "Book the proposed slot. Only after the prospect clearly said yes to the slot you read back."),
         fn("finish_call", "End the call, after saying goodbye.", reason=dict(type="string", enum=["done", "not_interested", "call_back", "do_not_call"]))]


def tools():
    """The natural script takes no notes while talking: they are worked out from the transcript afterwards, by the same rules, so they cost no time."""
    return TOOLS if C["notes_during_call"][C["script"]] else TOOLS[1:-1] + [TOOLS[-1] | dict(description="End the call. Say nothing before it, the one goodbye comes afterwards.")]


def cost(u, m):
    """US dollars for one answer of the voice model, from OpenAI's own token counts."""
    i, o = u.get("input_token_details") or {}, u.get("output_token_details") or {}
    c = i.get("cached_tokens_details") or {}
    ca, ct = c.get("audio_tokens") or 0, c.get("text_tokens") or 0
    return (max(0, (i.get("audio_tokens") or 0) - ca) * m["audio_in"] + ca * m["audio_cached"] + max(0, (i.get("text_tokens") or 0) - ct) * m["text_in"] + ct * m["text_cached"]
            + (o.get("audio_tokens") or 0) * m["audio_out"] + (o.get("text_tokens") or 0) * m["text_out"]) / 1e6


def hang_up(openai_id):
    """True once OpenAI confirms the call is over (404: it was over already)."""
    for wait in (0, 1, 3):
        time.sleep(wait)
        try:
            if requests.post(f"{OPENAI}/{openai_id}/hangup", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, timeout=10).status_code in (200, 204, 404): return True
        except requests.RequestException: pass
    print("WARNING: OpenAI did not confirm the hang-up", openai_id, flush=True)
    return False


def key_problem():
    """A tiny question before each call (about $0.00002). Without it, a key over its limit connects and then stays silent."""
    m, l, k = SETTINGS["models"]["checker"], Ledger(), f"key-{time.time()}"
    l.reserve(k, 0.0001, m["name"])
    try: r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, json=dict(model=m["name"], input="Say OK.", store=False, max_output_tokens=16), timeout=20)
    except requests.RequestException: return "OpenAI could not be reached. Check the internet connection."
    if r.ok: return None
    l.settle(k, 0)
    try: e = r.json().get("error") or {}
    except ValueError: e = {}
    if e.get("code") == "api_key_spend_limit_exceeded": return "the OpenAI key has reached its own spend limit. Raise it at platform.openai.com/api-keys (adding credits alone doesn't change it)."
    return f"OpenAI refused the key ({r.status_code}): {str(e.get('message') or '')[:200]}"


def start_call(mode, sdp, dom, scenario=None):
    company = next((c for c in companies() if c["domain"] == dom), None)
    if mode not in C["models"] or not company: raise ValueError("choose a model and one of the invented test companies")
    scenario = scenario or next(iter(scenarios()))
    if scenario not in scenarios(): raise ValueError("unknown kind of call")
    if not sdp.startswith("v=0"): raise ValueError("no audio connection offer")
    if not calls.suppressed(dom) and (why := key_problem()): raise ValueError(why)
    with LOCK:
        if calls.suppressed(dom): raise ValueError(f"{company['name']} asked not to be called again. Choose another test company.")
        if any(not l["done"] for l in LIVE.values()): raise ValueError("another call is still running")
        cid, today = dt.datetime.now().strftime("call-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], dt.date.today()
        Ledger().reserve(cid, C["reserve_usd"][mode], C["models"][mode]["name"])
        live = LIVE[cid] = dict(call=calls.Call(cid, mode, company, today, scenario), began=time.time(), seen=time.time(), usd=0.0, answers=0, done=False, openai_id=None)
    session = dict(type="realtime", model=C["models"][mode]["name"], instructions=instructions(company, today, scenario), output_modalities=["audio"], max_output_tokens=1500, reasoning=dict(effort=C["reasoning"]), tools=tools(), tool_choice="auto",
                   audio=dict(input=dict(transcription=dict(model=C["transcriber"]["name"], languages=["de"]), turn_detection=C["turn_detection"], noise_reduction=dict(type="near_field")), output=dict(voice=C["voice"])))
    try:
        r = requests.post(OPENAI, headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, files=dict(sdp=(None, sdp, "application/sdp"), session=(None, json.dumps(session), "application/json")), timeout=(10, 40))
    except requests.RequestException:
        r = None
    if r is None or not r.ok:
        live["done"] = True
        if r is not None: Ledger().settle(cid, 0)  # refused, so nothing ran; without an answer the money stays counted
        raise RuntimeError("OpenAI refused the call: " + (r.text[:300] if r is not None else "no answer"))
    live["openai_id"] = (r.headers.get("Location") or "").rstrip("/").split("/")[-1] or None
    if not live["openai_id"]: print("warning: no call id, so only the page can hang up", flush=True)
    live["call"].keep(live["openai_id"])
    threading.Thread(target=watch, args=(cid,), daemon=True).start()
    return dict(id=cid, sdp=r.text, max_seconds=C["max_minutes"] * 60, model=session["model"], company=company, opening="Sag jetzt genau diesen Text und sonst nichts: " + opening(company, scenario))


def watch(cid):
    """Hangs up from here when time or money runs out or the page disappears, even if the browser is frozen."""
    live = LIVE[cid]
    while not live["done"]:
        time.sleep(1)
        late, lost, dear = time.time() - live["began"] > C["max_minutes"] * 60, time.time() - live["seen"] > C["lost_after_seconds"], live["usd"] >= C["cut_off_usd"][live["call"].mode]
        if late or lost or dear: print(cid, "cut off:", "time" if late else "page gone" if lost else "money", flush=True); end_call(cid)


def end_call(cid, folder=None, then=None):
    with LOCK:
        live = LIVE[cid]
        if live["done"]: return load((folder or calls.FOLDER) / cid / "call.json")
        live["done"] = True
        minutes = (time.time() - live["began"]) / 60
        usd = live["usd"] + minutes * C["transcriber"]["usd_per_minute"]
        record = live["call"].finish(minutes, usd, folder)
    over = hang_up(live["openai_id"]) if live["openai_id"] else False
    if over and live["answers"]: Ledger().settle(cid, usd)  # otherwise the full reserved amount stays counted
    SYNC["state"] = "writing the summary, then running"
    threading.Thread(target=then or describe, args=() if then else (cid,), daemon=True).start()
    return record


SYNC = dict(state="not run yet", at=None)
_sync = threading.Lock()


HOLD = "on hold, will be written later"
def on_hold(): return (DATA / "hold-sheet").exists()


def describe(cid):
    """After the call: a written summary, then the sheet. If the summary fails, the plain one goes into the sheet."""
    try: summary.add(cid, LOCK, live_notes=C["notes_during_call"][C["script"]])
    except Exception as e: print("summary failed:", type(e).__name__, e, flush=True)
    update_sheet()


def update_sheet():
    """Asks n8n to update the sheet. If the workflow isn't switched on in the running n8n, it is run once from the command line."""
    if on_hold():  # for example while n8n is being restarted: wait, then write everything at once
        if SYNC["state"] == HOLD: return  # someone is waiting already
        SYNC["state"] = HOLD
        while on_hold(): time.sleep(2)
    with _sync:
        SYNC.update(state="running", at=dt.datetime.now().isoformat(timespec="seconds"))
        try:
            if requests.post("http://127.0.0.1:5678/webhook/outreach-sync", json={}, headers={"X-Outreach": "call-page"}, timeout=120).ok:
                SYNC["state"] = "sheet updated"; return
        except requests.ConnectionError: SYNC["state"] = "FAILED, n8n is not running"; return
        except requests.Timeout: SYNC["state"] = "FAILED, n8n took too long"; return
        e = dict(os.environ, N8N_USER_FOLDER=str(ROOT / ".n8n-data"), N8N_RUNNERS_BROKER_PORT="5699", N8N_DIAGNOSTICS_ENABLED="false")
        p = subprocess.run([str(ROOT / ".n8n-app/node_modules/.bin/n8n"), "execute", "--id=outreachSync1"], env=e, cwd=ROOT, capture_output=True, text=True, timeout=180)
        (DATA / "sync.log").write_text(p.stdout[-20000:] + p.stderr[-20000:])
        SYNC["state"] = "sheet updated" if p.returncode == 0 and "Execution was successful" in p.stdout else "FAILED, see data/outreach/sync.log"


def decide(tab, existing):
    """The rows n8n should write. `existing` is what the tab holds right now."""
    snapshot = snap.current(load(DATA / "snapshot.json", dict(companies=[])))
    gone = sheet.GONE[SETTINGS["approved_only"]]
    with LOCK:
        if tab == "calls": return sheet.call_rows([c for c in calls.saved() if c], existing)
        d = drafts.rows(snapshot)
        if tab == "outreach":
            changes = sheet.sync_outreach(d, existing, drafts.edited_problems, gone)
            decide.states = sheet.approvals(d, existing, changes)
            try: export.sequences(export.merged(existing, changes), [c["domain"] for c in snapshot["companies"]], sheet.GONE)
            except Exception as e: print("export failed:", type(e).__name__, e, flush=True)  # never stops the sheet update
            if SETTINGS["made_by_in_sheet"]: return changes
            return [c for c in ({k: v for k, v in x.items() if k != "made_by"} for x in changes) if set(c) - {"draft_id"}]  # the files say it, the tab doesn't
        if tab == "crm":
            who = load(DATA / "go_ahead_notes.json", {})  # who filled in go_ahead, when it wasn't Raman
            return sheet.crm_rows([c | dict(go_ahead_note=who.get(c["domain"], "")) for c in snapshot["companies"]], getattr(decide, "states", {}), calls.saved(), existing, gone=gone)
    raise ValueError("unknown tab")


def write_drafts(d):
    """n8n's form starts the draft engine here. It runs as a program of its own, so the call page stays usable, and only one at a time."""
    if not WRITING.acquire(blocking=False): raise ValueError("The draft engine is already running")
    try:
        run_id = f"run-{dt.datetime.now():%Y%m%d-%H%M%S}"; names, persona = str(d.get("companies") or "top10")[:2000], str(d.get("persona") or "")
        if names.startswith("-"): raise ValueError("Company names, please")
        writer.wanted(names, persona)  # a typing mistake is said at once, before anything costs money
        with open(DATA / "runs.log", "a") as log: subprocess.run(["/usr/bin/caffeinate", "-i", sys.executable, "-u", "-m", "outreach.writer", "--companies", names, "--persona", persona, "--id", run_id], cwd=ROOT, stdout=log, stderr=log, timeout=7200)
        r = load(writer.RUNS / run_id / "run.json", dict(state="failed", companies={})); cs = r["companies"].values()
        if r["state"] == "done" and d.get("fill_sheet") is True and any("passed" in c for c in cs):
            with LOCK: writer.adopt(run_id)
        return dict(run=run_id, state=r["state"], in_sheet=r["state"] == "done" and d.get("fill_sheet") is True, companies=len(cs), passed=sum(len(c.get("passed", [])) for c in cs), flagged=sum(len(c.get("flagged", [])) for c in cs), failed="; ".join(f"{c['company']}: {c['error']}" for c in cs if c.get("error")), usd=r.get("usd"))
    finally: WRITING.release()


WRITING = threading.Lock()


class H(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, kind="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)

    def _ours(self):
        """Other websites open in the same browser must not be able to start a call."""
        ok = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        return self.headers.get("Host") in ok and (self.headers.get("Origin") or "http://" + self.headers["Host"]).removeprefix("http://") in ok

    def do_GET(self):
        if not self._ours(): return self._send(403, dict(error="not allowed"))
        if self.path == "/": return self._send(200, (pathlib.Path(__file__).parent / "call.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/info": return self._send(200, dict(spent=Ledger().spent(), limit=SETTINGS["spend"]["limit_usd"], scenarios=[dict(key=k, label=v["label"], role=v["role"], note=v["note"]) for k, v in scenarios().items()], companies=[c | dict(blocked=calls.suppressed(c["domain"])) for c in companies()], models={k: v["name"] for k, v in C["models"].items()}, reserve=C["reserve_usd"], sync=SYNC | (dict(state=HOLD) if on_hold() else {})))
        if self.path.startswith("/call/record?id="):
            cid = self.path.split("=", 1)[1]
            return self._send(200, load(calls.FOLDER / cid / "call.json")) if cid in LIVE and LIVE[cid]["done"] else self._send(404, dict(error="unknown call"))
        self._send(404, dict(error="not found"))

    def do_POST(self):
        try:
            if not self._ours(): return self._send(403, dict(error="not allowed"))
            url, n = urlparse(self.path), int(self.headers.get("Content-Length") or 0)
            if n > 60_000_000: return self._send(413, dict(error="too large"))
            raw = self.rfile.read(n)
            if url.path in ("/call/audio", "/call/wav"):
                cid = parse_qs(url.query).get("id", [""])[0]
                if cid not in LIVE: return self._send(404, dict(error="unknown call"))
                if url.path == "/call/wav":
                    if not raw.startswith(b"RIFF"): return self._send(400, dict(error="not a wav file"))
                    return self._send(200, dict(ok=True, file=str(export.audio(calls.FOLDER / cid, raw).relative_to(ROOT))))
                f = calls.FOLDER / cid / "recording.webm"; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(raw)
                return self._send(200, dict(ok=True, bytes=n))
            if "json" not in self.headers.get("Content-Type", ""): return self._send(415, dict(error="send JSON"))
            d = json.loads(raw or b"{}")
            if url.path.startswith("/sheet/"): print(f"n8n sent {len(d.get('rows', []))} rows of {url.path[7:]}", flush=True)
            if url.path == "/sheet/inbound": return self._send(200, from_planner([r for r in d.get("rows", []) if r]))
            if url.path.startswith("/sheet/"): return self._send(200, decide(url.path.split("/")[2], [r for r in d.get("rows", []) if r]))
            if url.path == "/drafts/write": return self._send(200, write_drafts(d))
            if url.path == "/sync": threading.Thread(target=update_sheet, daemon=True).start(); return self._send(200, dict(ok=True))
            if url.path == "/call/start": return self._send(200, start_call(d.get("mode"), d.get("sdp") or "", d.get("domain"), d.get("scenario")))
            live = LIVE.get(d.get("id"))
            if not live: return self._send(404, dict(error="unknown call"))
            live["seen"] = time.time()
            if url.path == "/call/event" and live["done"] and d["kind"] == "said":  # the transcript can arrive after the hang-up
                with LOCK: changed = live["call"].late(d["who"], d["text"], d.get("order"))
                if changed: threading.Thread(target=describe, args=(d["id"],), daemon=True).start()
            if url.path == "/call/timing":
                marks = [m for m in d.get("marks", []) if len(m) == 3][:5000]
                save(calls.FOLDER / d["id"] / "timing.json", dict(report=timing.report(marks), marks=marks)); return self._send(200, dict(ok=True))
            if url.path == "/call/end": return self._send(200, (end_call(d["id"]) or {}) | dict(sheet_on_hold=on_hold()))
            if url.path == "/call/event" and not live["done"]:
                with LOCK:
                    if d["kind"] == "said": live["call"].said(d["who"], d["text"], d.get("order")); live["call"].keep(live["openai_id"])
                    elif d["kind"] == "usage": live["usd"] += cost(d["usage"], C["models"][live["call"].mode]); live["answers"] += 1
                    elif d["kind"] == "tool":
                        r = live["call"].tool(d["name"], d.get("args") or {}, d.get("order"))
                        live["call"].keep(live["openai_id"])
                        if d["name"] == "finish_call" and r["ok"]: r = r | dict(goodbye="Sag jetzt genau diesen Text und sonst nichts: " + live["call"].goodbye())
                        print(d["name"], d.get("args"), "->", r, flush=True); return self._send(200, r)
            self._send(200, dict(ok=True, usd=round(live["usd"], 4), over=live["done"]))
        except SpendLimit as e: self._send(402, dict(error=str(e)))
        except (KeyError, ValueError) as e: self._send(400, dict(error=str(e)))
        except Exception as e: self._send(500, dict(error=type(e).__name__ + ": " + str(e)[:300]))

    def log_message(self, *a): pass


if __name__ == "__main__":
    for c, oid in calls.recover():
        print("finished a call that was open when the service stopped:", c.id, "hung up" if oid and hang_up(oid) else "NOT confirmed", flush=True)
    print(f"Outreach service on http://127.0.0.1:{PORT}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
