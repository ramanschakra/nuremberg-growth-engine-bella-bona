"""Build 2. No network, no cost: python -m pytest tests/test_outreach.py"""
import datetime as dt, json, pathlib, re, threading
import pytest
from outreach import calls, common, drafts, server, sheet, snapshot
T = dt.date(2026, 12, 29)  # a Tuesday
CO = common.SETTINGS["call"]["test_companies"][0]
STEP = {s["step"]: s for s in common.SETTINGS["sequence"]}
C = dict(domain="x.example", company="Example GmbH", short="Example", site="Nürnberg", contact="Eva Muster", contact_role="HR", contact_type="HR",
         facts=[dict(id="F1", kind="headcount", quote="Wir sind 180 Mitarbeitende in Nürnberg.", url="https://x.example/a", date=None)])


# ---------- calls ----------
def call(cid="c1"): return calls.Call(cid, "practice", CO, T)
def full_call(cid="c1", size="Bei uns sind achtzig Leute vor Ort."):
    c = call(cid)
    c.said("agent", "Guten Tag, ich bin eine KI-Assistentin von Bella&Bona."); c.said("prospect", size)
    c.tool("note_answer", dict(field="onsite_headcount", value="80")); c.said("prospect", "Das entscheidet Robin Test, die Büroleitung.")
    c.tool("note_answer", dict(field="decision_maker", value="Robin Test, Büroleitung")); return c
def book(c, answer="Ja, das passt.", date="2027-01-12", time="12:00", readback="Dienstag, den 12. Januar um 12 Uhr, darf ich das eintragen?"):
    r = c.tool("propose_tasting", dict(date=date, time=time)); c.said("agent", readback)
    if answer: c.said("prospect", answer)
    return c.tool("confirm_tasting", {}) if r["ok"] else r


def test_booking_after_clear_yes():
    c = full_call(); assert book(c)["ok"]; c.tool("finish_call", dict(reason="done")); r = c.record(3, 0.1)
    assert (r["outcome"], r["booked_slot"], r["qualified"], r["due_date"]) == ("tasting booked", "2027-01-12 12:00", "yes", "2027-01-11") and "SIMULATED" in r["status"]
@pytest.mark.parametrize("answer", ["Nein, das geht nicht.", "Vielleicht, ich muss erst fragen.", "Hm, was kostet das?", "", "Ja, aber lieber nicht an dem Tag."])
def test_no_booking_without_clear_yes(answer): c = full_call(); assert not book(c, answer)["ok"] and c.record(1, 0)["booked_slot"] == ""
def test_yes_before_the_slot_does_not_count():
    c = full_call(); c.said("prospect", "Ja, gern."); c.tool("propose_tasting", dict(date="2027-01-12", time="12:00")); assert not c.tool("confirm_tasting", {})["ok"]
def test_late_transcript_of_an_earlier_yes_does_not_count():
    c = call(); c.said("agent", "Passt es?", 0); c.tool("propose_tasting", dict(date="2027-01-12", time="12:00"), 2); c.said("prospect", "Ja", 1); assert not c.tool("confirm_tasting", {}, 4)["ok"]
def test_confirm_without_proposal(): c = call(); c.said("prospect", "ja"); assert not c.tool("confirm_tasting", {})["ok"]
@pytest.mark.parametrize("date,time", [("2027-01-09", "12:00"), ("2026-12-01", "12:00"), ("2026-12-30", "12:00"), ("2027-01-01", "12:00"), ("2027-01-06", "12:00"), ("2027-02-30", "12:00"), ("2027-01-12", "22:00"), ("2028-01-12", "12:00"), ("morgen", "mittags"), (None, None)])
def test_impossible_slots_refused(date, time): assert calls.check_slot(date, time, T)[0] is None
@pytest.mark.parametrize("name", ["canteen", "too_expensive"])
def test_both_objections_recorded_and_can_still_book(name):
    c = full_call(); c.said("prospect", "Wir haben schon eine Kantine. Und das ist mir zu teuer."); assert c.tool("note_answer", dict(field="objection", value=name))["ok"]
    assert book(c)["ok"] and name in c.record(1, 0)["objections"]
def test_objections_get_one_name():
    c = call(); c.said("prospect", "Wir haben schon eine Kantine. Und es ist zu teuer."); c.tool("note_answer", dict(field="objection", value="Kantine ist vorhanden")); c.tool("note_answer", dict(field="objection", value="Zu teuer")); r = c.record(1, 0)
    assert r["objections"] == "canteen, too_expensive" and "Kantine" in r["current_lunch"]
def test_missing_ai_disclosure_is_reported():
    assert full_call().record(1, 0)["said_it_is_an_ai"]; c = call(); c.said("agent", "Hallo, hier ist Marin."); assert "WARNING" in c.record(1, 0)["summary"]
def test_refusal_closes():
    c = full_call(); c.said("prospect", "Danke, aber wir haben kein Interesse."); c.tool("finish_call", dict(reason="done")); r = c.record(1, 0)
    assert r["outcome"] == "not interested" and r["status"].startswith("closed") and r["due_date"] == "" and r["qualified"].startswith("no")
def test_refusal_cancels_a_booking(): c = full_call(); book(c); c.said("prospect", "Moment, doch kein Interesse."); assert c.record(1, 0)["booked_slot"] == ""
@pytest.mark.parametrize("words", ["Rufen Sie mich bitte nicht mehr an.", "Bitte nicht mehr anrufen!", "Streichen Sie uns von Ihrer Liste.", "Kontaktieren Sie uns nicht wieder.", "Ich möchte keine weiteren Anrufe.", "Lassen Sie uns in Ruhe.", "Ich will nicht mehr angerufen werden.", "Melden Sie sich bitte nie wieder.", "Nehmen Sie uns aus dem Verteiler.", "Hören Sie auf, uns anzurufen."])
def test_do_not_call_even_if_the_model_misses_it(words):
    c = full_call(); book(c); c.said("prospect", words); assert not book(c)["ok"]; assert c.tool("finish_call", dict(reason="do_not_call"))["ok"]; r = c.record(1, 0)
    assert r["do_not_contact"] and r["outcome"] == "do not call again" and r["booked_slot"] == ""
@pytest.mark.parametrize("words", ["Nein danke, brauchen wir nicht.", "Das ist nichts für uns.", "Kein Bedarf.", "Das interessiert uns nicht."])
def test_refusal_phrases(words): c = call(); c.said("prospect", words); assert c.refused and not c.stop
def test_who_decides_is_asked_once_before_finishing():
    c = call(); book(c); assert not c.tool("finish_call", dict(reason="done"))["ok"] and c.tool("finish_call", dict(reason="done"))["ok"]
def test_ordinary_sentences_are_not_do_not_call():
    for t in ("Das muss ich mir in Ruhe überlegen.", "Nehmen Sie gern Kontakt mit mir auf.", "Ich schreibe Ihnen, wenn es nicht mehr passt.", "Freitags ist es hier in der Kantine ruhig.", "Das weiß ich nicht mehr genau.", "Wir melden uns nicht oft krank.", "Die Leute rufen meistens beim Lieferdienst an."): c = call(); c.said("prospect", t); assert not c.stop and not c.refused, t
    c = call(); c.said("prospect", "Ich kann Ihnen nicht sagen, wie viele es sind. Rufen Sie mich morgen an."); assert not c.stop and not c.refused
def test_do_not_call_survives_a_dropped_call(): c = call(); c.said("prospect", "Bitte nicht mehr anrufen."); r = c.record(1, 0); assert r["do_not_contact"] and r["outcome"] == "do not call again"
def test_dropped_call_is_incomplete(): r = full_call().record(1, 0); assert r["outcome"] == "incomplete" and r["qualified"].startswith("no")
def test_saving_twice_gives_one_record(tmp_path):
    c = full_call(); book(c); c.tool("finish_call", dict(reason="done")); a = c.finish(2, 0.1, tmp_path); c.booked = None; b = c.finish(9, 0.9, tmp_path)
    assert a["booked_slot"] == b["booked_slot"] and b["minutes"] == 2 and len(calls.saved(tmp_path)) == 1
    assert len(sheet.call_rows([a, b][:1], [])) == 1 and sheet.call_rows([a, a], sheet.call_rows([a], [])) == []
def test_invented_answers_refused():
    c = call(); c.said("prospect", "Das weiß ich nicht."); assert not c.tool("note_answer", dict(field="onsite_headcount", value="250"))["ok"] and not c.tool("note_answer", dict(field="decision_maker", value="Alex Fremd"))["ok"]
