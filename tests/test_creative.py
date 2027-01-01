"""Build 3. No test calls OpenAI. The drawing tests use the local Chrome."""
import http.client, json, threading
import pytest
from creative import batch, briefing, checks, common, learn, pipeline, providers, render, server, sheet, sound, writer

ADS = {a["id"]: a for a in briefing.ads(briefing.read())}


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    def stop(*a, **k): raise AssertionError("a test tried to spend money")
    monkeypatch.setattr(providers.requests, "post", stop)


def ad(**k): return dict(ADS["nuernberg-stelle-image"], copy={}, **k)
def joke(de, en="x"): return dict(j=dict(text=de, en=en, kind="joke"))
def why(de, **k): return " ".join(r for _, r in checks.words(ad(**k) if k else ad(), joke(de)))


# --- money
def test_limit_is_checked_before_the_call(tmp_path):
    l = common.Ledger(tmp_path / "s.json", 0.05); l.reserve("a", 0.04, "x")
    with pytest.raises(common.SpendLimit, match="Build 3"): providers.openai_picture("p", "1024x1024", tmp_path / "a.png", ledger=l)
    assert l.spent() == 0.04 and not (tmp_path / "a.png").exists()


def test_own_ledger(): assert common.Ledger().path != common.b2.Ledger().path and common.Ledger().limit == 3.0


def test_a_failed_answer_keeps_the_reserve(tmp_path):
    l = common.Ledger(tmp_path / "s.json", 1)
    with pytest.raises(AssertionError): providers.openai_text("checker", "hi", {}, 100, l)
    assert l.spent() > 0


def test_a_used_up_key_is_said_plainly_without_ids(tmp_path, monkeypatch):
    class R: ok, status_code, text = False, 429, "api_key_spend_limit_exceeded key_SECRET org-1"
    monkeypatch.setattr(providers.requests, "post", lambda *a, **k: R()); monkeypatch.setattr(pipeline, "OUT", tmp_path); monkeypatch.setattr(pipeline, "DATA", tmp_path); l = common.Ledger(tmp_path / "s.json", 1)
    r = pipeline.run(briefs=server.single(dict(mode="single", persona="IT", angle="a", layout="words", format=server.STORY)), ledger=l); assert len(r) == 1 and "used up" in r[0]["reasons"][0] and "SECRET" not in str(r) and l.spent() == 0


# --- words
def test_all_given_texts_pass():
    for a in ADS.values(): assert checks.brief(a) + checks.words(a, briefing.words(a), briefing.post_text(a)) == [], a["id"]


def test_bad_brief_is_stopped_before_anything_is_spent(tmp_path):
    bad = next(briefing.ads(briefing.read(common.HERE / "briefs_bad.yaml")))
    r = pipeline.make(None, bad, tmp_path, common.Ledger(tmp_path / "s.json", 1), [], [bad])
    assert r["state"] == "blocked by checks" and "quote or review" in r["reasons"][0] and r["usd_text"] == 0


@pytest.mark.parametrize("text,reason", [("Unsere Kunden lieben es.", "customer"), ("Jetzt 20 Prozent Rabatt.", "discount"), ("Das spart euch Zeit.", "effect"), ("Schon 300 Teams.", "customer"), ("Lecker und gesund.", "food claim"), ("Start im Januar.", "launch date"), ("Steuerfrei essen.", "tax"),
    ("Haben Sie Hunger?", "Sie instead"), ("Ist das Ihr Tisch?", "Sie instead"), ("Hast du Hunger?", "du instead"), ("Um 17 Uhr.", "number 17"), ("Bechtle isst mit.", "lead list")])
def test_refused_words(text, reason): assert reason in why(text)


@pytest.mark.parametrize("text", ["Wir suchen: Mittagessen (m/w/d)", "Zwischen 12 und 1 hat sie gearbeitet.", "Ihr entscheidet.", "Eure Mikrowelle", "Belastbar, auch dienstags."])
def test_allowed_words(text): assert why(text) == ""


def test_a_changed_fact_is_refused():
    w = dict(fact_choice=dict(text="Jede Person wählt aus 30 Gerichten.", en="", kind="fact")); assert "changes a product fact" in checks.words(ad(), w)[0][1]


def test_facts_come_from_build_2_in_ihr_form():
    assert briefing.fact("what") == common.b2.SETTINGS["product_facts"]["what"]["de"] and briefing.fact("subsidy").startswith("Euer Unternehmen")


