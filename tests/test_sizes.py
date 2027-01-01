"""The automatic size step: what counts, what is refused, and the worst-case rule. No internet and no AI."""
import pytest
from engine import sizes, identify
C = dict(name="Muster Technik GmbH", home="https://muster.de", website="https://muster.de", address=dict(street="Hauptstraße 1", town="Erlangen", plz="91052"), evidence=[])
def item(n, covers="whole_company", whose="this_company", own=True, kind="staff", quote=None, date=None, year=0, place=""):
    return dict(number=n, covers=covers, whose=whose, own=own, kind=kind, quote=quote or f"Muster hat {n} Mitarbeiter", before="", title="Muster Technik", url="https://muster.de/x", date=date, year=year, place=place)
def run(monkeypatch, F, here=True, n=1, ok=True):
    monkeypatch.setattr(sizes, "gather", lambda *a: [dict(own=True, quote="x")]); monkeypatch.setattr(sizes, "read", lambda *a: F); monkeypatch.setattr(identify, "head_office_here", lambda *a: here)
    monkeypatch.setattr(identify, "count_offices", lambda *a: dict(n=n, url="https://muster.de/kontakt") if n else None); monkeypatch.setattr(sizes, "confirm_quote", lambda *a: dict(supports=ok, why="no"))
    return sizes.decide(None, C, "Nürnberg")
def test_one_address(monkeypatch): assert run(monkeypatch, [item(64)])["headcount"] == 57
def test_below_the_limit_stays_open(monkeypatch): d = run(monkeypatch, [item(200)], n=5); assert d["headcount"] is None and d["worst_case"] == 36
def test_lowest_total_wins(monkeypatch): assert run(monkeypatch, [item(200), item(100)])["headcount"] == 90
def test_site_number(monkeypatch): assert run(monkeypatch, [item(80, "one_site", quote="In Erlangen arbeiten 80 Mitarbeiter")])["headcount"] == 80
def test_site_number_above_the_company_total(monkeypatch): assert run(monkeypatch, [item(70, "one_site", quote="In Erlangen arbeiten 70 Mitarbeiter"), item(64)])["headcount"] == 64
@pytest.mark.parametrize("bad", [dict(whose="sister_or_parent_or_subsidiary"), dict(whose="someone_else"), dict(covers="a_part_only"), dict(covers="a_range"), dict(year=2019), dict(own=False), dict(covers="one_site", quote="In Berlin arbeiten 300 Mitarbeiter")])
def test_refused(monkeypatch, bad): assert run(monkeypatch, [item(300, **bad)])["headcount"] is None
def test_group_total_needs_a_published_number_of_offices(monkeypatch):
    g = item(740, whose="its_whole_group"); assert run(monkeypatch, [g], n=5)["headcount"] is None
    assert run(monkeypatch, [g, item(10, kind="offices", whose="its_whole_group", quote="10 Standorte")], n=5)["headcount"] == 66
def test_not_the_head_office(monkeypatch): assert run(monkeypatch, [item(900)], here=False)["headcount"] is None
def test_second_look_can_refuse(monkeypatch): assert run(monkeypatch, [item(300)], ok=False)["headcount"] is None
def test_tables_and_size_classes_are_not_read():
    p = dict(url="https://muster.de/a", title="", text="Ranking\nTop-Arbeitgeber mit 100 bis 500 Mitarbeitern\nMio.\n€ | | Mitarbeiter | 230 | 234 | 262 |\nWir sind 85 Mitarbeiter.")
    assert [x for x, _ in sizes.lines(p, C, True)] == ["Wir sind 85 Mitarbeiter."]
def test_never_replaces_a_known_number():
    x = dict(headcount=300, group="A", fit_reasons=[]); sizes.apply(x, dict(headcount=60)); assert x["headcount"] == 300
def test_a_stated_number_is_used_and_an_estimate_waits_for_a_person():
    x = dict(headcount=None, group="B", fit="likely", fit_reasons=[]); e = dict(headcount=63, label="estimated, worst case 63: ...", source="u", quote="q"); sizes.apply(x, e)
    assert x["headcount"] is None and x["size_suggestion"]["headcount"] == 63
    sizes.apply(x, e | dict(label="stated")); assert (x["headcount"], x["group"]) == (63, "A")