def test_made_up_free_text_refused():
    c = call(); c.said("prospect", "Vielen Dank, auf Wiederhören."); assert not c.tool("note_answer", dict(field="objection", value="Verabschiedet sich, denkt, Loop beendet"))["ok"] and not c.tool("note_answer", dict(field="current_lunch", value="bestellen bei Lieferdienst"))["ok"]
    c.said("prospect", "Die meisten bringen sich etwas mit."); assert c.tool("note_answer", dict(field="current_lunch", value="bringen sich etwas mit"))["ok"]
@pytest.mark.parametrize("words,ok", [("Ja, gerade passt es.", False), ("Vielen Dank, auf Wiederhören.", False), ("Wir haben schon einen Lieferanten.", True), ("Das ist mir zu viel Aufwand.", True)])
def test_only_doubts_count_as_objections(words, ok): c = call(); c.said("prospect", words); assert c.tool("note_answer", dict(field="objection", value=words))["ok"] == ok
def test_numbers_as_words(): assert [calls.in_words(n) for n in (80, 121, 1200, 65)] == ["achtzig", "hunderteinundzwanzig", "eintausendzweihundert", "fünfundsechzig"]
@pytest.mark.parametrize("words,n", [("etwa 120 Leute", 120), ("einhundertzwanzig", 120), ("hundertzwanzig", 120), ("zweihundert", 200), ("1.200 Leute", 1200)])
def test_headcount_heard(words, n): c = call(); c.said("prospect", words); assert c.tool("note_answer", dict(field="onsite_headcount", value=str(n)))["ok"]
def test_too_small_is_not_qualified():
    c = call(); c.said("prospect", "Wir sind 20. Robin Test entscheidet."); c.tool("note_answer", dict(field="onsite_headcount", value="20")); c.tool("note_answer", dict(field="decision_maker", value="Robin Test")); book(c); assert "only 20" in c.record(1, 0)["qualified"]
def test_suppressed_company_cannot_be_called(tmp_path, monkeypatch):
    c = call(); c.said("prospect", "Rufen Sie nicht mehr an."); c.finish(1, 0, tmp_path); monkeypatch.setattr(calls, "FOLDER", tmp_path)
    monkeypatch.setattr(server.requests, "post", lambda *a, **k: pytest.fail("must not reach OpenAI"))
    with pytest.raises(ValueError, match="not to be called"): server.start_call("practice", "v=0\r\n", CO["domain"])
def test_only_invented_companies_can_be_called():
    assert all(c["domain"].endswith(".example") and "TEST" in c["name"] for c in common.SETTINGS["call"]["test_companies"])
    with pytest.raises(ValueError): server.start_call("practice", "v=0\r\n", "bechtle.com")


# ---------- after the Codex review ----------
@pytest.mark.parametrize("readback", ["Mittwoch, den 13. Januar um 12 Uhr, passt das?", "Dienstag, den 12. Januar um 13 Uhr, passt das?", "Dann trage ich das ein, ja?"])
def test_wrong_readback_is_not_booked(readback): assert not book(full_call(), readback=readback)["ok"]
@pytest.mark.parametrize("readback", ["Dienstag, der zwölfte Januar um zwölf Uhr?", "Am zwölften Januar um zwölf, richtig?", "Am 12.01. um 12:00 Uhr?"])
def test_readback_in_words_counts(readback): assert book(full_call(), readback=readback)["ok"]
def test_ordinals(): assert [calls.dates_in(f"am {w} Januar") for w in ("ersten", "dritten", "einundzwanzigsten", "dreißigsten")] == [{(1, 1)}, {(3, 1)}, {(21, 1)}, {(30, 1)}]
@pytest.mark.parametrize("answer", ["Ja, um 13 Uhr.", "Gern am 14. Januar.", "Ja, um eins."])
def test_counteroffer_is_not_a_yes(answer): assert not book(full_call(), answer)["ok"]
@pytest.mark.parametrize("answer", ["Das können Sie so eintragen.", "Kein Problem, passt.", "Ja, 12 Uhr passt."])
def test_natural_yes(answer): assert book(full_call(), answer)["ok"]
def test_unrelated_yes_after_a_refusal_books_nothing(): c = full_call(); c.said("prospect", "Kein Interesse."); assert not book(c, "Ja, tschüss.")["ok"] and c.record(1, 0)["outcome"] == "not interested"
def test_changed_mind_after_a_refusal_can_book(): c = full_call(); c.said("prospect", "Kein Interesse."); c.said("prospect", "Gut, ein Probeessen können wir machen."); assert book(c)["ok"]
def test_not_before_ten_is_not_do_not_call(): c = call(); c.said("prospect", "Rufen Sie bitte nicht mehr vor zehn Uhr an."); assert not c.stop
def test_do_not_call_needs_a_no(): c = call(); c.said("prospect", "Ja, gern."); assert not c.tool("finish_call", dict(reason="do_not_call"))["ok"] and not c.stop
def test_call_back_needs_evidence(): c = call(); c.said("prospect", "Ja, gern."); assert not c.tool("finish_call", dict(reason="call_back"))["ok"]; c.said("prospect", "Rufen Sie morgen an."); c.said("agent", "Gern, ich melde mich morgen. Wer entscheidet bei Ihnen über das Mittagessen?"); assert c.tool("finish_call", dict(reason="call_back"))["ok"]
def test_clock_time_is_not_a_headcount(): c = call(); c.said("prospect", "Wir essen um 12 Uhr."); assert not c.tool("note_answer", dict(field="onsite_headcount", value="12"))["ok"]
def test_half_invented_decision_maker_refused(): c = call(); c.said("prospect", "Das macht Robin Test."); assert not c.tool("note_answer", dict(field="decision_maker", value="Robin Test, Geschäftsführung"))["ok"]
def test_late_opt_out_still_counts(tmp_path):
    c = full_call(); book(c); c.finish(1, 0, tmp_path); assert c.late("prospect", "Rufen Sie uns nicht mehr an.", 99, tmp_path); r = calls.saved(tmp_path)[0]
    assert r["do_not_contact"] and r["booked_slot"] == "" and sheet.call_rows([r], [dict(call_id="c1", outcome="tasting booked")])[0]["outcome"] == "do not call again"
def test_restart_keeps_a_refusal(tmp_path):
    c = call(); c.said("prospect", "Bitte nicht mehr anrufen."); c.keep("rtc_1", tmp_path); assert calls.suppressed(CO["domain"], tmp_path)
    (_, oid), = calls.recover(tmp_path); assert oid == "rtc_1" and calls.saved(tmp_path)[0]["do_not_contact"] and calls.recover(tmp_path) == []
def live(monkeypatch, tmp_path, hung_up, usd=0.05):
    l = common.Ledger(tmp_path / "s.json", 1.0); l.reserve("z", 0.3, "x"); monkeypatch.setattr(server, "Ledger", lambda: l); monkeypatch.setattr(server, "hang_up", lambda i: hung_up); monkeypatch.setattr(calls, "FOLDER", tmp_path); monkeypatch.setattr(server, "describe", lambda cid: None)
    server.LIVE["z"] = dict(call=call("z"), began=server.time.time(), seen=server.time.time(), usd=usd, answers=1, done=False, openai_id="rtc_z"); return l
def test_failed_hang_up_keeps_the_money_counted(monkeypatch, tmp_path): l = live(monkeypatch, tmp_path, False); server.end_call("z", tmp_path); assert l.spent() == 0.3
def test_confirmed_hang_up_counts_real_cost(monkeypatch, tmp_path): l = live(monkeypatch, tmp_path, True); server.end_call("z", tmp_path); assert l.spent() == pytest.approx(0.05, abs=0.001)
def test_expensive_call_is_cut_off(monkeypatch, tmp_path): live(monkeypatch, tmp_path, True, usd=0.25); server.watch("z"); assert server.LIVE["z"]["done"] and (tmp_path / "z/call.json").exists()
def test_cut_off_leaves_room_in_the_reserve(): k = common.SETTINGS["call"]; assert all(k["cut_off_usd"][m] < k["reserve_usd"][m] for m in k["models"])
def test_failed_sheet_write_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "DATA", tmp_path); monkeypatch.setattr(server.requests, "post", lambda *a, **k: (_ for _ in ()).throw(server.requests.ConnectionError())); server.update_sheet(); assert server.SYNC["state"].startswith("FAILED")
def test_the_service_gets_every_row_of_a_tab():
    """A box that runs once may see only the first row through $input, so the rows are read by the box's name."""
    w = json.loads((pathlib.Path(common.ROOT) / "n8n/outreachSync1.json").read_text()); bodies = {n["name"][7:]: n["parameters"]["jsonBody"] for n in w["nodes"] if n["name"].startswith("Decide")}
    assert set(bodies) == {"Outreach", "CRM", "Calls"} and all(f"$('Read {t}').all()" in b and "$input" not in b for t, b in bodies.items())
