import datetime as dt, pathlib, re, yaml
from engine import evidence as ev, score, jobs, identify
CFG = yaml.safe_load(open(pathlib.Path(__file__).parent.parent / "config.yaml")); T = dt.date(2026, 12, 29)
P = dict(url="https://x.example/a", text="Wir sind 180 Mitarbeitende in Nürnberg.\nInsgesamt 500 Mitarbeitende an sieben Standorten.\nDrei Tage pro Woche im Büro.")
def F(field, value, quote): return dict(field=field, value=value, quote=quote)
def E(field, value, quote, date=None): return F(field, value, quote) | dict(url="https://x.example/a", date=date)
def C(**k): return dict(name="Example GmbH", status="confirmed", address=dict(plz="90402", source="i"), impressum="i", ads=[], director=dict(name="Eva Muster", role="Managing director", source="i")) | k
BASE = [E("headcount_local", "180", "180 Mitarbeitende in Nürnberg"), E("industry", "tech", "Software"), E("office_days", "3", "Drei Tage pro Woche im Büro")]
def ad(t, d="2026-12-20"): return dict(title=t, date=d, ref=t)
def test_invented_quote_rejected(): assert "not on the page" in ev.check(F("canteen", "own", "Wir haben eine eigene Kantine"), P, "Nürnberg")
def test_real_quote_kept(): assert ev.check(F("headcount_local", "180", "Wir sind 180 Mitarbeitende in Nürnberg"), P, "Nürnberg") is None
def test_total_is_not_local(): assert "company-wide" in ev.check(F("headcount_local", "500", "Insgesamt 500 Mitarbeitende an sieben Standorten"), P, "Nürnberg")
def test_wrong_number_rejected(): assert ev.check(F("headcount_total", "900", "Insgesamt 500 Mitarbeitende"), P, "Nürnberg") == "number is not in the quote"
def test_home_office_is_not_office_days(): assert ev.check(F("office_days", "x", "Home Office"), dict(P, text="Home Office"), "Nürnberg")
def test_total_only_stays_unknown(): assert score.headcount([E("headcount_total", "500", "500 Mitarbeitende")])[0] is None
def test_no_estimate_from_total_and_offices():
    assert score.headcount([E("headcount_total", "500", "500 Mitarbeitende"), E("locations", "7", "sieben Niederlassungen")])[0] is None
def test_total_counts_when_there_is_one_site():
    assert score.headcount([E("headcount_total", "120", "120 Mitarbeitende"), E("locations", "1", "alle unter einem Dach")])[0] == 120
def test_unmentioned_canteen_is_unknown(): assert score.canteen([])[0] == "unknown"
def test_worked_example():
    a = score.assess(C(ads=[ad("Office Manager (m/w/d)")]), BASE, CFG, T); assert a["score"] == 35 and a["fit"] == "yes"
    b = score.assess(C(ads=[ad("Office Manager (m/w/d)")]), BASE + [E("office_change", "larger", "Wir haben ein größeres Büro eröffnet", "2026-12-01")], CFG, T); assert b["score"] == 65
    assert score.rank([a, b])[0]["score"] == 65
def test_old_signal_earns_nothing(): assert score.assess(C(), BASE + [E("office_change", "", "neues größeres Büro", "2026-01-01")], CFG, T)["score"] == 20
def test_undated_office_news_earns_nothing(): assert score.assess(C(), BASE + [E("office_change", "", "neues größeres Büro")], CFG, T)["score"] == 20
def test_half_points_when_older(): assert score.assess(C(), BASE + [E("office_change", "", "größeres Büro", "2026-08-15")], CFG, T)["points"]["office_new_or_larger"] == 15
def test_move_is_not_growth(): assert "office_move" in score.assess(C(), BASE + [E("office_change", "", "Umzug nach Nürnberg", "2026-12-01")], CFG, T)["points"]
def test_small_company_fails(): assert score.assess(C(), [E("headcount_local", "30", "30"), BASE[1]], CFG, T)["fit"] == "no"
def test_canteen_lowers_priority_but_stays_listed(): assert score.assess(C(), BASE + [E("canteen", "own", "eigene Kantine")], CFG, T)["fit"] == "has a canteen"
def test_hiring_rule_and_repeats():
    assert "hiring_growth" not in score.assess(C(ads=[ad("Entwickler (m/w/d)")] * 12), BASE, CFG, T)["points"]
    assert "hiring_growth" in score.assess(C(ads=[ad(f"Rolle {i}") for i in range(9)]), BASE, CFG, T)["points"]
def test_same_company_two_names(): assert jobs.norm("Example GmbH") == jobs.norm("Example GmbH, Niederlassung")
def test_agency_removed(): assert jobs.excluded("Beispiel Personaldienste GmbH", CFG["exclude_name_words"])
def test_address(): assert identify.addresses("Example GmbH\nMusterstraße 12a\n90402 Nürnberg\nTel")[0]["plz"] == "90402"
def test_nothing_can_send():
    src = "".join(p.read_text() for p in (pathlib.Path(__file__).parent.parent / "engine").glob("*.py")); assert not re.search(r"smtplib|sendmail|twilio|messages\.send", src)
def test_spend_limit_blocks_calls(monkeypatch, tmp_path):
    import pytest; from engine import llm
    monkeypatch.setenv("OPENAI_API_KEY", "test"); monkeypatch.setattr(llm, "LEDGER", tmp_path / "s.json"); llm.record(0, 0, extra_usd=llm.LIMIT_USD)
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: pytest.fail("called OpenAI over the limit"))
    with pytest.raises(llm.SpendLimit): llm.ask("x", {})
def test_directors():
    assert identify.directors("Vertreten durch:\nadorsys Verwaltungs GmbH, HR B 1\nDiese wird vertreten durch:\nDr. Eva Muster, Max Beispiel")["name"] == "Dr. Eva Muster"
    assert identify.directors("Geschäftsführer: Eva Muster und Max Beispiel")["name"] == "Eva Muster"
    assert identify.directors("Vertreten durch\nAmtsgericht Nürnberg\n") is None
def test_number_for_two_towns_is_not_local():
    q = "unsere rund 100 Mitarbeiter in Nürnberg und Schwandorf"; assert ev.check(F("headcount_local", "100", q), dict(P, text=q), "Nürnberg"); assert ev.sites(q, "Nürnberg") == 2
def test_building_name_counts_as_local():
    q = "Das Gebäude im Nordostpark wird von den rund 150 Mitarbeitern genutzt"; assert ev.check(F("headcount_local", "150", q), dict(P, text=q), "Nürnberg", "Nordostpark 33") is None
def test_event_date():
    assert ev.event_date("Seit April 2026 im neuen Büro", T) == "2026-04-01" and ev.event_date("Ende 2023 Umzug", T) == "2023-12-31" and ev.event_date("neues Büro", T) is None
