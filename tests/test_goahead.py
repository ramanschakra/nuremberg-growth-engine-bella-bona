import pytest
from engine import goahead as g
@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "FILE", tmp_path / "a.json"); monkeypatch.setattr(g, "OUT", tmp_path / "o" / "x.csv")
    R = dict(id="r1", city="Nürnberg", companies=[dict(name="A"), dict(name="B")], ranking=[dict(name=n, group="A") for n in "AB"])
    monkeypatch.setattr(g.run, "load", lambda i: R); monkeypatch.setattr(g.export, "table", lambda k, c: [dict(city=c, company=x["name"]) for x in k]); g.showing("r1"); g.free()
    seen = []
    def look(st, r, c, x, cfg): seen.append(c["name"]); return ([], ["fine"]) if c["name"] == "A" else (["35 km away"], ["x"])
    return seen, lambda *rows: g.check([dict(city="Nürnberg", company=n, go_ahead=v) for n, v in rows], look)
def test_only_yes_is_checked_and_only_once(world):
    seen, ask = world
    assert ask(("A", ""), ("B", "no"))[0]["closer_check"] == "stopped by you" and seen == []
    assert [x["ready_for_outreach"] for x in ask(("A", "Yes"))] == ["yes"]; ask(("A", "Yes")); assert seen == ["A"]
def test_a_problem_waits_for_yes_anyway(world):
    seen, ask = world; r = ask(("B", "ja"))[0]
    assert r["closer_check"] == "please decide" and r["ready_for_outreach"] == "no" and "35 km" in r["closer_check_notes"] and "B" not in g.OUT.read_text(encoding="utf-8-sig")
    assert ask(("B", "yes anyway"))[0]["ready_for_outreach"] == "yes" and seen == ["B"] and "B" in g.OUT.read_text(encoding="utf-8-sig")
def test_unclear_words_never_approve(world):
    for w in ("maybe", "yes?no", "yes?", "yes2", "no yes", "not yes", "yes but later"): assert world[1](("A", w))[0]["ready_for_outreach"] == "no"
    assert world[0] == []
def test_taking_an_answer_back_stops_the_handover(world):
    world[1](("A", "yes")); world[1](("A", ""))
    assert "A" not in g.OUT.read_text(encoding="utf-8-sig").splitlines()[1:]
def test_answers_survive_a_refresh_and_nothing_is_checked_meanwhile(world):
    g.keep([dict(city="Nürnberg", company="A", go_ahead="yes")]); assert g.with_answers([dict(city="Nürnberg", rank=1, company="A", website="w")]) == [dict(city="Nürnberg", rank=1, company="A", go_ahead="yes", closer_check="", ready_for_outreach="", closer_check_notes="", website="w")]
    assert world[1](("A", "yes")) == [] and world[0] == []; g.free(); assert world[1](("A", "yes"))[0]["closer_check"] == "passed"
def test_an_empty_read_deletes_no_answers(world):
    g.keep([dict(city="Nürnberg", company="A", go_ahead="yes")]); g.keep([{}]); g.keep([dict(city="Nürnberg", company="A")]); assert g.columns(g.book(), "Nürnberg", "A")["go_ahead"] == "yes"
def test_directory_size_needs_the_right_company_and_town():
    p = dict(url="https://x.de/r-h-umwelt-gmbh-1", title="R & H Umwelt GmbH", text="Short facts 50 Employees (site) 90471 Nürnberg")
    assert g.directory_size([p], "R & H Umwelt GmbH", "Nürnberg")[0] == 50 and not g.directory_size([p], "Bechtle AG", "Nürnberg") and not g.directory_size([p], "R & H Umwelt GmbH", "Hamburg")
def test_a_failing_check_never_approves(world):
    def broken(*a): raise ValueError
    for i in range(5): r = g.check([dict(city="Nürnberg", company="A", go_ahead="yes")], broken) or r
    assert r[0]["ready_for_outreach"] == "no" and g.book()["companies"][g.key("Nürnberg", "A")]["tries"] == 3
def test_a_starred_canteen_with_a_location_footnote_does_not_count(monkeypatch):
    st, c = None, dict(name="Sandata GmbH", home="https://sandata.net", ads=[]); x = dict(address=dict(town="Nürnberg", street="", km=5), headcount=80, headcount_label="stated", canteen="unknown")
    page = lambda t: [dict(url="https://sandata.net/a", title="Sandata", text=t, date=None)]
    monkeypatch.setattr(g.run, "rejected", lambda *a: False); r = dict(city="Nürnberg"); cfg = dict(fit=dict(min_onsite=50))
    monkeypatch.setattr(g.search, "search", lambda *a: page("Obstkorb* • Kantine* • Teamevents\n* standortspezifisch")); assert g.look(st, r, c, x, cfg)[0] == []
    monkeypatch.setattr(g.search, "search", lambda *a: page("In Nürnberg haben wir eine eigene Kantine für alle Mitarbeitenden.")); assert "canteen" in g.look(st, r, c, x, cfg)[0][0]
def test_another_company_with_a_similar_name_does_not_count(monkeypatch):
    c = dict(name="noris network", home="https://noris.de", ads=[]); x = dict(address=dict(town="Nürnberg", street="", km=5), headcount=117, headcount_label="estimated", canteen="unknown")
    monkeypatch.setattr(g.run, "rejected", lambda *a: False)
    monkeypatch.setattr(g.search, "search", lambda *a: [dict(url="https://x.de/1", title="NBR Noris Betriebsrestaurant Nürnberg - Kantine", text="NBR Noris Betriebsrestaurant Kantinenbetriebe Nürnberg, eigene Kantine", date=None)])
    assert g.look(None, dict(city="Nürnberg"), c, x, dict(fit=dict(min_onsite=50)))[0] == []

def test_a_no_saved_during_a_refresh_cancels_the_old_pass(world):
    world[1](("A", "yes")); g.keep([dict(city="Nürnberg", company="A", go_ahead="no")]); c = g.columns(g.book(), "Nürnberg", "A"); assert c["go_ahead"] == "no" and c["ready_for_outreach"] == ""
    g.handover(g.book(), g.run.load("r1")); assert len(g.OUT.read_text(encoding="utf-8-sig").splitlines()) == 1
def test_no_then_yes_in_a_new_run_looks_again(world):
    seen, ask = world; ask(("A", "yes")); g.run.load(0)["id"] = "r2"; ask(("A", "no")); ask(("A", "yes")); assert seen == ["A", "A"]
def test_similar_names_do_not_share_an_answer(): assert g.key("Nürnberg", "Müller GmbH") != g.key("Nürnberg", "Mueller GmbH")
def test_a_new_run_only_counts_after_the_refresh(world):
    g.showing("r9"); assert g.book()["run"] == "r1"; g.free(); assert g.book()["run"] == "r9"
def test_all_rows_reach_the_service():
    import json
    for f in ("go-ahead", "update-sheet", "lead-engine"): assert "$input.all()" not in (g.run.ROOT / "n8n" / f"{f}.json").read_text()