def test_webhook_checks_who_is_calling():
    w = json.loads((pathlib.Path(common.ROOT) / "n8n/outreachSync1.json").read_text()); hook = next(n for n in w["nodes"] if n["type"].endswith("webhook"))
    assert hook["parameters"]["options"]["allowedOrigins"] == "http://127.0.0.1:8770" and [x["node"] for x in w["connections"][hook["name"]]["main"][0]] == ["From the call page?"]


# ---------- money ----------
def test_limit_holds_before_the_request(tmp_path):
    l = common.Ledger(tmp_path / "s.json", 1.0); l.reserve("a", 0.9, "x")
    with pytest.raises(common.SpendLimit): l.reserve("b", 0.2, "x")
    l.settle("a", 0.1); l.reserve("b", 0.2, "x"); assert l.spent() == 0.3
def test_parallel_calls_cannot_pass_the_limit(tmp_path):
    l = common.Ledger(tmp_path / "s.json", 1.0); ok = []
    def go(i):
        try: l.reserve(str(i), 0.3, "x"); ok.append(i)
        except common.SpendLimit: pass
    ts = [threading.Thread(target=go, args=(i,)) for i in range(12)]; [t.start() for t in ts]; [t.join() for t in ts]; assert len(ok) == 3
def test_voice_cost_uses_cached_prices():
    m = common.SETTINGS["call"]["models"]["final"]; u = dict(input_token_details=dict(audio_tokens=1000, text_tokens=1000, cached_tokens_details=dict(audio_tokens=1000, text_tokens=0)), output_token_details=dict(audio_tokens=1000, text_tokens=0))
    assert server.cost(u, m) == pytest.approx((1000 * .4 + 1000 * 4 + 1000 * 64) / 1e6)
def test_reserve_covers_a_full_call():
    k = common.SETTINGS["call"]  # the agent talks two thirds of the time and 25% of a long history is billed uncached
    for mode, m in k["models"].items(): assert k["max_minutes"] * (0.67 * 1200 * m["audio_out"] + 600 * m["audio_in"]) / 1e6 < k["reserve_usd"][mode]


# ---------- drafts ----------
def piece(kind, ref, de, en="text", p=False): return dict(kind=kind, ref=ref, de=de, en=en, new_paragraph=p)
def msg(*pieces, step=1): return dict(step=step, subject_de="Mittagessen in Nürnberg", subject_en="Lunch in Nuremberg", pieces=list(pieces))
FACT, ASK = piece("company_fact", "F1", "in Nürnberg arbeiten 180 Mitarbeitende.", "180 people work in Nuremberg."), piece("question", "", "Wie läuft das Mittagessen heute?")
def test_good_draft_passes(): assert drafts.check(C, msg(FACT, ASK, piece("product", "choice", "Jede Person wählt selbst aus rund 25 Gerichten.")), STEP[1]) == []
@pytest.mark.parametrize("bad", [
    piece("company_fact", "F9", "Sie haben 180 Mitarbeitende."), piece("company_fact", "F1", "Sie haben 200 Mitarbeitende."), piece("company_fact", "F1", "Sie ziehen bald um."),
    piece("other", "", "Example wächst schnell."), piece("other", "", "Ihre Mitarbeitenden sind hungrig."), piece("product", "gift", "Wir schenken Ihnen etwas."), piece("question", "", "Das ist keine Frage."),
    piece("product", "price", "Ein Gericht kostet 6,50 Euro."), piece("product", "price", "Sie bekommen 10 Prozent Rabatt."), piece("product", "subsidy", "Das ist steuerfrei."), piece("product", "launch", "Wir starten im März."), piece("product", "launch", "Wir starten bald."),
    piece("product", "fresh", "Wir liefern garantiert pünktlich."), piece("product", "what", "Unsere Kunden lieben es."), piece("other", "", "Guten Tag Frau Muster."), piece("other", "", "Da Sie keine Kantine haben, schreibe ich."), piece("question", "", "Wie geht das ohne eigene Kantine?"),
    piece("other", "", "Kurz dazu.", "You have no canteen.")])
def test_forbidden_statements_refused(bad): assert drafts.check(C, msg(FACT, ASK, bad), STEP[1])
@pytest.mark.parametrize("de,en", [("Bella&Bona entscheidet, ob und wie viel es dazugibt.", "x"), ("Das Unternehmen entscheidet, ob es dazugibt.", "x"), ("Wir bezuschussen das Essen.", "x"), ("Ihr Unternehmen entscheidet.", "We decide how much to add.")])
def test_who_pays_the_subsidy_must_be_clear(de, en): assert any("pays" in x for x in drafts.check(C, msg(FACT, ASK, piece("product", "subsidy", de, en)), STEP[1]))
def test_contribute_is_not_a_tax_claim(): assert drafts.check(C, msg(FACT, ASK, piece("product", "subsidy", "Ihr Unternehmen entscheidet, ob und wie viel es beisteuert.", "Your company decides whether to contribute.")), STEP[1]) == []
def test_linkedin_note_must_not_pitch(): assert drafts.check(C, msg(FACT, piece("product", "tasting", "Wir bieten ein Probeessen an."), step=2), STEP[2])
def test_message_without_company_fact_refused(): assert "no company fact, so it could go to anyone" in drafts.check(C, msg(ASK), STEP[1])
def test_recruiter_is_asked_who_decides(): assert any("who looks after" in x for x in drafts.check(C | dict(contact_type="Recruiting"), msg(FACT, ASK), STEP[1]))
def test_estimated_size_never_reaches_a_message():
    row = dict(headcount_basis="estimated, worst case 63", onsite_headcount="63", signal_links="", town="Nürnberg"); co = dict(evidence=[dict(field="headcount_local", quote="63 Leute in Nürnberg", url="u", date="2026-12-01"), dict(field="canteen", quote="Eigene Kantine", url="u", date=None), dict(field="office_change", quote="Umzug geplant", url="u", date=None)], ads=[])
    assert snapshot.facts(row, co, {}, T, 540) == []; row["headcount_basis"] = "stated"; assert [f["kind"] for f in snapshot.facts(row, co, {}, T, 540)] == ["headcount"]


# ---------- the sheet ----------
LONG = "Guten Tag Eva Muster, wie läuft das Mittagessen heute bei Ihnen?"
def D(text="Hallo", id_="x.example#1", problems=()): return dict(draft_id=id_, company="Example", contact="Eva Muster, HR", step=1, channel="email", day=1, subject_german="S", german=text, subject_english="S", english="Hi", sources="q | u", problems=list(problems), flags=[])
def sync(d, rows, state, recheck=lambda t: []):
    """What n8n does: write the returned cells into the tab."""
    out, state = sheet.outreach_rows(d, list(rows.values()), state, recheck)
    for r in out: rows.setdefault(r["draft_id"], {}).update(r)
    return out, state
def test_rerun_writes_nothing(): rows = {}; _, s = sync([D()], rows, {}); assert rows["x.example#1"]["permission"] == "none" and sync([D()], rows, s)[0] == []
def test_approval_survives_new_drafts():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["approval"] = "Approve"; _, s = sync([D()], rows, s); assert r["state"] == sheet.APPROVED
    out, s = sync([D("ganz neu")], rows, s); assert out == [] and r["german"] == "Hallo" and r["approval"] == "Approve"
def test_edit_after_approval_goes_back_to_review():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["approval"] = "approve"; _, s = sync([D()], rows, s); r["german"] = "Hallo, geändert"; _, s = sync([D()], rows, s)
    assert r["approval"] == r["state"] == "to review" and r["german"] == "Hallo, geändert"; assert sync([D()], rows, s)[0] == []
    r["approval"] = "approve"; sync([D()], rows, s); assert r["state"] == sheet.APPROVED