def test_another_city_needs_no_code():
    b = briefing.read(); b["city"] = "Hamburg"; a = next(briefing.ads(b, "werbedeutsch-document")); w = briefing.words(a); post = briefing.post_text(a)
    assert "Hamburg" in post and "Start in" not in post and "Nürnberg" not in post + " ".join(x["text"] for x in w.values()) and "Hamburg" in w["soon"]["text"] and checks.words(a, w, post) == []


def test_example_sum_is_right():
    c = {k: v[0] for k, v in ADS["nuernberg-zuschuss-document"]["copy"].items()}; n = lambda s: float(s.replace(" €", "").replace(",", "."))
    assert n(c["ex_people"]) * n(c["ex_days"]) * n(c["ex_each"]) == n(c["ex_total"]) and "erfunden" in c["example"]


@pytest.mark.parametrize("claim", ["Wir liefern auch der Spätschicht.", "Bei uns isst auch die Spätschicht.", "Endlich Essen für die Spätschicht.", "Lieferung auch abends"])
def test_a_joke_cannot_promise_what_the_facts_do_not_say(claim): assert "only the fact list may" in why(claim)
def test_formatting_signs_are_refused(): assert "formatting" in why("~~Für alle~~ Kein Mittagessen.") and "line break" in why("Eins.\nZwei.")
def test_a_joke_about_the_same_problem_is_fine(): assert why("Für die Spätschicht ist noch Senf da.") == ""


def test_a_refused_hook_does_not_win(monkeypatch):
    seen = []
    def text(role, prompt, *a, **k): seen.append(prompt); return dict(hooks=[dict(de="Wir liefern abends.", en="x"), dict(de="Für die Spätschicht ist noch Senf da.", en="x")]) if role == "writer" else dict(order=[0], reason="r")
    monkeypatch.setattr(writer, "use", lambda kind: text); best, _ = writer.hooks(ad(), None, "A job advert."); assert "Senf" in best[0] and all("A job advert." in p for p in seen)


# --- pages
@pytest.mark.parametrize("name,like", [("chat", "zwiebeln-image"), ("jobad", "stelle-image"), ("sheet", "zuschuss-image"), ("datasheet", "werbedeutsch-image")])
def test_every_form_works_in_every_colour(tmp_path, name, like):
    a = ADS["nuernberg-" + like]; w = briefing.words(a)
    with render.Studio() as s:
        for c in ("pink", "lime", "green", "red"):
            data = dict(pipeline.BOOK[name]["image"].get("data") or {}, palette=c, city=a["city"]); assert checks.pages("square", s.png(name, "image", w, data, tmp_path / f"{c}.png"), w=w) == [], c


def box(**k): return dict(text="Hallo", px=40, weight=700, color="rgb(0,0,0)", x=100, y=400, w=200, h=40, over=0, contrast=10, joke=False) | k
@pytest.mark.parametrize("size,change,reason", [("square", dict(over=9), "does not fit"), ("square", dict(px=12), "too small"), ("square", dict(contrast=2), "hard to read"), ("tall", dict(y=1500), "buttons"), ("tall", dict(y=20), "buttons")])
def test_page_checks(size, change, reason): assert reason in checks.pages(size, [box(**change)], ())[0]


def test_overlapping_texts():
    two = [box(), box(text="Welt", y=410)]; assert "overlap" in checks.pages("square", two, ())[0] and checks.pages("tall", two, (), still=False) == []


def test_missing_ai_label():
    w = briefing.words(ad()); assert "missing: Mit KI erstellt" in checks.pages("square", [box()], ("ai",), w)


def test_the_browser_finds_text_that_is_too_long(tmp_path):
    a = ADS["nuernberg-stelle-image"]; w = briefing.words(a); data = dict(pipeline.BOOK["jobad"]["image"]["data"], palette="lime")
    with render.Studio() as s:
        assert checks.pages("square", s.png("jobad", "image", w, data, tmp_path / "a.png"), w=w) == []
        w["hook"] = dict(w["hook"], text="Mittagessensbeauftragtenstellvertretung"); bad = checks.pages("square", s.png("jobad", "image", w, data, tmp_path / "b.png"), w=w)
    assert any("does not fit" in b for b in bad) and checks.files("image", [tmp_path / "a.png"]) == []


def test_contrast(): assert round(render.contrast("rgb(0, 0, 0)", (255, 255, 255))) == 21 and round(render.contrast("color(srgb 0 0 0)", (255, 255, 255))) == 21