def test_country_list_is_not_an_office_count(): assert ev.sites("Standorten in Rumänien, Kamerun und Irland", "Nürnberg") is None
def test_local_staff_pass():
    t = "Wir wachsen. Das Gebäude im Nordostpark wird von den rund 150 Mitarbeitern genutzt. Bundesweit sind es 900 Mitarbeiter."
    assert [x["value"] for x in ev.local_staff([dict(text=t)], "Nürnberg", "Nordostpark 33")] == ["150"]
def test_total_that_mentions_this_city_is_not_local():
    q = "Mit über 6.000 Kollegen sind wir in Frankfurt am Main (Hauptquartier), Berlin, Hannover, Nürnberg und Wien vertreten."
    assert "Berlin" in ev.check(F("headcount_local", "6.000", q), dict(P, text=q), "Nürnberg")
def test_conflicting_headcounts_use_the_lowest():
    n, label, _ = score.headcount([E("headcount_local", "60", "60"), E("headcount_local", "200", "200")]); assert n == 60 and "conflicting" in label
def test_city_right_after_the_number_is_local():
    q = "Die Bank stärkt ihren in Deutschland zweitgrößten Standort für ihre rund 1.000 Mitarbeiterinnen und Mitarbeiter in Nürnberg."
    assert ev.check(F("headcount_local", "1.000", q), dict(P, text=q), "Nürnberg") is None
    q = "Rund 900 Mitarbeiter in Nürnberg, Berlin und Wien"; assert ev.check(F("headcount_local", "900", q), dict(P, text=q), "Nürnberg")
def test_ranges_regions_and_several_sites_are_not_local():
    for q in ("201-500 employees Example Nürnberg", "beschäftigt rund 7.800 Mitarbeiter in Mittelfranken, Hauptsitz Nürnberg", "rund 3.300 Mitarbeiter an den Standorten Nürnberg, Röthenbach und Überlingen"):
        n = [x for x in ("500", "7.800", "3.300") if x in q][0]; assert ev.check(F("headcount_local", n, q), dict(P, text=q), "Nürnberg")
def test_teams_abroad_are_not_local():
    q = "more than 180 employees with teams in Germany (Kirkel-Limbach & Nürnberg), China (Kunshan) and India"; assert ev.check(F("headcount_local", "180", q), dict(P, text=q), "Nürnberg")
def test_number_with_a_space(): assert ev.local_staff([dict(text="Es hatten 5 772 Beschäftigte ihren Platz in Nürnberg")], "Nürnberg", "")[0]["value"] == "5 772"
def test_head_office_sentence_is_a_company_total():
    q = "Die ASTRUM IT GmbH ist ein IT-Unternehmen mit Sitz in Nürnberg und beschäftigt um die 150 Mitarbeiter."; assert "head office" in ev.check(F("headcount_local", "150", q), dict(P, text=q), "Nürnberg", "Nordostpark 33")
    q = "Mit rund 100 Mitarbeitenden am Hauptsitz in Nürnberg"; assert ev.check(F("headcount_local", "100", q), dict(P, text=q), "Nürnberg") is None
def test_lowercase_and_after_the_city_is_fine():
    q = "Mit rund 100 Mitarbeitenden am Hauptsitz in Nürnberg und als Teil der MuM-Gruppe bieten wir viel"; assert ev.check(F("headcount_local", "100", q), dict(P, text=q), "Nürnberg") is None
def test_only_part_is_local():
    q = "Rund 200 Mitarbeiter sind in dem Gebiet beschäftigt, 22 davon in Nürnberg."; assert ev.check(F("headcount_local", "200", q), dict(P, text=q), "Nürnberg")
def test_searches_are_not_spent_on_companies_already_ruled_out():
    assert score.worth_searching(C(ads=[ad("A"), ad("B")]), [BASE[1]], CFG) and not score.worth_searching(C(), [E("canteen", "own", "eigene Kantine")], CFG) and not score.worth_searching(C(), [E("headcount_total", "20", "20 Mitarbeitende")], CFG)
def hq(total, q, n, nq): return [E("headcount_total", total, q), E("locations", n, nq)]
def test_worst_case_rule():
    assert score.headcount(hq("400", "400 Mitarbeitende", "4", "vier Standorte"), True)[0] == 90
    assert score.headcount(hq("100", "rund 100 Mitarbeiter", "2", "zwei Standorte"), True)[0] is None   # netlogix: worst case 45
    assert score.headcount(hq("400", "400 Mitarbeitende", "4", "vier Standorte"), False)[0] is None     # a branch is never estimated
    assert score.headcount(hq("4000", "4.000 Mitarbeitende weltweit", "4", "vier Standorte"), True)[0] is None
    assert score.headcount([E("headcount_total", "400", "400 Mitarbeitende")], True)[0] is None           # number of offices unknown
def test_estimates_do_not_make_hiring_points_easier():
    ev4 = hq("400", "400 Mitarbeitende", "4", "vier Standorte") + [BASE[1]]
    assert score.assess(C(head_office_here=True, ads=[ad(f"R {i}") for i in range(10)]), ev4, CFG, T)["points"].get("hiring_growth") == 10
    assert "hiring_growth" in score.assess(C(head_office_here=True, ads=[ad(f"R {i}") for i in range(20)]), ev4, CFG, T)["points"]

# --- the ten findings of the independent Codex review, 29 December 2026 ---
import pytest
from engine import places, fetch, run
def ok(field, value, q, city="Hamburg", street="", town=""): return ev.check(F(field, value, q), dict(url="https://x.example/a", text=q), city, street, town) is None
def test_review_1_customer_mention_is_not_the_operator():
    t = "Impressum\nNordlicht Consulting GmbH\nHafenstraße 12\n20457 Hamburg\nGeschäftsführer: Eva Muster\nReferenz: Atlas Software GmbH"
    assert not identify.operator(t, ["atlas", "software"], "nordlicht.example") and identify.operator(t, ["nordlicht", "consulting"], "nordlicht.example")
def test_review_2_number_belongs_to_the_other_city():
    q = "240 Mitarbeitende arbeiten in Lübeck, 18 Mitarbeitende in Hamburg."
    assert [x["value"] for x in ev.local_staff([dict(text=q)], "Hamburg", "")] == ["18"] and not ok("headcount_local", "240", q) and ok("headcount_local", "18", q)
def test_review_3_quote_must_support_industry_and_role():
    assert not ok("industry", "tech", "Wir sind eine private Hochschule.") and ok("industry", "tech", "Wir entwickeln Software.")
    assert not ok("person", "Eva Muster, CFO", "Eva Muster ist Bewerberin. Kontakt: Personalabteilung.") and ok("person", "Eva Muster, HR", "Eva Muster, Leiterin Personal") and ok("person", "Eva Muster, HR", "Head of People Eva Muster")