def test_own_edit_is_never_overwritten(): rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["german"] = "Meine Fassung"; sync([D("neu")], rows, s); assert r["german"] == "Meine Fassung"
def test_untouched_draft_is_refreshed(): rows = {}; _, s = sync([D()], rows, {}); sync([D("neu")], rows, s); assert rows["x.example#1"]["german"] == "neu"
def test_own_text_is_checked_too():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r.update(german=LONG + " Mit 10% Rabatt", english=LONG, approval="approve"); sync([D()], rows, s, drafts.edited_problems); assert r["state"] == "blocked by checks"
@pytest.mark.parametrize("cells", [dict(english=""), dict(german=" "), dict(english="Hello, we give you a 10% discount on every single lunch."), dict(subject_english="Your discount")])
def test_own_text_is_checked_in_both_languages(cells): assert drafts.edited_problems(dict(german=LONG, english=LONG, subject_german="S", subject_english="S") | cells) and not drafts.edited_problems(dict(german=LONG, english=LONG, subject_german="S", subject_english="S"))
def test_english_edit_after_approval_goes_back_to_review():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["approval"] = "approve"; _, s = sync([D()], rows, s); r["english"] = "Hi, changed"; sync([D()], rows, s); assert r["state"] == "to review"
def test_words_moved_between_cells_count_as_an_edit(): assert sheet.print_of(dict(subject_german="a b", german="c")) != sheet.print_of(dict(subject_german="a", german="b c"))
def test_failed_reset_does_not_become_an_approval():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["approval"] = "approve"; _, s = sync([D()], rows, s); r["german"] = "Geändert"
    _, s = sheet.outreach_rows([D()], list(rows.values()), s); out, s = sheet.outreach_rows([D()], list(rows.values()), s)  # the first answer never reached the sheet
    assert out[0]["state"] == "to review"
def test_failed_refresh_is_not_taken_for_an_edit():
    rows = {}; _, s = sync([D()], rows, {}); _, s = sheet.outreach_rows([D("neu")], list(rows.values()), s); sync([D("neu")], rows, s); assert rows["x.example#1"]["german"] == "neu"
def test_stale_read_does_not_write_a_row_again():
    _, s = sheet.outreach_rows([D()], [], {}); assert sheet.outreach_rows([D()], [], s)[0] == [] and sheet.outreach_rows([D()], [], s, clock=lambda: s["x.example#1"]["added"] + 999)[0]
def test_refused_draft_cannot_be_approved(): rows = {}; _, s = sync([D(problems=["x"])], rows, {}); rows["x.example#1"]["approval"] = "approve"; sync([D(problems=["x"])], rows, s); assert rows["x.example#1"]["state"] == "blocked by checks"
def test_reject_and_change(): 
    for word, st in (("reject", "rejected"), ("change", "change requested")): rows = {}; _, s = sync([D()], rows, {}); rows["x.example#1"]["approval"] = word; sync([D()], rows, s); assert rows["x.example#1"]["state"] == st
def test_replaced_company_is_marked_not_deleted(): rows = {}; _, s = sync([D()], rows, {}); sync([D(id_="y.example#1")], rows, s); assert rows["x.example#1"]["state"] == "no longer in the top ten" and rows["x.example#1"]["german"] == "Hallo"
def test_company_that_loses_approval_keeps_the_text_but_not_the_approval():
    rows = {}; _, s = sync([D()], rows, {}); r = rows["x.example#1"]; r["approval"] = "approve"; _, s = sync([D()], rows, s); r["my_notes"] = "meins"
    out, s = sheet.outreach_rows([], list(rows.values()), s, gone=sheet.GONE[1]); assert out == [dict(draft_id="x.example#1", state="no longer approved for outreach")]
    r.update(out[0]); assert r["german"] == "Hallo" and r["my_notes"] == "meins" and sheet.outreach_rows([], [r], s)[0] == [] and sheet.approvals([D()], [r], []) == {"x.example": [sheet.GONE[1]]}
    _, s = sync([D()], rows, s); assert r["state"] == "to review" and r["checks"] == sheet.BACK; r["approval"] = "approve"; sync([D()], rows, s); assert r["state"] == sheet.APPROVED  # back on the list: ask again
def test_crm_says_no_longer_approved(): rows = sheet.crm_rows([C], {}, [], [], T); assert sheet.crm_rows([], {}, [], rows, T, gone=sheet.GONE[1])[0]["status"] == "no longer approved for outreach"
COLS = "rank,status,group,company,website,town,onsite_headcount,headcount_basis,canteen,decision_maker,decision_maker_type,decision_maker_source,signal_links,notes,ready_for_outreach".split(",")
def approved(tmp_path, monkeypatch, *rows, on=True):
    """A made-up approved file and run file."""
    import csv
    with open(tmp_path / "a.csv", "w", encoding="utf-8-sig", newline="") as f: w = csv.DictWriter(f, COLS); w.writeheader(); [w.writerow(dict.fromkeys(COLS, "") | dict(rank=i + 1, status="lead", company=n, website=f"https://{n}.example", town="Nürnberg", decision_maker="Eva Muster, HR", ready_for_outreach=ok)) for i, (n, ok) in enumerate(rows)]
    (tmp_path / "run.json").write_text(json.dumps(dict(companies=[dict(name=n, evidence=[dict(field="benefit", quote=f"Obst bei {n}", url="u", date=None)]) for n, _ in rows])))
    monkeypatch.setitem(snapshot.SETTINGS, "approved", dict(csv=str(tmp_path / "a.csv"), run=str(tmp_path / "run.json"))); monkeypatch.setitem(snapshot.SETTINGS, "approved_only", on); monkeypatch.setattr(snapshot, "FILE", tmp_path / "snapshot.json")
def test_only_approved_companies_and_never_filled_up(tmp_path, monkeypatch):
    approved(tmp_path, monkeypatch, ("a", "yes"), ("b", "no"), ("c", ""), ("d", "Yes")); s = snapshot.build(T); assert [c["domain"] for c in s["companies"]] == ["a.example", "d.example"] and s["companies"][0]["facts"][0]["quote"] == "Obst bei a"
@pytest.mark.parametrize("missing", [True, False])
def test_missing_or_empty_approved_file_changes_nothing(tmp_path, monkeypatch, missing):
    approved(tmp_path, monkeypatch, ("a", "no")); old = dict(frozen=False, companies=[dict(domain="x.example")]); common.save(snapshot.FILE, old)
    if missing: (tmp_path / "a.csv").unlink()
    with pytest.raises(SystemExit, match="is missing|has no company"): snapshot.main(["--refresh"])
    assert common.load(snapshot.FILE) == old and snapshot.current(old) == old
def test_company_leaving_the_file_leaves_the_sync(tmp_path, monkeypatch):
    s = dict(companies=[dict(domain="a.example"), dict(domain="b.example")]); approved(tmp_path, monkeypatch, ("a", "yes"), ("b", "no")); assert [c["domain"] for c in snapshot.current(s)["companies"]] == ["a.example"]
    monkeypatch.setitem(snapshot.SETTINGS, "approved_only", False); assert snapshot.current(s) == s
def test_approved_only_is_off_for_now(): assert common.SETTINGS["approved_only"] is False
def test_hold_waits_and_then_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path); monkeypatch.setitem(server.SYNC, "state", "x"); (tmp_path / "hold-sheet").touch(); sent = []
    monkeypatch.setattr(server.time, "sleep", lambda s: (sent or (tmp_path / "hold-sheet").unlink())); monkeypatch.setattr(server.requests, "post", lambda *a, **k: sent.append(1) or type("R", (), dict(ok=True)))
    server.update_sheet(); assert sent == [1] and server.SYNC["state"] == "sheet updated"
def test_lost_state_file_protects_the_sheet(): rows = {}; sync([D()], rows, {}); out, _ = sync([D("neu")], rows, {}); assert rows["x.example#1"]["german"] == "Hallo"
def test_crm_after_call_and_rerun():
    c = full_call(); book(c); c.tool("finish_call", dict(reason="done")); r = c.record(2, 0.1); rows = sheet.crm_rows([C], {}, [r], [], T); test = next(x for x in rows if x["domain"] == CO["domain"])
    assert test["status"] == "tasting booked (SIMULATED)" and test["due_date"] == "2027-01-11" and test["qualified"] == "yes" and test["simulated"] == "SIMULATED"
    assert sheet.crm_rows([C], {}, [r], rows, T) == [] and sheet.crm_rows([C], {}, [r], rows, T + dt.timedelta(5)) == []
def test_replaced_company_leaves_the_crm_list():
    rows = sheet.crm_rows([C], {}, [], [], T); assert sheet.crm_rows([], {}, [], rows, T)[0]["status"] == "no longer in the top ten"
def test_do_not_contact_outlives_later_calls():
    a = call("a"); a.said("prospect", "Nicht mehr anrufen."); b = full_call("b"); book(b); ra, rb = a.record(1, 0), b.record(1, 0) | dict(started="2099"); row = sheet.crm_rows([], {}, [ra, rb], [], T)[0]; assert row["do_not_contact"] == "yes" and row["status"].startswith("do not contact")