def test_similar_ads_are_refused():
    o = [dict(id="o", idea="x", hook="Wir suchen: Mittagessen", print=0b1111)]
    assert len(checks.too_similar(ad(), "Wir suchen: Mittagessen!", 0b1110, o)) == 2 and checks.too_similar(ad(), "Schon wieder Fisch.", 2 ** 40 - 1, o) == []


# --- any brief: big words as carousel, notice and video
STORY = {k: [v, "x"] for k, v in dict(l1="Donnerstags fehlen neun Gabeln", l2="Freitags fehlen elf Gabeln.", l3="Montags fehlt die Schublade.", turn="Die Besteckschublade ist verreist.", kicker="Aushang, Besteckschublade", signed="Eure leere Besteckschublade", intro="Liebe Kolleginnen und Kollegen, wir bitten um Hinweise zum Verbleib der Gabeln, zuletzt gesehen in der Teeküche.").items()}
def story(**k): return dict(ads_one(), layout="words", hook=["Hat jemand die guten Gabeln aus der Küche gesehen?", "x"], copy=dict(STORY), **k)
def ads_one(): return dict(ADS["nuernberg-stelle-image"])


def test_longest_words_fit_in_every_colour(tmp_path):
    w = briefing.words(story()); book = pipeline.BOOK["words"]; cue, bad = briefing.timing(book["video"]["timing"], w); assert bad == []
    with render.Studio() as s:
        for c in ("pink", "lime", "green", "red"):
            for pg, size in (("c1", "square"), ("c2", "square"), ("c3", "square"), ("c4", "square"), ("hung", "square"), ("a4", "a4")):
                assert checks.pages(size, s.png("words", pg, w, dict(palette=c, qr=pipeline.segno.make("x").png_data_uri()), tmp_path / "x.png", scale=2 if pg == "a4" else 1), ("ai", "brand") if pg != "a4" else (), w) == [], (c, pg)
            p = s.open("words", "video", w, dict(cue, palette=c))
            for a, b, _ in cue["captions"] + [[cue["seconds"] - 1, cue["seconds"], ""]]: p.evaluate(f"seek({(a + b) / 2})"); assert checks.pages("tall", s.measure(p), ("ai", "brand"), w, still=False) == [], (c, a)
            p.context.close()


def test_timing_follows_the_length_of_the_text():
    plan = pipeline.BOOK["words"]["video"]["timing"]; w = briefing.words(story()); cue, _ = briefing.timing(plan, w)
    stay = {k: b - a for a, b, k in cue["captions"]}; assert 10 <= cue["seconds"] <= 15.05 and stay["hook"] > stay["l3"] and cue["captions"][-1][1] == cue["beats"]["end"]
    short = briefing.words(story() | dict(hook=["Leer.", "x"], copy={k: ["Leer.", "x"] for k in STORY})); assert briefing.timing(plan, short)[0]["seconds"] >= 10
    far = briefing.words(story() | dict(copy=STORY | dict(l2=["wort " * 40, "x"]))); assert briefing.timing(plan, far)[1][0][0] == "l2"


def test_one_brief_three_formats_one_story(tmp_path, monkeypatch):
    asked = []
    def made(s, ad, dest, *a): asked.append((ad["format"], ad["hook"], sorted(pipeline.missing(ad)))); ad["hook"] = ad["hook"] or ["H", "h"]; ad["copy"] |= {k: STORY[k] for k in pipeline.missing(ad)}; return dict(id=ad["id"], idea=ad["idea"], state="passed", files=[], reasons=[], usd_pictures=0)
    monkeypatch.setattr(pipeline, "OUT", tmp_path); monkeypatch.setattr(pipeline, "DATA", tmp_path); monkeypatch.setattr(pipeline, "make", made); shown = []; monkeypatch.setattr(pipeline.gallery, "write", lambda d, r, m, a: shown.append(len(r)))
    order = dict(mode="single", persona="IT", angle="a", layout="words", format=server.STORY)
    for _ in 1, 2: pipeline.run(briefs=server.single(order), ledger=common.Ledger(tmp_path / "s.json", 1)); monkeypatch.setattr(server.time, "strftime", lambda f: "later")
    assert asked[0] == ("carousel", None, ["l1", "l2", "l3", "turn"]) and asked[1] == ("notice", ["H", "h"], ["intro", "kicker", "signed"]) and asked[2] == ("video", ["H", "h"], []) and shown == [3, 6]