def test_review_4_branch_is_not_a_head_office(monkeypatch):
    t = "Niederlassung Hamburg\nHafenstraße 12\n20457 Hamburg\nHauptsitz Berlin\nMusterstraße 12\n10115 Berlin"; monkeypatch.setattr(identify.fetch, "page", lambda s, u: dict(text=t))
    assert not identify.head_office_here(None, dict(impressum="i", address=dict(plz="20457", town="Hamburg")), "Hamburg", 15)
def test_review_5_agency_far_undated_and_repeated_ads(monkeypatch):
    j = lambda **k: dict(firma="Atlas Software GmbH", stellenangebotsTitel="Office Manager", referenznummer="A1", veroeffentlichungszeitraum={"von": "2026-12-20"}, entfernung=3) | k
    L = [j(firma="Atlas Software Personalvermittlung GmbH"), j(entfernung=255), j(veroeffentlichungszeitraum=None)]; monkeypatch.setattr(jobs, "_get", lambda *a: dict(ergebnisliste=L))
    assert jobs.by_name(None, "Hamburg", 15, "Atlas Software GmbH")["ads"] == []
    L[:] = [j(), j(stellenangebotsTitel="Office Manager (m/w/d)", referenznummer="A2"), j(stellenangebotsTitel="Office Manager Vollzeit", referenznummer="A3")]; assert len(jobs.by_name(None, "Hamburg", 15, "Atlas Software GmbH")["ads"]) == 1
def test_review_6_office_events_need_a_date_and_this_office():
    assert ev.event_date("Am 05.01.2026 haben wir eröffnet", T) == "2026-01-05" and not ok("office_change", "", "Am 15.12.2026 haben wir unser neues Büro in Berlin eröffnet.") and not ev.NEWS.search("https://x.example/ueber-uns")
def test_review_7_canteen_of_another_office_and_negation():
    assert not ok("canteen", "none", "In Berlin haben wir keine Kantine.") and score.canteen([E("canteen", "", "Wir haben keine betriebseigene Kantine.")])[0] == "none"
def test_review_8_failed_second_pass_keeps_first_facts(monkeypatch):
    first = [E("headcount_local", "120", "120 Mitarbeitende in Hamburg"), E("industry", "tech", "Wir entwickeln Software.")]
    r = dict(id="t", city="Hamburg", log=[], companies=[C(ads=[ad("A"), ad("B")])]); monkeypatch.setattr(run, "load", lambda i: r); monkeypatch.setattr(run, "save", lambda x: x)
    monkeypatch.setattr(run.evidence, "collect", lambda s, c, city, level=0: ([], [dict(why="AI step failed: Timeout")], []) if level else (list(first), [], []))
    out = run.collect("t"); assert len(out["companies"][0]["evidence"]) == 2 and "Timeout" in out["log"][0]
def test_review_9_only_public_addresses():
    for u in ("http://127.0.0.1/", "http://localhost/", "http://192.168.1.1/", "http://169.254.169.254/", "file:///etc/passwd", "https://example.com:8443/"):
        with pytest.raises(fetch.requests.RequestException): fetch.safe(u)
def test_review_10_city_spellings():
    assert places.canonical("Nuremberg") == "Nürnberg" and ok("headcount_local", "120", "In 60311 Frankfurt arbeiten 120 Mitarbeitende.", "Frankfurt am Main") and ok("headcount_local", "120", "120 employees in Nuremberg", "Nürnberg")
    assert not ok("headcount_local", "120", "In Frankfurt (Oder) arbeiten 120 Mitarbeitende.", "Frankfurt am Main")
def test_essen_the_word_is_not_the_city(): assert places.elsewhere("Gemeinsames Essen im Büro", "Hamburg") is None and places.elsewhere("Standort Essen", "Hamburg") == "essen"

# --- gaps found by comparing with the independent answer key ---
def test_name_and_role_on_separate_lines():
    p = lambda u, t: [dict(url=u, text=t)]; t = "Saskia Hald\nChief People & Culture Officer\nMax Muster\nVertrieb"
    r = ev.local_people(p("https://www.x.example/leadership/", t), "x.example"); assert [x["value"] for x in r] == ["Saskia Hald, Chief People & Culture Officer"] and ok("person", r[0]["value"], r[0]["quote"])
    assert not ev.local_people(p("https://www.x.example/referenzen/", t), "x.example") and not ev.local_people(p("https://other.example/team/", t), "x.example") and not ev.local_people(p("https://www.x.example/karriere/", "Eva Muster\nHR Managerin bei Beispiel AG"), "x.example")
def test_office_cannot_be_larger_than_the_company():
    assert score.headcount([E("headcount_local", "150", "150 Beschäftigte in Nürnberg"), E("headcount_total", "140", "140 Mitarbeitende")])[0] == 140
def test_weak_industry_quote_is_replaced_by_a_real_one():
    t = "Navigation\nWir sind Ihr Partner und entwickeln individuelle Software für Behörden und Unternehmen."; assert ev.own_activity([dict(url="https://x.example/", text=t)], "x.example", "tech")["quote"].startswith("Wir sind") and ev.own_activity([dict(url="https://x.example/", text=t)], "x.example", "pharma") is None
def test_product_role_is_not_a_buyer(): assert not ok("person", "Stefan Weiss, Director of Digital Finance", "Stefan Weiss Director of Digital Finance & Identity")
def test_selling_to_public_bodies_is_fine(): assert ok("industry", "tech", "Wir entwickeln Software für Behörden.") and not ok("industry", "tech", "Wir sind eine private Hochschule für Informatik.")
def test_real_operators_written_differently():
    addr = "\nMusterstraße 1\n90411 Nürnberg"; op = lambda name, line, dom, linked=False: any(identify.operator("Impressum\n" + line + addr, t, dom, linked) for t in identify.name_parts(name, "Nürnberg"))
    assert op("BridgingIT GmbH", "BridgingIT GmbH", "bridging-it.de") and op("Tridata OHG", "Tridata GmbH", "tri-data.de", True) and op("EUA – Euro Union Assistance GmbH | Callcenter", "Euro Union Assistance GmbH", "euro-union-assistance.de", True)
    assert op("TRAPP Steuerberatungsgesellschaft mbH", "TRAPP Steuerberatungsgesellschaft mbH", "trapp-steuerberater.de") and not op("Hausverwaltung Ramspeck GmbH", "Hausverwaltung Meier GmbH", "hausverwaltung.de")
    assert not op("Atlas Software GmbH", "Nordlicht GmbH", "nordlicht.example", True) and not any(identify.operator("Nordlicht GmbH\nHafenstraße 12\n20457 Hamburg\nReferenz: Atlas Software GmbH", t, "nordlicht.example", True) for t in identify.name_parts("Atlas Software GmbH"))