# ---------- nothing can be sent ----------
def test_no_way_to_contact_anyone():
    root = pathlib.Path(common.ROOT)
    code = "\n".join(p.read_text() for p in [*(root / "outreach").glob("*.py"), root / "outreach/call.html"]).lower()
    assert not re.search(r"smtplib|sendmail|mailto:|twilio|tel:|sip:|calendar\.google|linkedin\.com|gmail", code)
    assert {re.match(r"https?://[^/\"'}]+", u).group(0) for u in re.findall(r"https?://[^\s\"'`<>)]+", code) if re.match(r"https?://[a-z0-9]", u)} <= {"https://api.openai.com", "http://127.0.0.1:5678", "https://www.arbeitsagentur.de", "http://127.0.0.1:{port"}
    for f in ("outreachTabs1.json", "outreachSync1.json"):
        assert {n["type"].split(".")[-1] for n in json.loads((root / "n8n" / f).read_text())["nodes"]} <= {"manualTrigger", "webhook", "googleSheets", "httpRequest", "if"}
        assert all(n["parameters"]["url"].startswith("http://127.0.0.1:8770/sheet/") for n in json.loads((root / "n8n" / f).read_text())["nodes"] if n["type"].endswith("httpRequest"))


# ---------- from Raman's practice call on 29 December, 17:48 ----------
SAID = [("agent", "Guten Tag, Kim Beispiel. Ich bin eine KI-Assistentin von Bella&Bona. Passt es gerade?"), ("prospect", "Ja."), ("agent", "Erste Frage: Wie viele Personen sind an einem normalen Tag bei Ihnen vor Ort?"),
        ("prospect", "Ich weiß es nicht, aber ich denke, wir brauchen deine Hilfe nicht jetzt."), ("agent", "Ah, verstanden."),
        ("prospect", "Grundsätzlich sagen habe ich jetzt, keine Ahnung, wir haben eine neue Zulieferer, wir haben mit einem neuen Zulieferer Arbeit angefangen jetzt und ich möchte sehen, wie es geht. Und dann nachdem, dass wir können vielleicht in ein oder zwei Monaten wieder sprechen."),
        ("agent", "Wann würde es Ihnen besser passen, ungefähr in zwei Monaten oder eher später?"), ("prospect", "Wirklich erst später. Vielleicht in drei Monaten. Du kannst mir nochmal schreiben oder rufen."), ("prospect", "Wir werden sehen.")]
def kim(upto=99):
    c = call()
    for who, text in SAID[:upto]: c.said(who, text)
    return c
def kim_done(): c = kim(); c.tool("finish_call", dict(reason="call_back")); c.tool("finish_call", dict(reason="call_back")); return c.record(2.6, 0.06)

def test_supplier_and_reason_for_waiting_are_recorded(): r = kim_done(); assert "neuen Zulieferer" in r["current_lunch"] and "möchte sehen, wie es geht" in r["waiting_because"] and "nicht jetzt" in r["summary"]
def test_call_back_date_comes_from_what_was_said(): r = kim_done(); assert r["due_date"] == "2027-03-30" and "30 March 2027" in r["follow_up"] and "in drei Monaten" in r["follow_up"]  # the 29th is Easter Monday
@pytest.mark.parametrize("text,day", [("Rufen Sie nächste Woche an.", "2027-01-05"), ("Am 12. Januar vielleicht.", "2027-01-12"), ("In ein bis zwei Wochen.", "2027-01-12"), ("Im März wieder.", "2027-03-01"), ("Morgen.", "2026-12-30"), ("In drei Tagen.", "2027-01-04"),
                                      ("Guten Morgen.", None), ("Irgendwann später.", None), ("Bitte nicht in drei Monaten.", None), ("Wir haben vor zwei Monaten gewechselt.", None)])
def test_call_back_days(text, day): assert calls.callback_day([dict(who="prospect", text=text)], T)[0] == (dt.date.fromisoformat(day) if day else None)
def test_no_time_named_is_said_openly(): c = call(); c.said("prospect", "Gerade schlecht, ein andermal."); c.asked_who = True; c.tool("finish_call", dict(reason="call_back")); r = c.record(1, 0); assert "No time was named" in r["follow_up"] and r["due_date"] == "2027-01-05"  # 1 January is a holiday
def test_easter_and_bavarian_holidays(): assert all(calls.holiday(dt.date.fromisoformat(d)) for d in ("2027-03-26", "2027-03-29", "2027-05-06", "2027-05-17", "2027-05-27", "2027-01-06", "2028-04-17")) and not calls.holiday(dt.date(2027, 3, 30))
def test_way_of_contact_only_as_said():
    r = kim_done(); assert r["contact_by"] == dict(way="message or phone", said="Du kannst mir nochmal schreiben oder rufen.") and "by message or phone" in r["follow_up"]
    assert calls.contact_by([dict(who="prospect", text="Sie können mir gern nicht mehr schreiben.")]) == ("", "") and calls.contact_by([dict(who="agent", text="Darf ich Ihnen gern schreiben?")]) == ("", "")
def test_not_now_is_accepted_and_is_no_refusal():
    c = kim(4); assert c.tool("note_answer", dict(field="objection", value="kein_interesse"))["ok"] and c.tool("note_answer", dict(field="not_now", value="nicht jetzt"))["ok"]
    assert not c.refused and "objection" not in c.fields and not kim(2).tool("note_answer", dict(field="not_now", value="nicht jetzt"))["ok"]
def test_a_refused_note_asks_for_no_second_try(): assert "Do not try again" in kim(2).tool("note_answer", dict(field="onsite_headcount", value="80"))["reason"]
def test_call_back_repeats_the_time_and_asks_who_decides_once():
    c = kim(); r = c.tool("finish_call", dict(reason="call_back")); assert not r["ok"] and "drei Monaten" in r["reason"] and "who decides" in r["reason"] and c.tool("finish_call", dict(reason="call_back"))["ok"]
    c = kim(); c.said("agent", "Gern, ich melde mich in drei Monaten. Wer entscheidet bei Ihnen darüber?"); assert c.tool("finish_call", dict(reason="call_back"))["ok"]
@pytest.mark.parametrize("bye", ["Ich muss jetzt los, tschüss.", "Bin in einer Besprechung, rufen Sie in drei Monaten an."])
def test_call_back_does_not_hold_up_someone_who_wants_to_go(bye): c = kim(); c.said("prospect", bye); assert c.tool("finish_call", dict(reason="call_back"))["ok"]
def test_every_tool_call_is_saved_with_time_and_answer(tmp_path):
    c = kim(4); c.tool("note_answer", dict(field="onsite_headcount", value="80")); c.keep(folder=tmp_path); n = common.load(tmp_path / "c1/progress.json")["notes"][0]
    assert dt.datetime.fromisoformat(n["at"]) and n["values"]["value"] == "80" and n["answer"]["ok"] is False and c.finish(1, 0, tmp_path)["notes"] == [n]
def test_no_talk_of_test_runs_or_notes_in_the_instructions(): t = server.instructions(CO, T); assert "Testgespräch" not in t and "Von dir aus kein Wort über Werkzeuge oder einen Testlauf" in t and "note_answer" not in t and "{" not in t
def test_the_first_script_can_be_switched_back(monkeypatch):
    monkeypatch.setitem(server.C, "script", "first"); t = server.instructions(CO, T); assert "Wie viele" not in server.opening(CO) and server.opening(CO).startswith("Guten Tag") and "note_answer" in t and "{" not in t and len(server.tools()) == 4
    monkeypatch.setitem(server.C, "script", "natural"); assert [t["name"] for t in server.tools()] == ["propose_tasting", "confirm_tasting", "finish_call"] and server.opening(CO).startswith("Hallo Kim Beispiel, hier ist die KI-Assistentin von Bella&Bona. Sie hatten um einen Rückruf gebeten.")
def test_goodbye_says_only_what_was_agreed():
    c = kim(); [c.tool("finish_call", dict(reason="call_back")) for _ in "ab"]; assert c.goodbye() == "Dann melden wir uns Ende März. Bis dahin alles Gute!"
    c = full_call(); book(c); assert c.goodbye().startswith("Dann bis Dienstag, den 12. Januar, um 12 Uhr."); c.said("prospect", "Rufen Sie uns nicht mehr an."); assert "nicht mehr an" in c.goodbye()
    c = call(); c.said("prospect", "Das Thema hat sich erledigt."); assert c.refused and c.goodbye().startswith("Kein Problem")
def test_no_to_a_slot_with_a_later_date_is_not_a_refusal():
    c = call(); c.said("prospect", "Nein danke, schreiben Sie mir einfach in drei Monaten eine Mail."); assert not c.refused and c.tool("finish_call", dict(reason="call_back"))["reason"].startswith("not yet")
    c = call(); c.said("prospect", "Nein danke, wir haben vor drei Monaten gewechselt."); assert c.refused