# --- what only a person can decide
@pytest.mark.parametrize("angle,hook", [("Die Spätschicht geht leer aus", "Wir suchen: Mittagessen für die Spätschicht (m/w/d)"), ("Schichtbetrieb", "Mittagessen: Frühschicht ja, Spätschicht nein"), ("Lunch for people in the home office", "Wer kocht?"), ("Frühstück im Büro", "Leer."), ("Essen um 20 Uhr", "Leer."), ("Vegane Kollegin", "Leer.")])
def test_what_the_facts_do_not_cover_goes_to_a_person(angle, hook): a = ad() | dict(angle=angle, hook=[hook, "x"]); assert "does not say whether" in checks.undecided(a, briefing.words(a))[0]
def test_the_planned_ads_need_nobody():
    for a in ADS.values(): assert checks.undecided(a, briefing.words(a)) == [], a["id"]
@pytest.mark.parametrize("text", ["Feierabend.", "Eine Geschichte vom Nachtisch.", "Das Lagerfeuer im Kopierraum", "Um 12 Uhr ist die Küche voll."])
def test_words_that_only_look_like_it(text): assert checks.undecided(ad() | dict(angle="a"), joke(text)) == []


def test_a_person_can_approve_what_no_program_may_pass():
    r = REC | dict(state=pipeline.DECIDE, reasons=["late shift"]); out, st = sheet.rows([r], [], {}); assert out[0]["state"] == "a person must decide" and out[0]["check_result"].startswith("A PERSON MUST DECIDE: late")
    assert sheet.rows([r], [out[0] | dict(decision="approve")], st)[0][0]["state"].startswith("approved")


# --- second try
def test_one_second_try_then_set_aside(tmp_path, monkeypatch):
    calls = []
    def texts(ad, about, slots, ledger, complaints=()): calls.append(list(complaints)); return {k: ["Lecker", "x"] for k in slots}
    monkeypatch.setattr(writer, "texts", texts)
    r = pipeline.make(None, ad(), tmp_path, common.Ledger(tmp_path / "s.json", 1), [], [ad()])
    assert len(calls) == 2 and not calls[0] and "food claim" in calls[1][0] and r["state"] == "blocked by checks"


def test_a_crash_keeps_the_earlier_version(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "OUT", tmp_path); monkeypatch.setattr(pipeline, "DATA", tmp_path); d = tmp_path / "nuernberg-01"; d.mkdir(); (d / "nuernberg-stelle-image.png").write_text("old")
    common.save(d / "batch.json", [dict(id="nuernberg-stelle-image", state="passed")])
    monkeypatch.setattr(pipeline, "make", lambda *a: 1 / 0); monkeypatch.setattr(pipeline.gallery, "write", lambda *a: None)
    pipeline.run("stelle-image", ledger=common.Ledger(tmp_path / "s.json", 1)); assert (d / "nuernberg-stelle-image.png").read_text() == "old"


def test_costs_belong_to_one_ad_and_add_up(tmp_path):
    a, b = common.Ledger(tmp_path / "s.json", 1), common.Ledger(tmp_path / "s.json", 1); a.ad, b.ad = "x/a", "x/b"          # two runs at the same time
    a.reserve("1", .5, "m"); b.reserve("2", .4, "m"); a.settle("1", .01); b.settle("2", .02); b.ad = None; b.reserve("3", .1, "picture"); b.settle("3", .05)
    recs = [dict(id="a", usd_pictures=.02), dict(id="b", usd_pictures=.02)]; parts, total = pipeline.money("x", recs, a)
    assert (a.cost("x/a"), a.cost("x/b")) == (.01, .02) and all(v >= 0 for v in parts.values()) and round(sum(parts.values()), 6) == total == .08


def test_the_offer_has_one_name():
    w = [t["text"] for a in ADS.values() for t in briefing.words(a).values()]; assert not [t for t in w if "Probeessen" in t] and briefing.fact("tasting") == "Wir bieten einen kostenlosen Test-Lunch an."


# --- sheet
REC = dict(id="a", idea="i", persona="p", format="image", state="passed", reasons=[], files=["a.png"], version="1", usd_text=0.001, usd_pictures=0)
def test_decision_and_notes_are_never_overwritten():
    out, st = sheet.rows([REC], [], {}); assert out[0]["decision"] == "to review"
    row = out[0] | dict(decision="approve", my_notes="gut"); out, st = sheet.rows([REC], [row], st)
    assert out[0]["state"].startswith("approved, not published") and not {"decision", "my_notes"} & set(out[0])
    row |= out[0]; assert sheet.rows([REC], [row], st)[0] == []
    out, st = sheet.rows([REC | dict(version="2")], [row], st); assert "changed after your decision" in out[0]["state"] and "decision" not in out[0]