# --- found by reading the quotes of the first full Nuremberg run ---
def test_numbers_that_are_not_office_size():
    k = lambda v, q, name="": ev.check(F("headcount_local", v, q), dict(url="https://x.example/a", text=q), "Nürnberg", "", "", name)
    assert k("1340", "Wandern sollen 850 von 1340 Mitarbeitern in Nürnberg") and k("50", "Knapp 50 Mitarbeitende nahmen in Nürnberg am Treffen teil.") and k("250", "Familienunternehmen mit über 250 Mitarbeitern, das vor 90 Jahren in Nürnberg gegründet wurde.")
    assert k("214", "Die PSD Bank Nürnberg betreut mit 214 Mitarbeitern rund 131.000 Kunden.", "PSD Bank Nürnberg") and k("214", "Die PSD Bank Nürnberg beschäftigt 214 Mitarbeiter in Nürnberg.", "PSD Bank Nürnberg") is None
    assert k("190", "In Nürnberg sitzen etwa 190 Kolleg:innen", "Bechtle AG") is None and k("60", "Von unserem Standort in Nürnberg aus unterstützen rund 60 Mitarbeitende Kunden", "Ancud IT-Beratung GmbH") is None
def test_office_counts_from_real_pages():
    assert ev.sites("1.000+\nStandorte weltweit") == 1000 and ev.sites("Mit dem Hauptsitz in Nürnberg und Niederlassungen in Städten wie Melle, Bamberg, Würzburg und Regensburg", "Nürnberg") is None and ev.sites("10 Standorte in der Metropolregion") == 10
def test_office_count_ignores_years_and_phone_numbers():
    assert ev.sites("Seit 1996 – 3 Standorte – 100 Mitarbeiter") == 3 and ev.sites("(0911) 957 636 50\nStandort 2:\nSebastianstraße 27") is None and ev.sites("über 500 Mitarbeiter an 5 Standorten in 4 Ländern") == 5
def test_counted_addresses_feed_the_worst_case_rule():
    t = [E("headcount_total", "650", "650 Mitarbeitende")]
    assert score.headcount(t, True, 50, dict(n=1))[0] is None and score.headcount(t, True, 50, dict(n=2))[0] == 292 and score.headcount(t, True, 50, dict(n=13))[0] is None and score.headcount(t, True, 50, None)[0] is None and score.headcount(t, False, 50, dict(n=1))[0] is None
    assert score.headcount([E("headcount_total", "650", "650 Mitarbeitende weltweit")], True, 50, dict(n=1))[0] is None and score.headcount(t + [E("locations", "20", "20 Standorte")], True, 50, dict(n=2))[0] is None
def test_quote_must_be_about_this_company():
    c = dict(name="Baumüller Nürnberg GmbH", home="https://www.baumueller.com/"); p = dict(url="https://ihk.example/x.pdf", title="Standort Nürnberg")
    assert not ev.about_company("Über 3.000 Mitarbeitende bei MAN am Standort Nürnberg", p, c) and ev.about_company("Baumüller beschäftigt 900 Mitarbeitende in Nürnberg", p, c) and ev.about_company("900 Mitarbeitende in Nürnberg", dict(url="https://www.baumueller.com/de"), c)
    assert ev.about_company("Das Gebäude wird von den rund 150 Beschäftigten bezogen.", dict(url="https://ihk.example/a", title="ASTRUM IT: Neuer Firmensitz"), dict(name="ASTRUM IT GmbH", home="https://astrum-it.de/"))
def test_own_canteen_beats_subsidy():
    assert score.canteen([E("benefit", "", "Hauseigene Kantine mit Essenszuschuss")])[0] == "own or shared canteen" and score.canteen([E("canteen", "", "Kantinenzuschuss")])[0] == "meal subsidy" and score.canteen([E("benefit", "", "Obstkorb")])[0] == "unknown"
def test_career_page_jobs(monkeypatch):
    P = {"https://x.de/": dict(links=[["https://x.de/karriere", "Karriere"]]), "https://x.de/karriere": dict(links=[["https://x.de/j/1", "Office Manager (m/w/d) Nürnberg"], ["https://x.de/j/2", "Entwickler (m/w/d) München"], ["https://x.de/j/3", "Über uns"], ["https://y.de/j/4", "Koch (m/w/d) Nürnberg"]])}
    from engine import fetch; monkeypatch.setattr(fetch, "page", lambda s, u: P.get(u, {}))
    assert [a["title"] for a in jobs.career_page(None, "https://x.de/", places.names("Nürnberg"), False, "2026-12-29")] == ["Office Manager (m/w/d) Nürnberg"] and len(jobs.career_page(None, "https://x.de/", places.names("Nürnberg"), True, "2026-12-29")) == 2
def test_menu_text_is_not_a_person(): assert not ev.local_people([dict(url="https://x.de/about", text="Partner Portal\nLogin zu Ihrem Partnerkonto")], "x.de") and not ok("person", "Eva Muster, x", "Eva Muster Login zu Ihrem Partnerkonto")
def test_search_uses_the_companys_own_town():
    assert ev.search_town(dict(address=dict(town="Erlangen")), "Nürnberg") == "Erlangen" and ev.search_town(dict(address=dict(town="NürnbergGruppe Mit")), "Nürnberg") == "Nürnberg" and ev.search_town({}, "Nürnberg") == "Nürnberg"
def test_article_about_a_closure_is_not_a_size():
    q = "Etwa 320 Beschäftigte sind am Standort Nürnberg tätig."; assert ev.check(F("headcount_local", "320", q), dict(url="https://tz.example/siemens-tochter-macht-dicht", text=q), "Nürnberg")
def test_likely_is_separate_from_fit():
    cfg = run.config(); ev1 = [E("headcount_total", "570", "570 Mitarbeitende"), E("industry", "tech", "Wir entwickeln Software."), E("locations", "20", "20 Standorte") | dict(n=20)]
    a = lambda ev_, **k: score.assess(C(**k), ev_, cfg)
    assert a(ev1, head_office_here=True)["fit"] == "likely" and a(ev1, head_office_here=True)["headcount"] is None and a(ev1)["fit"] == "needs research" and a([E("headcount_total", "80", "80 Mitarbeitende")] + ev1[1:], head_office_here=True)["fit"] == "needs research"
    assert a(ev1 + [E("canteen", "", "eigene Kantine")], head_office_here=True)["fit"] == "has a canteen"