def test_contact_who_decides_alone(): c = call(); c.said("prospect", "Das entscheide ich selbst."); assert c.tool("note_answer", dict(field="decision_maker", value="Kim Beispiel"))["ok"] and not c.tool("note_answer", dict(field="decision_maker", value="Robin Test"))["ok"]
def test_unexpected_objection_is_kept_in_their_words(): c = call(); c.said("prospect", "Schwierig, bei uns essen alle zu ganz anderen Zeiten."); assert c.tool("note_answer", dict(field="objection", value="scheduling_conflict"))["ok"] and "anderen Zeiten" in c.fields["objection"][0]
def test_yes_is_no_lunch_answer(): c = call(); c.said("prospect", "Ja, passt gerade."); assert not c.tool("note_answer", dict(field="current_lunch", value="Ja, passt gerade."))["ok"]
def test_notes_from_the_transcript_pass_the_same_rules(tmp_path):
    c = call(); c.said("agent", "Hallo, hier ist die KI-Assistentin."); c.said("prospect", "Wir sind achtzig Leute und haben eine Kantine. Robin Test entscheidet."); c.keep(folder=tmp_path); old = c.finish(1, 0, tmp_path)
    n = dict(onsite_headcount=dict(number=80, quote="Wir sind achtzig Leute"), current_lunch="haben eine Kantine", decision_maker=dict(name_and_role="Robin Test", quote="Robin Test entscheidet"), objections=[dict(kind="canteen", quote="haben eine Kantine"), dict(kind="too_expensive", quote="viel zu teuer")])
    r = summary.take_notes(common.load(tmp_path / "c1/progress.json"), old, lambda *_: n); assert (r["on_site_headcount"], r["decision_maker"], r["objections"]) == (80, "Robin Test", "canteen") and r["notes"][-1]["taken"] == "after the call"
    n["onsite_headcount"]["number"] = 500; assert summary.take_notes(common.load(tmp_path / "c1/progress.json"), old, lambda *_: n)["on_site_headcount"] == "unknown"
def test_late_refusal_survives_note_taking(tmp_path):
    c = kim(); c.keep(folder=tmp_path); c.finish(1, 0, tmp_path); c.late("prospect", "Rufen Sie uns nicht mehr an.", 99, tmp_path)
    empty = dict(onsite_headcount=dict(number=0, quote=""), current_lunch="", decision_maker=dict(name_and_role="", quote=""), objections=[]); r = summary.take_notes(common.load(tmp_path / "c1/progress.json"), calls.saved(tmp_path)[0], lambda *_: empty); assert r["do_not_contact"]
def test_waiting_time_is_split_into_parts():
    from outreach import timing
    m = [[1000, "mic on", ""], [2000, "mic off", ""], [3000, "input_audio_buffer.speech_stopped", ""], [3010, "response.created", ""], [3900, "response.created", ""], [4200, "output_audio_buffer.started", ""], [4500, "ai on", ""]]
    r = timing.report(m); assert r["median"] == 2.5 and list(timing.turns(m)[0]["parts"].values()) == [1000, 900, 300, 300] and timing.report([])["answers"] == 0


# ---------- the written summary ----------
from outreach import summary
FULL = "wir haben mit einem neuen Zulieferer Arbeit angefangen jetzt und ich möchte sehen, wie es geht."
GOOD = dict(why=dict(text="The prospect first wants to see how the new supplier works out.", quote="ich möchte sehen, wie es geht"), interest=dict(level="later", quote="vielleicht in ein oder zwei Monaten wieder sprechen"),
            lunch_hint=dict(text="new supplier just started, probably for lunch", quote=FULL), situation=[], objections=[],
            topics=dict(onsite_headcount=dict(state="asked, but didn't know", question_quote="Wie viele Personen sind an einem normalen Tag bei Ihnen vor Ort?", answer_quote="Ich weiß es nicht"), current_lunch=dict(state="never asked", question_quote="", answer_quote=""), decision_maker=dict(state="never asked", question_quote="", answer_quote="")))
def edit(**k): return json.loads(json.dumps(GOOD)) | k
def asker(*answers):
    a = list(answers); return lambda role, *_: a.pop(0) if role == "writer" else dict(unsupported=[])
def test_good_summary_keeps_the_old_one_and_the_result():
    old = kim_done(); r = summary.improved(old, asker(GOOD)); t = r["summary"]; assert r["summary_by_rules"] == old["summary"] and t.startswith("SIMULATED. Call back around 30 March 2027 by message or phone") and t.count('("') <= 3
    assert "Headcount: asked, but didn't know." in t and "never asked" in t and "probably for lunch, to confirm" in t and FULL in r["evidence"] and r["current_lunch"] == f'new supplier just started, probably for lunch, to confirm ("{FULL}")'
    assert all(r[k] == old[k] for k in ("outcome", "status", "booked_slot", "qualified", "due_date", "do_not_contact", "transcript", "follow_up"))
W = "Wirklich erst später."
@pytest.mark.parametrize("bad", [edit(interest=dict(level="later", quote="Das klingt super")), edit(interest=dict(level="later", quote="Ah, verstanden")), edit(interest=dict(level="none", quote=W)), edit(why=dict(text="They agreed to a tasting.", quote=W)),
                                 edit(why=dict(text="There are 80 people.", quote=W)), edit(why=dict(text="He wants time.", quote=W)), edit(why=dict(text="They have a new lunch supplier.", quote=FULL)), edit(lunch_hint=dict(text="new lunch supplier", quote=FULL)),
                                 edit(topics=GOOD["topics"] | dict(decision_maker=dict(state="answered", question_quote="", answer_quote="Robin Test"))), edit(topics=GOOD["topics"] | dict(decision_maker=dict(state="asked, but not answered", question_quote="Wer entscheidet das?", answer_quote="")))])
def test_made_up_claims_leave_the_plain_summary(bad): old = kim_done(); r = summary.improved(old, asker(bad, bad, bad)); assert r["summary"] == old["summary"] and r["summary_problem"]
def test_booked_call_summary():
    c = full_call(); c.said("prospect", "Wir haben schon eine Kantine."); c.tool("note_answer", dict(field="objection", value="canteen")); book(c); c.tool("finish_call", dict(reason="done")); old = c.record(2, 0.1)
    d = edit(why=dict(text="The slot suits them.", quote="Ja, das passt"), interest=dict(level="interested", quote="Ja, das passt"), lunch_hint=dict(text="", quote=""), objections=[dict(objection="They have a canteen", quote="Wir haben schon eine Kantine", reaction="", reaction_quote="")],
             topics={t: dict(state="answered", question_quote="", answer_quote=q) for t, q in (("onsite_headcount", "achtzig Leute"), ("current_lunch", "Wir haben schon eine Kantine"), ("decision_maker", "Robin Test, die Büroleitung"))})
    r = summary.improved(old, asker(d)); assert r["summary"].startswith("SIMULATED. Tasting booked for 12 January 2027, 12:00. Prepare it by 11 January 2027.") and "80 people on site, Robin Test, Büroleitung decides" in r["summary"] and "Not enough" not in r["summary"]
def test_second_reader_can_refuse(): old = kim_done(); r = summary.improved(old, lambda role, *_: GOOD if role == "writer" else dict(unsupported=[dict(claim=1, why="x")])); assert r["summary"] == old["summary"]
def test_summary_failure_changes_nothing(): old = kim_done(); r = summary.improved(old, lambda *_: 1 / 0); assert r["summary"] == old["summary"] and "ZeroDivisionError" in r["summary_problem"]
def test_late_refusal_beats_a_summary_in_progress(tmp_path):
    c = kim(); [c.tool("finish_call", dict(reason="call_back")) for _ in "ab"]; c.finish(1, 0, tmp_path); n = []
    def ask(role, *_):
        if not n: n.append(1); c.late("prospect", "Rufen Sie uns nicht mehr an.", 99, tmp_path)
        return GOOD if role == "writer" else dict(unsupported=[])
    summary.add("c1", threading.Lock(), ask, tmp_path); r = calls.saved(tmp_path)[0]; assert r["do_not_contact"] and "do not call again" in r["summary"] and "Call back" not in r["summary"]
def test_time_repeated_in_other_words_is_enough():
    c = kim(); c.said("agent", "Drei Monate und per Mail passt. Wer würde das am Ende freigeben?"); assert c.tool("finish_call", dict(reason="call_back"))["ok"]