def test_blocked_ad_cannot_be_approved():
    r = REC | dict(state="blocked by checks", reasons=["x"]); out, st = sheet.rows([r], [], {}); assert sheet.rows([r], [out[0] | dict(decision="approve")], st)[0] == []


# --- learning
def rows_(**k): return [dict(data="SIMULATED", id=n, idea=n, persona="p", format="image", spend_eur=100, clicks=50, signups=s, qualified_leads=l) for n, (s, l) in k.items()]
def test_rank_by_leads(): r = learn.rank(rows_(a=(20, 10), b=(30, 5))); assert r["measure"].endswith("lead") and r["ranked"][0]["name"] == "a"
def test_rank_falls_back_to_signups(): r = learn.rank(rows_(a=(20, 10), b=(30, 2))); assert r["measure"].endswith("sign-up") and r["ranked"][0]["name"] == "b"
def test_thin_data_is_not_ranked(): r = learn.rank(rows_(a=(20, 10), b=(3, 3))); assert [x["name"] for x in r["too_thin"]] == ["b"] and len(r["ranked"]) == 1
def test_results_must_say_what_they_are(): assert all(r["data"] == "SIMULATED" for r in learn.results())


def test_nothing_is_made_without_approval(tmp_path, monkeypatch):
    f = tmp_path / "p.yaml"; f.write_text("batch: n\ntitle: t\nproposals: [{approved: false, brief: a}, {approved: 'yes please', brief: b}, {approved: true, brief: c}]"); monkeypatch.setattr(learn, "PROPOSALS", f)
    assert learn.approved()["briefs"] == ["c"]