def test_priority_groups():
    cfg = run.config(); e = [E("headcount_total", "1740", "1740 Mitarbeitende"), E("industry", "finance", "Wir sind eine Bank.")]
    g = lambda ev_, **k: score.assess(C(**k), ev_, cfg, T)["group"]; J = [ad(t) for t in ("Controller", "Entwickler", "Buchhalter")]
    assert g(e, ads=J) == "C" and g(e, ads=J[:2]) == "" and g(e, ads=J, head_office_here=True) == "B" and g(e + [E("headcount_local", "120", "120 Mitarbeitende in Nürnberg")]) == "A" and g(e + [E("canteen", "", "eigene Kantine")], ads=J) == "D" and g(e + [E("canteen", "", "Unsere Kantine wird geschlossen")], ads=J) == "C"
def test_hiring_gives_partial_points():
    cfg = run.config(); f = lambda n, e=BASE: score.assess(C(ads=[ad(f"Rolle {i}") for i in range(n)]), e, cfg, T)["points"].get("hiring_growth"); big = [E("headcount_local", "600", "600 Mitarbeitende in Nürnberg"), E("industry", "tech", "Wir entwickeln Software.")]
    assert f(24, big) == 10 and f(30, big) == 20 and f(2, big) is None
def test_backup_search_when_tavily_is_used_up(monkeypatch):
    from engine import search, fetch, llm
    class S: 
        def get(self, *a): return None
        def put(self, k, v): return v
    monkeypatch.setattr(search, "used", lambda: 10**6); monkeypatch.setattr(search, "env", lambda k: "x"); monkeypatch.setattr(llm, "web_search", lambda q: ["https://de.linkedin.com/in/a", "https://a.example/x.pdf", "https://a.example/b", "https://a.example/blocked"])
    monkeypatch.setattr(fetch, "page", lambda s, u: dict(url=u, error="robots.txt does not allow it") if "blocked" in u else dict(url=u, text="120 Mitarbeitende", title="t", date=None))
    assert [p["url"] for p in search.search(S(), "q")] == ["https://a.example/b"]
# --- found by reading the evidence behind the first 80 companies ---
def test_findings_from_reading_the_list(monkeypatch):
    cfg = run.config(); g = lambda q: score.assess(C(), BASE + [E("benefit", "", q) | dict(date="2026-12-20")], cfg, T)["points"].get("new_benefits")
    assert score.canteen([E("canteen", "", "Die zentrale Küche, die Mensa und das Großraumbüro")])[0] == "own or shared canteen"
    assert g("Neue Verwaltungsküche") is None and g("Neu: Zuschuss zum Deutschlandticket") and "workplace_role" not in score.assess(C(ads=[ad("Consultant People Advisory Services")]), BASE, cfg, T)["points"]
    assert not ok("headcount_local", "440", "Die Sparkasse Forchheim beschäftigt 440 Mitarbeiter und unterhält 33 Filialen in Forchheim.", "Forchheim")
    assert score.assess(C(director=dict(name="Investor Relations", role="Managing director", source="x")), BASE, cfg, T)["decision_maker"] is None
def test_facts_from_ad_text(monkeypatch):
    monkeypatch.setattr(jobs, "detail", lambda s, r: dict(stellenangebotsBeschreibung="Wir bieten:\nEssenszuschuss für jeden Arbeitstag\n3 Tage pro Woche im Büro\nObst"))
    r = ev.from_ads(None, C(ads=[ad("Controller")]) | dict(evidence=[]), "Nürnberg"); assert {(x["field"]) for x in r} == {"canteen", "office_days"} and all(x["url"] and x["date"] for x in r)
def test_kitchen_and_field_sales_are_not_signals():
    cfg = run.config()
    q = "Neue Verwaltungsküche\nEinen Snack zwischendurch, auch durch den Magen, gutes Essen"
    assert "new_benefits" not in score.assess(C(), BASE + [E("benefit", "", q) | dict(date="2026-12-20")], cfg, T)["points"]
    assert "new_benefits" not in score.assess(C(), BASE + [E("benefit", "", "Einen Snack zwischendurch, unsere neue Ecke, Essen") | dict(date="2026-12-20")], cfg, T)["points"]
    for q in ("Du bist 4 Tage pro Woche im Außendienst und 1 Tag im Office/Homeoffice.", "4 Tage beim Kunden, 1 Tag Office/Homeoffice"): assert not ok("office_days", "x", q)
    assert ok("office_days", "3 Tage", "Wir arbeiten 3 Tage pro Woche im Büro.")
def test_office_and_hr_roles():
    cfg = run.config(); w = lambda t: score.WORKPLACE(t, cfg)
    for t in ("Recruiter / Talent Acquisition Specialist (m/w/d)", "HR- Specialist (m/w/d) Payroll", "Personalsachbearbeiter (m/w/d)", "Office Manager", "HR Business Partner"): assert w(t), t
    for t in ("Consultant - People Advisory Services", "Werkstudent (m/w/d) HR-Personaladministration", "Ausbildung zum Kaufmann für Büromanagement", "Führungskraft Personalwirtschaftssysteme", "Senior People Lead Software Architecture", "Softwareentwickler Chrome"): assert not w(t), t
# --- found by the Codex review of 20 companies ---
def test_old_local_headcount_is_not_current():
    cfg = run.config(); H = lambda v, q, **k: E("headcount_local", v, q) | dict(date=None) | k; rest = [e for e in BASE if not e["field"].startswith("headcount")]
    a = lambda *x, **c: score.assess(C(**c), rest + list(x), cfg, T)
    assert a(H("75", "75 Mitarbeiter in Nürnberg", date="2017-01-30"))["group"] == "B" and a(H("75", "75 Mitarbeiter in Nürnberg", published="2017-01-30"))["group"] == "B"
    assert a(H("250", "Bis 2019 wächst Paessler auf 250 Mitarbeitende in Nürnberg"))["headcount"] is None and a(H("75", "75 Mitarbeiter in Nürnberg", date="2026-11-01"))["group"] == "A"
def test_one_address_is_not_proof_of_one_office():
    t = [E("headcount_total", "100", "100 Mitarbeiter")]; assert score.worst_case(t, dict(n=1)) is None and score.worst_case(t, dict(n=4))[0] == 22
def test_canteen_on_own_career_pages(monkeypatch):
    P = {"https://a.example/": dict(url="https://a.example/", links=[("https://a.example/karriere", "Karriere")], text=""), "https://a.example/karriere": dict(url="https://a.example/karriere", links=[("https://a.example/job-benefits", "Mehr")], text="Jobs"), "https://a.example/job-benefits": dict(url="https://a.example/job-benefits", links=[], text="Verpflegung: Kantine, frisches Obst, endlos Kaffee")}
    monkeypatch.setattr(ev.fetch, "page", lambda s, u: P.get(u, {}))
    r = ev.find_canteen(None, C() | dict(home="https://a.example/", evidence=[]), "Nürnberg", paid=False); assert score.canteen(r)[0] == "own or shared canteen"