def test_nobody_is_asked_twice_who_decides(): c = call(); c.said("agent", "Wie viele sind Sie?"); c.said("prospect", "Achtzig, und Robin Test entscheidet das."); assert c.tool("finish_call", dict(reason="done"))["ok"]
def test_no_thanks_that_was_all_ends_the_call_and_nothing_more():
    c = kim(); c.said("agent", "Wer entscheidet? Dann in drei Monaten."); c.said("prospect", "Nein danke, das war alles. Tschüss."); assert not c.refused and not c.tool("finish_call", dict(reason="do_not_call"))["ok"] and c.tool("finish_call", dict(reason="call_back"))["ok"] and c.record(1, 0)["outcome"] == "call back"
@pytest.mark.parametrize("words", ["Ich will nicht mehr angerufen werden.", "Lassen Sie mich in Ruhe, nein.", "Bitte keine Werbung.", "Nein, streichen Sie unsere Nummer."])
def test_do_not_call_still_works(words): c = call(); c.said("prospect", words); assert c.tool("finish_call", dict(reason="do_not_call"))["ok"] and c.record(1, 0)["do_not_contact"]
def test_later_is_never_closed_as_not_interested(): c = kim(); assert not c.tool("finish_call", dict(reason="not_interested"))["ok"] and not c.refused; c.said("prospect", "Ach nein, wir haben doch kein Interesse."); assert c.tool("finish_call", dict(reason="not_interested"))["ok"]
def test_rules_from_settings_reach_the_natural_script():
    from outreach import server
    t = server.instructions(server.C["test_companies"][0], dt.date(2026, 12, 29)); assert all(r in t for r in server.C["rules"]) and "{" not in t
    assert "after saying goodbye" not in str(server.tools())
def surprise(): return calls.Call("s1", "final", CO, T, "surprise")
def test_the_two_scenarios_differ_only_in_opening_reason_and_start():
    a, b = (server.instructions(CO, T, k).splitlines() for k in ("callback", "surprise")); assert list(server.scenarios()) == ["callback", "surprise"]
    assert server.instructions(CO, T) == "\n".join(a) + "\n" or server.instructions(CO, T).splitlines() == a
    same = set(a) & set(b); assert len(set(a) - same) == 2 and len(set(b) - same) == 4  # reason (1 line or 3) and start
    text = "\n".join(b) + server.opening(CO, "surprise"); assert "hatten um einen Rückruf" not in text and "hatte um einen Rückruf" not in text and "{" not in text and "Simulation mit einer erfundenen Firma" in text
    for k in server.scenarios(): o = server.opening(CO, k); assert "KI-Assistentin von Bella&Bona" in o.split(".")[0] and not re.search(r"\d", o)
@pytest.mark.parametrize("words,reason", [("Nein.", "done"), ("Nein, das passt gerade nicht.", "done"), ("Nein, danke.", "not_interested"), ("Keine Zeit.", "done"), ("Nein, ich möchte das nicht.", "not_interested")])
def test_a_surprise_call_accepts_a_no_at_once(words, reason):
    c = surprise(); c.said("agent", server.opening(CO, "surprise")); c.said("prospect", words); assert c.tool("finish_call", dict(reason=reason))["ok"] and "melden wir uns" not in c.goodbye()
    r = c.record(1, 0); assert not r["booked_slot"] and r["outcome"] in ("not interested", "finished without a booking") and r["scenario"] == "Surprise call" and r["summary"].startswith("SIMULATED surprise call with")
def test_no_time_in_a_surprise_call_is_not_a_wish_for_a_call_back():
    c = surprise(); c.said("prospect", "Nein, passt gerade nicht."); assert not c.tool("finish_call", dict(reason="call_back"))["ok"]
    c = surprise(); c.said("prospect", "Nein, keine Zeit, rufen Sie nächste Woche an."); assert c.tool("finish_call", dict(reason="call_back"))["ok"] and c.record(1, 0)["outcome"] == "call back"
def test_do_not_call_in_a_surprise_call(): c = surprise(); c.said("prospect", "Rufen Sie mich nie wieder an."); assert c.tool("finish_call", dict(reason="do_not_call"))["ok"] and c.record(1, 0)["do_not_contact"]
def test_scenario_is_kept_and_reaches_the_sheet(tmp_path):
    c = surprise(); c.said("prospect", "Ja."); c.keep(folder=tmp_path); d = json.loads((tmp_path / "s1" / "progress.json").read_text()); assert calls.restore(d).record(1, 0)["scenario"] == "Surprise call"
    old = dict(call_id="o", contact="Kim Beispiel", transcript=[dict(who="agent", text=calls.C["scenarios"]["first"]["opening"].format(contact="Kim Beispiel"))])
    assert [r["scenario"] for r in sheet.call_rows([c.record(1, 0), old, old | dict(call_id="p", transcript=[dict(who="agent", text="Hallo?")])], [])] == ["Surprise call", "First script, no reason given", ""]
def test_unknown_kind_of_call_is_refused():
    with pytest.raises(ValueError, match="kind of call"): server.start_call("final", "v=0\r\n", CO["domain"], "first")


def test_planner_entries_on_the_call_page(tmp_path, monkeypatch):
    """Build 4: only invented companies that agreed to an AI call can be picked, and a stranger's text can't become an instruction."""
    monkeypatch.setattr(server, "INBOUND", tmp_path / "inbound.json"); good = dict(name="Kim Test", company="Muster: GmbH\n{x}", email="kim@muster.example", city="Nuremberg", ai_call_ok="yes", wants_test_lunch="yes", test_entry="yes", lunch_today="We have a canteen", lunch_days="Tue, Thu")
    rows = [good, good | dict(email="a@real-firm.de"), good | dict(email="b@no.example", ai_call_ok="no"), good | dict(email="c@none.example", wants_test_lunch="no")]
    assert server.from_planner(rows) == [dict(ready=1)]; c = server.companies()[-1]
    assert c["name"] == "Muster GmbHx (TEST)" and c["town"] == "Nürnberg" and c["domain"] == "muster.example"
    assert "Dienstag, Donnerstag" in server.instructions(c, T, "callback") and "Lunch-Planer" not in server.instructions(c, T, "surprise")
    server.from_planner([]); assert server.companies() == server.C["test_companies"]


# ---------- files for the submission, and a clear word when the key is refused ----------
def reply(code, body): return type("R", (), dict(ok=code == 200, status_code=code, text=json.dumps(body), json=lambda self: body))()
def test_a_key_over_its_limit_stops_before_the_call(tmp_path, monkeypatch):
    l = common.Ledger(tmp_path / "s.json", 1.0); monkeypatch.setattr(server, "Ledger", lambda: l); monkeypatch.setattr(calls, "FOLDER", tmp_path); monkeypatch.setattr(server, "LIVE", {}); asked = []
    monkeypatch.setattr(server.requests, "post", lambda url, **k: asked.append(url) or reply(429, dict(error=dict(code="api_key_spend_limit_exceeded", message="x"))))
    with pytest.raises(ValueError, match="own spend limit"): server.start_call("final", "v=0\r\n", CO["domain"])
    assert len(asked) == 1 and "realtime" not in asked[0] and l.spent() == 0 and not server.LIVE and not list(tmp_path.glob("call-*"))
def test_a_working_key_goes_on(tmp_path, monkeypatch):
    l = common.Ledger(tmp_path / "s.json", 1.0); monkeypatch.setattr(server, "Ledger", lambda: l); monkeypatch.setattr(server.requests, "post", lambda url, **k: reply(200, {})); assert server.key_problem() is None and l.spent() < 0.001
def test_sequences_come_from_the_sheet(tmp_path):
    from outreach import export
    row = dict(draft_id="a.de#1", company="A", contact="K", step=1.0, day=1.0, channel="email", subject_german="S", german="Hallo <b>", subject_english="S", english="Hi", sources="q | https://a.de/x", approval="to review", state="to review")
    rows = export.merged([row | dict(german="Ramans Text"), row | dict(draft_id="a.de#2", step=2.0), row | dict(draft_id="b.de#1", state=sheet.GONE[0])], [dict(draft_id="a.de#1", state=sheet.APPROVED)])
    assert [r["draft_id"] for r in export.sequences(rows, ["a.de", "b.de"], sheet.GONE, tmp_path)] == ["a.de#1", "a.de#2"]
    page, table = (tmp_path / "outreach-sequences.html").read_text(), (tmp_path / "outreach-sequences.csv").read_text()
    assert "Ramans Text" in page and "Ramans Text" in table and sheet.APPROVED in page and "Hallo &lt;b&gt;" in page and "1.0" not in table