# --- service
@pytest.fixture(scope="module")
def web():
    s = server.http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler); port = s.server_address[1]; server.HOSTS.add(f"127.0.0.1:{port}")
    threading.Thread(target=s.serve_forever, daemon=True).start()
    def ask(method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", port); c.request(method, path, json.dumps(body) if body is not None else None, {k.replace("_", "-"): v for k, v in head.items()}); r = c.getresponse(); return r.status, r.read()
    yield ask
    s.shutdown()


@pytest.mark.parametrize("path", ["/.env", "/../.env", "/nuernberg-01/../../../.env", "/nuernberg-01/%2e%2e/%2e%2e/.env", "/nuernberg-01/set-aside/a.png", "/nuernberg-01/batch.json", "/bad-brief-test/gallery.html"])
def test_nothing_else_is_shown(web, path): assert web("GET", path)[0] == 404


def test_other_websites_are_refused(web):
    assert web("GET", "/", Host="evil.example")[0] == 403 and web("POST", "/make", {})[0] == 403 and web("POST", "/make", {}, X_Creative="n8n", Origin="https://evil.example")[0] == 403


@pytest.mark.parametrize("order", [dict(mode="x"), dict(mode="batch", only="../x"), dict(mode="single", angle="a", layout="letter", format="notice"), dict(mode="single", angle="", layout="jobad", format="image"), dict(mode="single", angle="a", layout="jobad", format="image", city="Atlantis")])
def test_bad_orders(web, order): assert web("POST", "/make", order, X_Creative="n8n")[0] == 400


# --- the automatic run
def small(tmp_path, monkeypatch, *formats, limit=1.0):
    """A run of a few briefs in its own folders. Text and pictures come from the free rehearsal; the ledger is a throw-away one."""
    from creative import dry
    for m in (batch, pipeline): monkeypatch.setattr(m, "OUT", tmp_path / "out"); monkeypatch.setattr(m, "DATA", tmp_path)
    monkeypatch.setitem(providers.TABLE["text"], "dry", dry.text); monkeypatch.setitem(providers.TABLE["picture"], "dry", dry.picture)
    for k in ("text", "picture"): monkeypatch.setitem(providers.P[k], "use", "dry")
    monkeypatch.setattr(dry, "FAULTS", 10 ** 9)
    b = dict(batch="t", title="t", briefs=[dict(buyer="Office manager", angle="Lunch is missing.", hook=h, format=f, city="Nürnberg") for f, h in formats])
    p = tmp_path / "b.yaml"; p.write_text(json.dumps(b)); return p, common.Ledger(tmp_path / "s.json", limit)


def test_the_run_has_30_briefs_in_the_agreed_mix():
    from collections import Counter
    b = batch.read()["briefs"]
    assert Counter(x["format"] for x in b) == dict(image=9, carousel=7, document=4, video=3, audio=3, notice=3, chat=1) and len({x["angle"] for x in b}) == 10


@pytest.mark.parametrize("extra", [dict(copy="x"), dict(picture="x"), dict(timing="x")])
def test_a_brief_cannot_carry_finished_work(tmp_path, extra):
    p = tmp_path / "b.yaml"; p.write_text(json.dumps(dict(batch="t", briefs=[batch.read()["briefs"][0] | extra])))
    with pytest.raises(ValueError, match="exactly"): batch.read(p)


def test_every_format_can_be_written_by_the_engine(): assert all(batch.forms(f) for f in common.SETTINGS["formats"])
def test_hooks_of_the_run_break_no_rule(): assert not [r for a in batch.ads(batch.read(), "t") for r in checks.brief(a)]
def test_copied_line_is_found(): assert checks.copied(dict(a="Ich nehme einfach das von Kollege 3!"), [("x", "Ich nehme einfach das von Kollege 3.")])
def test_five_words_in_a_row_are_found(): assert checks.copied(dict(a="Gestern sagte er: Zählt Schalotte als Ziebel und Lauch auch"), [("x", "Zählt Schalotte als Ziebel und sonst nichts")])
def test_new_and_very_short_lines_are_fine(): assert not checks.copied(dict(a="Ich auch.", b="Der Drucker isst allein."), [("x", "Ich auch."), ("x", "Die Tasse sucht Anschluss.")])
def test_only_short_samples_reach_the_writer(): assert 0 < len(batch.tone()) <= common.SETTINGS["auto"]["tone_samples"] and max(map(len, batch.tone())) < 48
def test_spoken_numbers(): assert sound.say("12:04 Lunch, 25 km") == "zwölf Uhr vier Lansch, fünfundzwanzig Kilometer"


def test_stop_and_resume_pays_once(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("image", "Wer hat Hunger?"), ("carousel", "Der Tisch ist leer."))
    s = batch.run(p, ledger=l); assert s["briefs"] == 2 and s["not_made_yet"] == 0 and s["failed"] == 0
    paid = l.spent(); n = len(l.entries()); assert batch.run(p, ledger=l)["passed"] == s["passed"] and (l.spent(), len(l.entries())) == (paid, n)          # finished ads are kept
    f = tmp_path / "out" / "t" / "batch.json"; f.write_text("[]"); batch.run(p, ledger=l)
    assert (l.spent(), len(l.entries())) == (paid, n)          # even if the ads are lost, no answer and no picture is paid twice


def test_the_run_stops_before_the_limit_and_goes_on_later(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("carousel", "Wer hat Hunger?"), ("notice", "Der Tisch ist leer."), limit=0.042)
    s = batch.run(p, ledger=l); assert s["stopped"] and s["not_made_yet"] >= 1 and l.spent() <= 0.042
    s = batch.run(p, ledger=common.Ledger(tmp_path / "s.json", 1)); assert not s["stopped"] and s["not_made_yet"] == 0


# --- found by the Codex review, 30 December
@pytest.mark.parametrize("de", ["Bella&Bona kostet 7,90 Euro pro Team.", "Bella und Bona steht um zwölf vor der Tür.", "Für euer Team kostet das Mittagessen nur sieben Euro."])
def test_company_and_price_in_ai_text(de): assert checks.company(dict(j=[de, "x"]))


def test_allowed_phrase_does_not_open_the_english():
    w = dict(punch=dict(text="Aber jeden Tag? Klar.", en="We bring lunch every day, guaranteed.", kind="joke")); assert checks.words(ad(allowed_phrases=["Aber jeden Tag?"]), w)


@pytest.mark.parametrize("hook", ["&nbsp;", "Lunch ist t&auml;glich da.", "?!", "Bella&Bona ist da."])
def test_typed_hook_is_checked_before_paying(hook): assert checks.brief(ad() | dict(hook=[hook, hook]))
def test_example_post_cannot_be_copied(): assert checks.copied(dict(p="Es fing mit einer einfachen Frage an."), batch.examples())
def test_no_ad_passes_without_the_ai_look(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("image", "Wer hat Hunger?")); s = batch.run(p, ledger=l, ai=False); assert (s["passed"], s["a_person_must_decide"]) == (0, 1)


def test_lost_files_are_made_again_without_paying(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("notice", "Wer hat Hunger?")); batch.run(p, ledger=l); paid = l.spent(); d = tmp_path / "out" / "t"
    [f.unlink() for f in d.glob("01-*")]; s = batch.run(p, ledger=l); assert s["not_made_yet"] == 0 and list(d.glob("01-*")) and l.spent() == paid


def test_again_pays_for_one_ad_only(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("image", "Wer hat Hunger?"), ("notice", "Der Tisch ist leer.")); batch.run(p, ledger=l)
    f = tmp_path / "auto" / "t.json"; other = {k for k, v in common.load(f, {}).items() if v["ad"].endswith("notice")}; one = next(a["id"] for a in batch.ads(batch.read(p), "t"))
    n = len(l.entries()); batch.run(p, ledger=l, again=one); assert other and other <= set(common.load(f, {})) and len(l.entries()) > n
    with pytest.raises(SystemExit): batch.run(p, ledger=l, again="nobody")


def test_a_second_start_is_refused(tmp_path, monkeypatch):
    import fcntl
    p, l = small(tmp_path, monkeypatch, ("image", "Wer hat Hunger?"))
    with open(tmp_path / "run-t.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        with pytest.raises(batch.Busy, match="already"): batch.run(p, ledger=l)


def test_reserve_covers_a_token_per_byte(tmp_path, monkeypatch):
    l = common.Ledger(tmp_path / "s.json", 1)
    with pytest.raises(AssertionError): providers.openai_text("writer", "ä" * 5000, {}, 1000, l)
    e = next(iter(l.entries().values())); assert e["usd"] >= (10000 * 2 + 1000 * 10) / 1e6 and not e["settled"]          # the call broke off, so the money stays set aside


def test_rehearsal_never_reaches_the_sheet(monkeypatch):
    monkeypatch.setattr(server, "load", lambda p, d: [dict(id=p.parent.name)]); got = server.for_sheet()
    assert not [r for r in got if r["id"].endswith("-dry")] and "by hand" in got[0]["notes"][0]


def test_form_defaults_and_wish(): b = next(iter(server.single(dict(angle="a", wish="Spätschicht"))["ideas"].values())); assert b["wish"] == "Spätschicht" and len(b["ads"]) == 3
def test_unknown_colour(): pytest.raises(ValueError, server.single, dict(angle="a", palette="gold"))


def test_every_form_of_the_run_is_readable_in_every_colour(tmp_path):
    """A colour the checks refuse cannot be repaired by the writer, so no form may have one. All still forms, all four colours."""
    from creative import dry
    bad = []; hooks = {"a": "Neues Büro. Neue Küche. Und mittags?"}; pic = tmp_path / "p.png"; monkey = common.Ledger(tmp_path / "s.json", 9); dry.picture("x", "1024x1024", pic, ledger=monkey)
    with render.Studio() as s:
        for f in ("image", "carousel", "document", "notice", "chat"):
            for name in batch.forms(f):
                for c in common.SETTINGS["auto"]["colours"]:
                    a = next(x for x in batch.ads(dict(briefs=[dict(buyer="HR", angle="a", hook=hooks["a"], format=f, city="Nürnberg")]), "t")) | dict(layout=name, palette=c, picture=str(pic)); a["fixed_keys"] = set(x := pipeline.fixed(a))
                    a["copy"] = x | {k: [dry.filler(k + c, v["max"]), "x"] for k, v in pipeline.slots(a).items() if k not in x}; d = tmp_path / f"{f}{name}{c}"; d.mkdir(); t = d / "t"; t.mkdir()
                    bad += [(f, name, c, r) for r in pipeline.draw(s, a, briefing.words(a), d, t)[1] if "contrast" in r]
    assert not bad


def test_unapproved_ads_wait_and_cost_nothing_twice(tmp_path, monkeypatch):
    p, l = small(tmp_path, monkeypatch, ("audio", "Wer hat Hunger?"), ("image", "Der Tisch ist leer."), ("notice", "Die Tasse ist weg."))
    monkeypatch.setattr(batch, "on_hold", lambda what: True); real = batch.options
    monkeypatch.setattr(batch, "options", lambda ad, *a: {"scene": pipeline.BOOK["scene"]} if ad["format"] == "image" else real(ad, *a))
    s = batch.run(p, ledger=l); assert (s["passed"], s["not_made_yet"], s["failed"]) == (1, 2, 0) and not [k for k in l.entries() if k.startswith("picture")]
    assert "2 ads wait" in (tmp_path / "out" / "t" / "gallery.html").read_text(); n = len(l.entries()); batch.run(p, ledger=l); assert len(l.entries()) == n          # asking again costs nothing
    monkeypatch.setattr(batch, "on_hold", lambda what: False); monkeypatch.setattr(batch, "options", real); s = batch.run(p, ledger=l)
    assert (s["passed"], s["not_made_yet"]) == (3, 0); assert sum(x.get("ad", "").endswith("image") and k.startswith("writer") for k, x in l.entries().items()) == 2          # one plan, one text


def test_nothing_is_approved_without_raman(): assert batch.on_hold("look") is not common.SETTINGS["auto"]["look_approved"] and batch.on_hold("voices") is not common.SETTINGS["auto"]["voices_approved"]


# --- the link
@pytest.mark.parametrize("who, want", [("Finance", "finance"), ("CFO", "finance"), ("HR", "hr"), ("HR lead", "hr"), ("People & Culture", "hr"), ("Managing director", "management"), ("Geschäftsführerin", "management"), ("Office manager", None), ("Workplace manager", None), ("Procurement", None), ("Sales people", None)])
def test_link_opens_the_right_version(who, want):
    from urllib.parse import parse_qs, urlparse
    u = urlparse(briefing.link(ad(persona=who, id="x", batch="b"), "print")); q = parse_qs(u.query)
    assert u.netloc == "lunch-planer-nuernberg.vercel.app" and q["utm_source"] == ["print"] and q["utm_campaign"] == ["b"] and q["utm_content"] == ["x"] and q.get("for") == ([want] if want else None)


def test_other_city_does_not_lead_to_the_nuremberg_page(): a = ad() | dict(city="Hamburg"); assert "nuernberg.vercel" not in briefing.link(a) and briefing.words(a)["link_text"]["text"] == "bellabona.com"
@pytest.mark.parametrize("de", ["Mehr auf www.lunch.de", "Schaut auf bellabona.com vorbei."])
def test_ai_cannot_write_an_address(de): assert checks.company(dict(j=[de, "x"]))


def test_printed_notices_carry_the_address(tmp_path):
    from creative import dry
    with render.Studio() as s:
        for name in ("words", "jobad"):
            a = next(batch.ads(dict(briefs=[dict(buyer="HR", angle="a", hook="Wir suchen: Mittagessen (m/w/d)", format="notice", city="Nürnberg")]), "t")) | dict(layout=name); a["fixed_keys"] = set(x := pipeline.fixed(a))
            a["copy"] = x | {k: [dry.filler(k, v["max"]), "x"] for k, v in pipeline.slots(a).items() if k not in x}; t = tmp_path / name / "t"; t.mkdir(parents=True)
            _, bad, said, _, _ = pipeline.draw(s, a, briefing.words(a), tmp_path / name, t); assert not bad and "lunch-planer-nuernberg" in said and ".vercel.app" in said


def test_the_form_starts_the_automatic_run(monkeypatch):
    ran = []; monkeypatch.setattr(server.batch, "run", lambda: ran.append(1)); monkeypatch.setattr(server, "load", lambda p, d: [dict(id=p.parent.name)])
    assert server.make(dict(mode="batch")) == [dict(id="nuernberg-30")] and ran == [1]


def test_an_ad_that_failed_early_does_not_stop_the_others():
    a = next(batch.ads(batch.read(), "x")); early = {"z": dict(id="z", idea=a["idea"], format=a["format"], state="failed")}
    assert batch.options(a, early, [a]) == batch.options(a, {}, [a])


def test_a_picture_text_without_a_picture_is_ignored(monkeypatch, tmp_path):
    a = next(batch.ads(batch.read(), "x")); monkeypatch.setattr(batch.writer, "plan", lambda *x: dict(layout="words", hook_en="h", reason="r", picture="a sign that says steht"))
    assert batch.planned(a, {"words": ("about", False)}, None, tmp_path)[0]["picture"] == ""


def test_a_form_is_only_offered_where_it_fits():
    every = list(batch.ads(batch.read(), "x")); pick = lambda idea, fmt: batch.options(next(a for a in every if a["idea"].startswith(idea) and a["format"] == fmt), {}, every)
    assert "datasheet" in pick("unser-angebot", "document") and "datasheet" not in pick("neues-buero", "document")
    assert set(pick("diese-schale", "image")) == {"scene"}          # "this bowl" has to be seen