def test_canteen_of_someone_else_is_ignored(monkeypatch):
    monkeypatch.setattr(ev.fetch, "page", lambda s, u: dict(url=u, links=[], text=""))
    from engine import search
    def go(url, title, text, full="Nürnberg"):  # full is what the rest of the page says
        monkeypatch.setattr(search, "food", lambda *a: [dict(url=url, title=title, text=text + "\n" + full)])
        return ev.find_canteen(None, C(name="Bechtle AG") | dict(home="https://www.bechtle.com/", evidence=[]), "Nürnberg")
    assert not go("https://www.essenszuschussvergleich.de/x", "Essenszuschuss Kantine", "Kantine einfach erklärt")
    assert not go("https://www.bechtle.com/b", "Benefits", "In unserem Betriebsrestaurant in Neckarsulm genießt du Gerichte.")
    assert not go("https://ulm.jobs/bechtle", "Bechtle", "Gesundes Essen in den Kantinen.", full="Ulm")
    assert go("https://jobs.bechtle.com/b", "Jobs", "Betriebskantine", full="") and go("https://www.bechtle.com/b", "Benefits", "Hochwertige Kantine") and go("https://jobs.example/bechtle", "Bechtle", "Eigene Kantine")
def test_a_question_about_a_canteen_is_not_an_answer():
    assert score.canteen([E("canteen", "", "Keine Kantine am Standort?"), E("canteen", "", "Frische Mahlzeiten in unserer Kantine")])[0] == "own or shared canteen"
def test_search_widens_only_when_needed(monkeypatch):
    r = dict(id="x", city="Nürnberg", radius=15, limit=2000, found=900, only=None, ranking=[dict(group="A", enough_signals=True)] * 30 + [dict(group="D", enough_signals=True)] * 40)
    assert run.next_radius(r) == 25 and run.next_radius(r | dict(radius=40)) is None and run.next_radius(r | dict(limit=10)) is None
    assert run.next_radius(r | dict(ranking=[dict(group="B", enough_signals=True)] * 50)) is None and run.next_radius(r | dict(only="ASTRUM")) is None
def test_rings_are_followed_inner_first(monkeypatch):
    R = {"a": dict(id="a"), "b": dict(id="b", base="a"), "c": dict(id="c", base="b")}; monkeypatch.setattr(run, "load", lambda i: R[i]); assert run.rings(R["c"]) == ["a", "b", "c"]
def test_a_failing_source_does_not_stop_the_run(monkeypatch):
    S = dict(id="a", raw={}, log=[]); monkeypatch.setattr(run, "load", lambda i: S); monkeypatch.setattr(run, "save", lambda r: r)
    def boom(r): raise TimeoutError()
    r = run._source("map", "map", boom)("a"); assert r["raw"]["map"] == [] and "map source failed" in r["log"][0]
def test_two_runs_in_one_second_get_different_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "path", lambda i: tmp_path / f"{i}.json"); assert len({run.new_id() for _ in range(5)}) == 5
def test_one_company_is_looked_up_by_name(monkeypatch):
    monkeypatch.setattr(run, "save", lambda r: r); monkeypatch.setattr(run, "new_id", lambda: "x"); monkeypatch.setattr(run.identify, "geocode", lambda s, q: True)
    assert run.start("Nürnberg", 5, only=" sepp.med ")["names"] == ["sepp.med"] and run.start("Nürnberg", 5, only="")["names"] is None
def test_career_page_jobs_must_be_open_and_local():
    f = lambda t: jobs.open_here(t, "Nürnberg|Nuremberg")
    assert f("Controller (m/w/d)\nStandort: Nürnberg") and f("Wir suchen in Nürnberg")
    assert not f("Standort: Nürnberg\nWir haben Verstärkung gefunden.") and not f("Controller in München\nMuster GmbH, Hauptstr. 1, 90402 Nürnberg")
def test_head_office_text_does_not_make_a_job_local():
    assert not jobs.open_here("Monteur in Leipzig " + "x " * 300 + "Unser Stammsitz in Nürnberg ist ein technischer", "Nürnberg|Nuremberg")
def test_contacts_need_a_name_and_a_buyer_role():
    from engine import contacts as k
    f = lambda t: [(n, k.kind(r)) for n, r, q in k.people(t)]
    assert f("Erika Beispiel (Personalleitung) Tel. 0 91 63 / 99 83") == [("Erika Beispiel", "HR lead")]
    assert f("DEINE ANSPRECHPARTNERIN: Tina Beispiel\n(Recruiterin)")[-1:] in ([], [("Tina Beispiel", "Recruiting")])
    assert f("Catharina Celikel\nOffice Manager") == [("Catharina Celikel", "Office manager")] and not f("Max Muster\nSoftwareentwickler")
    assert not f("Human Resources\nPersonalabteilung") and not f("Steuerberaterkammer Stuttgart, Vorstand") and not f("Eva Muster, HR Software Consultant")
def test_best_buyer_wins_and_a_chamber_is_no_person():
    cfg = run.config(); p = lambda v: E("person", v, v); a = lambda ev, **c: score.assess(C(**c), BASE + ev, cfg, T)
    r = a([p("Tom Test, Recruiter"), p("Ada Beispiel, Personalleitung")]); assert r["decision_maker"].startswith("Ada") and r["decision_maker_type"] == "HR lead"
    r = a([p("Tom Test, Recruiter")]); assert r["decision_maker_type"] == "Recruiting" and r["second_contact"]
    r = a([p("Ada Beispiel, Personalleitung"), p("Olga Office, Office Managerin")]); assert r["decision_maker"].startswith("Olga")
    assert a([])["decision_maker_type"] == "Managing director" and a([])["second_contact"] is None
    assert a([], director=dict(name="Steuerberaterkammer Stuttgart", role="Managing director", source="x"))["decision_maker"] is None
def test_customers_and_company_names_are_not_contacts(monkeypatch):
    from engine import contacts as k
    text = "Stefan Alber, kaufmännischer Leiter (CFO), Artivion, Inc.\nSpirit Link, Personalabteilung\nEva Beispiel, Personalleitung\nProaktive Monitoring-Agents, HR\nTom Test, Geschäftsführer Spirit Link GmbH"
    monkeypatch.setattr(k.fetch, "page", lambda s, u: dict(url=u, links=[], text=text))
    assert {e["value"].split(",")[0] for e in k.find(None, dict(name="Spirit Link GmbH", home="https://www.spiritlink.de/", ads=[]))} == {"Eva Beispiel", "Tom Test"}
def test_a_found_contact_survives_the_recheck():
    x = dict(name="Muster GmbH", status="confirmed", address={}, evidence=[dict(field="person", value="Eva Muster, Assistenz der Geschäftsführung", quote="Eva Muster Assistenz der Geschäftsführung", url="https://a.example/team", kind="Office or workplace")])
    run.recheck(dict(city="Nürnberg", companies=[x])); assert len(x["evidence"]) == 1