def test_exported_workflow_names_no_account(tmp_path):
    from outreach import export
    export.workflow(tmp_path); t = (tmp_path / "n8n-workflow-outreach.json").read_text(); w = json.loads((pathlib.Path(common.ROOT) / "n8n/outreachSync1.json").read_text())
    n = next(n for n in w["nodes"] if "credentials" in n); assert n["credentials"]["googleApi"]["id"] not in t and n["parameters"]["documentId"]["value"] not in t
@pytest.mark.parametrize("mode,copied", [("final", True), ("practice", False)])
def test_recording_becomes_m4a(tmp_path, mode, copied):
    import io, wave; from outreach import export
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setparams((1, 2, 48000, 0, "NONE", "")); w.writeframes(b"\0\0" * 48000); w.close(); f = tmp_path / "call-x"; f.mkdir(); common.save(f / "call.json", dict(model=common.SETTINGS["call"]["models"][mode]["name"]))
    export.audio(f, b.getvalue(), tmp_path / "out"); assert (f / "recording.m4a").stat().st_size > 500 and not (f / "recording.wav").exists() and (tmp_path / "out/final-call-x.m4a").exists() == copied


def test_claudes_review_is_never_an_approval_and_ends_with_his_edit():
    d = dict(draft_id="a.de#1", german="x" * 50, english="y" * 50, subject_german="", subject_english="", problems=[], flags=[], claude_review="ready")
    first, st = sheet.outreach_rows([d], [], {})
    assert first[0]["claude_review"] == "ready" and first[0]["approval"] == first[0]["state"] == "to review"
    row = first[0] | dict(claude_review="")  # the column is new in the sheet
    assert sheet.outreach_rows([d], [row], st)[0] == [dict(draft_id="a.de#1", claude_review="ready")]
    assert sheet.outreach_rows([d], [first[0]], st)[0] == []
    edited = sheet.outreach_rows([d], [first[0] | dict(german="z" * 50)], st)[0][0]
    assert edited["claude_review"] == sheet.OWN_TEXT and "approval" not in edited and "german" not in edited
    new = d | dict(german="n" * 50, claude_review="changed: better")  # an approved text keeps the review it was approved with
    out = sheet.outreach_rows([new], [first[0] | dict(approval="approve")], st)[0][0]
    assert out == dict(draft_id="a.de#1", state=sheet.APPROVED)


def test_top_10_column_moves_without_touching_text_or_approval():
    d = dict(draft_id="a.de#1", german="x" * 50, english="y" * 50, subject_german="", subject_english="", problems=[], flags=[], top_10="yes, rank 1")
    first, st = sheet.outreach_rows([d], [], {})
    assert first[0]["top_10"] == "yes, rank 1"
    edited = first[0] | dict(german="z" * 50, approval="approve", state=sheet.APPROVED)
    st["a.de#1"]["approved"] = sheet.print_of(edited)
    out = sheet.outreach_rows([d | dict(top_10="earlier")], [edited], st)[0][0]
    assert out["top_10"] == "earlier" and not {"german", "approval"} & set(out)


# ---------- the draft engine (outreach/writer.py): every past mistake is a check ----------
from outreach import writer as W
from outreach.common import load, save


def _co(**k):
    return dict(domain="probe.example", company="Probe GmbH", short="Probe", site="Fürth", street="Teststraße", km=7.0, rank=1, group="", contact="Kim Probe", contact_role="Managing director", contact_type="Managing director", lead={}, no_facts=[],
                facts=[dict(id="F1", kind="hybrid", quote="Flexible Arbeitszeiten und mobiles Arbeiten", url="https://probe.example/karriere", date=None), dict(id="F2", kind="address", quote="Teststraße, Fürth", url="https://probe.example/impressum", date=None)]) | k


def _m(step, *pieces, subject="Mittagessen bei Ihnen"):
    return dict(step=step, version=1, subject_de=subject if step != 2 else "", subject_en=subject if step != 2 else "", pieces=[dict(kind=k, ref=r, de=d, en=d, new_paragraph=False) for k, r, d in pieces])


GOOD1 = [("company_fact", "F1", "bei flexiblen Arbeitszeiten sitzen mittags vermutlich nicht alle zur selben Zeit am Tisch."), ("question", "", "Wie läuft das Mittagessen bei Ihnen?"), ("product", "what", "Bella&Bona liefert Mittagessen für Teams ins Büro."), ("product", "tasting", "Gern bringen wir Ihnen ein kostenloses Probeessen vorbei.")]


def test_engine_accepts_a_plain_good_message(): assert W.problems(_co(), _m(1, *GOOD1)) == []


@pytest.mark.parametrize("extra,reason", [
    ("In Ihrer Stellenanzeige steht das so.", "names the source"), ("Das ist wirklich beeindruckend.", "flattery"), ("Ihre 190 Mitarbeiter essen sicher gern.", "recites the size"),
    ("Das Probeessen passt auch zu Ihrem Sommerfest.", "tasting for an event"), ("Da fehlt nur noch das Mittagessen.", "something is missing"), ("Das gilt auch dafür:", "breaks off"), ("Und was essen Sie? Und wann? Und wo?", "too many questions")])
def test_engine_refuses_past_mistakes(extra, reason):
    assert any(reason in b for b in W.problems(_co(), _m(1, *GOOD1, ("other", "", extra))))


def test_engine_distance_rule():
    assert any("checked first" in b for b in W.problems(_co(km=34.0), _m(1, *GOOD1)))
    assert not any("checked first" in b for b in W.problems(_co(km=34.0), _m(1, *GOOD1, ("other", "", "Ob wir nach Fürth liefern können, müssten wir erst klären."))))


def test_engine_assistant_is_asked_who_decides():
    who = _co(contact_type="Management assistant")
    assert any("ask who" in b for b in W.problems(who, _m(1, *GOOD1)))
    assert not any("ask who" in b for b in W.problems(who, _m(1, *GOOD1[:3], ("question", "", "An wen kann ich mich dazu wenden?"), GOOD1[3])))


def test_engine_note_and_last_message():
    assert any("pitches" in b for b in W.problems(_co(), _m(2, ("company_fact", "F2", "bei Bella&Bona bringen wir das Mittagessen in die Teststraße."))))
    assert any("last message" in b for b in W.problems(_co(), _m(4, ("product", "tasting", "das kostenlose Probeessen zum Mittagessen gilt weiter."))))


def test_engine_repeats_nothing():
    c, m = _co(), _m(1, *GOOD1)
    other = [("Anders", 1, m["subject_de"], W.drafts.mask(c, W.core(c, m)))]
    bad = W.problems(c, m, others=other)
    assert all(any(w in b for b in bad) for w in ("subject almost", "text almost", "opens like", "closes like"))
    assert any("already used in message 1" in b for b in W.problems(c, _m(3, GOOD1[0]), done=[m]))


def test_engine_never_copies_a_style_example():
    for e in W.RULES["examples"]: assert any("style example" in b for b in W.problems(_co(), _m(e["step"], ("other", "", e["text"]))))


def test_engine_address_question_gets_its_source():
    m = _m(1, ("question", "", "Wie läuft es mittags in der Teststraße?")); W.name_place(_co(), m)
    assert m["pieces"][0]["ref"] == "F2"


def test_engine_spending_stops_before_calls_run_short(tmp_path, monkeypatch):
    L = W.Capped(path=tmp_path / "s.json") if "path" in W.Ledger.__init__.__code__.co_varnames else pytest.skip("ledger has no path")
    with pytest.raises(W.SpendLimit): L.reserve("x", W.RULES["run_limit_usd"] + 0.01, "test")


def test_engine_handover_keeps_the_top_10_and_backs_up(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "DATA", tmp_path); monkeypatch.setattr(W, "RUNS", tmp_path / "runs")
    c = _co(); save(tmp_path / "snapshot.json", dict(companies=[c | dict(top_10="yes, rank 3")])); save(tmp_path / "drafts" / "probe.example.json", dict(old=1)); save(tmp_path / "runs/r1/probe.example.json", dict(contact=c, messages=[]))
    assert W.adopt("r1") == 1 and load(tmp_path / "snapshot.json")["companies"][0]["top_10"] == "yes, rank 3"
    assert load(tmp_path / "drafts-replaced/r1/probe.example.json") == dict(old=1)


def test_every_text_says_openly_how_it_was_made():
    say = lambda **d: drafts.made_by(dict(made="2027-01-01T17:01:03") | d, {})
    assert say(reworded="by Claude") == "engine first version, reworded by Claude" and say(written_by="Claude") == "hand-written by Claude"
    assert say(made_by="run-1") == "new engine, 1 January 2027, no hand edits" and say() == "engine, no hand edits"