def test_an_undated_copy_of_an_old_number_is_old_too():
    H = lambda **k: E("headcount_local", "85", "85 Mitarbeiter in Fürth") | dict(date=None) | k
    assert len(score.outdated_local([H(date="2018-05-28"), H()])) == 2 and not score.outdated_local([H()])
def test_a_shared_kitchen_is_not_a_canteen():
    assert score.canteen([E("canteen", "", "Das Casino mit der großen Gemeinschaftsküche ist der Marktplatz.")])[0] == "unknown"
def test_company_news_needs_the_company_and_a_real_event():
    from engine import news as n
    assert n.event("Zum 1. Januar 2027 übernimmt Sandata die Mehrheit an Media Secure.", "SanData") and n.event("Reiländer wird ab 2027 Teil der R&H Umwelt", "R & H Umwelt GmbH")
    assert not n.event("MR Datentechnik übernimmt die laufende Wartung Ihrer Firma.", "MR Datentechnik GmbH")
    assert not n.event("Marc Muster hat die Vertriebsleitung der Eberle Controls GmbH übernommen.", "EBERLE Controls GmbH")
    assert not n.event("Bechtle übernimmt die Mehrheit an einer Firma.", "SanData")
    assert n.starts("Zum 1. Januar 2027 übernimmt Sandata", dt.date(2026, 12, 29)) == "2027-01-01" and not n.starts("Am 8. Januar 2026", dt.date(2026, 12, 29))
def test_old_or_undated_news_gets_no_points():
    cfg = run.config(); N = lambda date, starts=None: BASE + [E("news", "company news", "Muster übernimmt eine Firma") | dict(date=date, starts=starts)]
    p = lambda ev: score.assess(C(), ev, cfg, T)["points"].get("company_news", 0)
    assert p(N(T.isoformat())) == 10 and p(N(None)) == 0 and p(N("2024-11-11")) == 0 and p(N(None, "2099-01-01")) == 10
def test_a_company_that_stays_put_has_not_moved():
    q = "Muster GmbH damit an zwei Standorten in Nürnberg ansässig: Während die Holding ihren neuen Sitz bezogen hat, bleibt das Büro weiterhin an seinem bisherigen Standort."
    assert ev.check(dict(field="office_change", value="moved", quote=q), dict(url="https://a.example/news", text=q), "Nürnberg", "", "Nürnberg", "Muster GmbH") == "the company stays where it is"
def test_legal_notice_director_beats_a_quoted_customer_and_divisions_are_not_workplace():
    from engine import contacts as k
    r = score.assess(C(), BASE + [E("person", "Holger Kunde, Geschäftsführer", "Holger Kunde, Geschäftsführer")], run.config(), T); assert "Kunde" not in r["decision_maker"]
    assert k.kind("Bereichsleiterin Gebäude & Entsorgung") is None and k.kind("Facility Managerin") == "Workplace or facility"
def test_hand_checks_stay_in_their_city():
    row = lambda: dict(name="Baker Tilly Holding GmbH Wirtschaftsprüfungsgesellschaft", decision_maker=None, decision_maker_source=None, decision_maker_type="unknown", hand_check=None)
    import csv; name = next(h["company"] for h in csv.DictReader((run.ROOT / "review" / "hand_checks.csv").open()) if h["decision"] == "decision_maker")
    a, b = dict(city="Nürnberg", ranking=[row() | dict(name=name)]), dict(city="Hamburg", ranking=[row() | dict(name=name)]); run.hand_checks(a); run.hand_checks(b)
    assert a["ranking"][0]["decision_maker"] and not b["ranking"][0]["decision_maker"]
def test_two_different_signals_are_the_minimum():
    from engine import export
    cfg = run.config(); K = lambda k, q: E(k, k, q); a = lambda *ev: score.assess(C(), BASE + list(ev), cfg, T)
    B2 = BASE[:2]; a = lambda *ev: score.assess(C(), B2 + list(ev), cfg, T)
    one, two = a(K("food_perks", "Obst for free")), a(K("food_perks", "Obst for free"), K("team_events", "Sommerfest"))
    assert not one["enough_signals"] and two["enough_signals"] and two["score"] == 15 and two["strong_signals"] == 0
    assert [x["score"] for x in export.ordered([one | dict(score=99), two])] == [15, 99] and run.listed(dict(ranking=[one, two])) == 1
def test_supporting_signals_are_about_the_staff():
    from engine import care
    assert set(care.read("- Kostenlose Getränke und Obst\n- Regelmäßige Teamevents\nWir wachsen stetig")) == {"food_perks", "team_events", "states_growth"}
    assert not care.read("Zur Verstärkung unseres Teams suchen wir\nWir organisieren Firmenevents für unsere Kunden\nIndividuell wachsend")
def test_sheet_rows_match_the_csv_columns():
    from engine import export
    r = score.assess(C(), BASE + [E("food_perks", "x", "Obst for free")], run.config(), T); rows = export.table([r], "Nürnberg")
    assert list(rows[0]) == ["city"] + export.COLS and len(export.row(1, r)) == len(export.COLS) and rows[0]["company"] == "Example GmbH" and None not in rows[0].values()
def test_website_changes_count_half_and_shrinking_cancels_growth():
    ch = lambda v: E("change", v, "Then: a. Now: b"); a = lambda *ev: score.assess(C(), BASE[:2] + list(ev), run.config(), T)["points"]
    assert a(ch("new_benefits")) == {"new_benefits": 8} and a(E("states_growth", "x", "Wir wachsen")) == {"states_growth": 5} and a(E("states_growth", "x", "Wir wachsen"), ch("shrinking")) == {}
def test_moved_address_counts_as_an_office_move():
    assert score.assess(C(), BASE[:2] + [E("change", "office_move", "Then: a. Now: b")], run.config(), T)["points"] == {"office_move": 10}
def test_exa_comes_first_and_falls_back(monkeypatch, tmp_path):
    from engine import search; import requests
    class S(dict):
        def get(self, k, days): return dict.get(self, k)
        def put(self, k, v): self[k] = v; return v
    monkeypatch.setattr(search, "env", lambda k: "test" if k == "EXA_API_KEY" else None); monkeypatch.setattr(search, "EXA_LEDGER", tmp_path / "e.json")
    monkeypatch.setattr(search, "exa", lambda q, n, d: [dict(url="u")]); assert search.search(S(), "q") == [dict(url="u")]
    def down(q, n, d): raise requests.ConnectionError()
    monkeypatch.setattr(search, "exa", down); assert search.search(S(), "q") == []
def test_news_must_be_about_this_company():
    from engine import news
    c = dict(website="https://wieland-luft.de", address=dict(town="Baiersdorf"))
    assert not news.ours("https://www.swp.de/x", "Die Ulmer Wieland-Gruppe übernimmt", c, "Nürnberg") and news.ours("https://nn.de/x", "Wieland aus Baiersdorf", c, "Nürnberg") and news.ours("https://wieland-luft.de/news", "", c)
def test_canteen_must_be_for_this_site():
    big = E("headcount_total", "36.000", "36.000 Mitarbeitende"); q = E("canteen", "", "Eigene Kantine"); c = C() | dict(head_office_here=False, address=dict(town="Nürnberg"))
    assert score.canteen([big, q], c)[0].startswith("unknown here") and score.canteen([q], c)[0].startswith("own") and score.canteen([big, q], c | dict(head_office_here=True))[0].startswith("own")
    assert score.canteen([big, E("canteen", "", "Kantine in Nürnberg")], c)[0].startswith("own") and score.canteen([E("canteen", "", "Wir haben eine Kantine direkt vor Ort in Böblingen.")], c)[0] == "unknown"
    assert score.canteen([E("canteen", "", "Betriebs-KITA und -kantine | In Planung")])[0] == "unknown"
    assert score.canteen([E("canteen", "", "Speisen in unseren Kantinen"), E("benefit", "", "Keine Kantine am Standort? - Kein Problem: Pauschalen.")])[0].startswith("own")
def test_founding_year_is_not_a_staff_count():
    from engine import evidence as ev
    r = ev.local_staff([dict(text="Gründung: 1932 Mitarbeiterzahl: 180 Standort: Georgensgmünd")], "Nürnberg", "", "Georgensgmünd"); assert [x["value"] for x in r] == ["180"]
def test_hand_checks_survive_a_changed_name():
    assert run.same("Paessler", "Paessler AG") and run.same("PSD Bank Nürnberg", "PSD Bank Nürnberg eG") and not run.same("Bechtle AG", "Bechtle PLM Deutschland")
def test_company_total_is_not_the_local_size():
    from engine import evidence as ev
    q = "Ein Betrieb mit insgesamt 180 Mitarbeitern umfasst die Fertigung in Donnersdorf und die Entwicklung am Standort in Erlangen"
    assert ev.check(dict(field="headcount_local", value="180", quote=q), dict(text=q, url="https://x.example"), "Nürnberg", "", "Erlangen", "InnoSenT GmbH") == "a company-wide total, not this office"
def test_a_denied_event_is_not_news():
    from engine import news
    assert not news.event("No revenue figures, funding rounds or M&A activity for Heumann Pharma are disclosed.", "Heumann Pharma GmbH") and news.event("Die SPIE Life Science Engineering GmbH übernimmt die nimeg ag, einen Anbieter aus der Schweiz.", "SPIE Life Science Engineering GmbH")
def test_same_job_written_twice_counts_once():
    from engine import jobs; k = jobs.title_key; assert k("Bauleiter (m/w/d) HLS") == k("Bauleiter (m/w/d) HLS Erfahrene in: Vollzeit ") and k("Bauleiter (m/w/d) HLS") != k("Projektleiter (m/w/d) HLS")
def test_news_host_must_match():
    from engine import news
    c = dict(website="https://atlas.de", address=dict(town="Fürth")); assert not news.ours("https://other.example/?ref=atlas.de", "", c) and news.ours("https://www.atlas.de/news", "", c)
def test_more_different_signals_rank_first():
    from engine import export
    x = lambda n, p: dict(group="B", enough_signals=True, signals=[0] * n, score=p, confidence="high", name=str(n)); assert [r["name"] for r in export.ordered([x(3, 35), x(4, 30)])] == ["4", "3"]
def test_confirmed_size_ranks_before_more_signals():
    from engine import export
    x = lambda g, n, ok=True: dict(group=g, enough_signals=ok, signals=[0] * n, score=10 * n, confidence="high", name=g + str(n))
    assert [r["name"] for r in export.ordered([x("D", 5), x("C", 4), x("B", 4), x("A", 1, False), x("A", 2)])] == ["A2", "B4", "C4", "A1", "D5"]
def test_likely_canteen_goes_last_in_its_group_and_shared_lunch_is_no_perk():
    from engine import export, care
    x = lambda n, can: dict(group="A", enough_signals=True, signals=[0] * 3, score=30, confidence="high", name=n, canteen=can)
    assert [r["name"] for r in export.ordered([x("canteen", "likely: own canteen"), x("open", "unknown")])] == ["open", "canteen"]
    assert not [r for r in vars(care).values() if isinstance(r, dict) and "food_perks" in r and r["food_perks"].search("Gemeinsames Mittagessen")]
def test_unknown_postcode_is_not_the_city_centre(monkeypatch):
    from engine import identify as i
    asked = []
    def fake(store, q, ask=None): asked.append(q); return [] if ask else [49.4, 11.1]
    monkeypatch.setattr(i, "geocode", fake); monkeypatch.setattr(i, "_plz", {})
    assert i.geo_plz(None, "90334") == [] and i.geo_plz(None, "90334", dict(street="Ostendstraße 100", town="Nürnberg")) == [49.4, 11.1] and asked == ["plz 90334", "Ostendstraße 100, Nürnberg"]
def test_checked_local_sizes_and_estimates(tmp_path, monkeypatch):
    """A stated number and a worst-case estimate are labelled differently, a canteen company stays in D, and only an unknown size can be lifted this way."""
    monkeypatch.setattr(run, "ROOT", tmp_path); (tmp_path / "review").mkdir()
    (tmp_path / "review" / "hand_checks.csv").write_text("city,company,decision,reason,source,checked_by\n" + "".join(f"X,{c},{d},{r},http://s,me\n" for c, d, r in [("Alpha", "local_size", "180 people here"), ("Beta", "local_estimate", "63 about 700 staff minus 10%"), ("Gamma", "local_size", "500 people here"), ("Delta", "local_estimate", "70 staff"), ("Eps", "local_size", "90 people")]))
    new = lambda n, g, why=(): dict(name=n, group=g, fit="old", fit_reasons=list(why), headcount=None, headcount_label="", headcount_source=None, confidence="low", address=None)
    r = dict(city="X", ranking=[new("Alpha", "B"), new("Beta", "C"), new("Gamma", "D"), new("Delta", "", ["on-site headcount unknown"]), new("Eps", "", ["industry not in the brief", "on-site headcount unknown"])]); run.hand_checks(r)
    a, b, g, d, e = r["ranking"]
    assert (a["group"], a["headcount"], a["headcount_label"]) == ("A", 180, "stated")
    assert (b["group"], b["headcount"]) == ("A", 63) and b["headcount_label"].startswith("estimated, worst case 63: about 700")
    assert (g["group"], g["headcount"]) == ("D", 500)
    assert (d["group"], d["fit"]) == ("A", "yes") and (e["group"], e["headcount"]) == ("", None)
