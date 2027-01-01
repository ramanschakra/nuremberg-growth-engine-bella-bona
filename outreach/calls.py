"""What a call may leave behind. The voice model can only ask; the rules here decide what is recorded."""
import datetime as dt, difflib, re
from .common import DATA, SETTINGS, load, now, save

C = SETTINGS["call"]
FOLDER = DATA / "calls"
YES = r"(?i)\b(ja|jawohl|gern|gerne|passt|einverstanden|genau|in ordnung|okay|ok|machen wir|klingt gut|perfekt|abgemacht|richtig|stimmt|eintragen)\b"
NO = r"(?i)\b(nein|nicht|nee|doch nicht|lieber nicht|kein|keine|keinen|warten sie|moment|vielleicht|eventuell|aber|nur|lieber|oder|statt|überlege|muss (erst|noch))\b"
STOP = "(?i)" + "|".join([
    r"(ruf\w*|kontaktier\w*|meld\w*|schreib\w*)\b[^.?!,]{0,40}\b(nicht (mehr|wieder|noch ?mal|erneut)|nie (wieder|mehr))(?! (?:so )?(?:vor|nach|zwischen|um|am|heute|morgen|diese\w*|in der|früh|spät|abends|mittags|montags|freitags)\b)",
    r"(nicht (mehr|wieder|noch ?mal|erneut)|nie (wieder|mehr)) (an(zu|ge)?rufen|kontaktier\w*|(zu )?melden|angeschrieben|anschreiben)",
    r"keine (weiteren )?(anrufe|kontaktaufnahme|werbung)|hören sie (bitte )?auf|sehen sie (bitte )?von [^.?!]{0,25}(anruf|kontakt|werbung)\w* ab|unterlassen sie|lass\w* sie (uns|mich)[^.?!]{0,15} in ruhe",
    r"(streich|lösch|nehm|entfern)\w*[^.?!]{0,30}(liste|nummer|daten|verteiler)"])
REFUSE = r"(?i)\b(kein(erlei|en)? (interesse|bedarf)|nicht interessiert|interessiert (mich|uns) nicht|nichts für uns|(kommt|kommen) (für (uns|mich) )?nicht in ?frage|brauchen wir (wirklich )?nicht|nein,? danke|(hat|ist) (sich )?(inzwischen |schon |mittlerweile )*erledigt)\b"
CANTEEN, PRICE = r"(?i:kantine|canteen|betriebsrestaurant)", r"(?i:teuer|expensive|kosten|preis|budget)"
UNITS = ["null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
TENS = {20: "zwanzig", 30: "dreißig", 40: "vierzig", 50: "fünfzig", 60: "sechzig", 70: "siebzig", 80: "achtzig", 90: "neunzig"}


def in_words(n):
    """80 -> achtzig. The transcript may spell numbers out."""
    if n < 20: return UNITS[n]
    if n < 100: return TENS[n] if n % 10 == 0 else UNITS[n % 10] + "und" + TENS[n - n % 10]
    if n < 1000: return ("" if n < 200 else UNITS[n // 100]) + "hundert" + (in_words(n % 100) if n % 100 else "")
    return UNITS[n // 1000] + "tausend" + (in_words(n % 1000) if n % 1000 else "") if n < 20000 else str(n)


MONTHS = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"]
ORDINALS = {i: {1: "ersten", 3: "dritten", 7: "siebten", 8: "achten"}.get(i, UNITS[i] + "ten") for i in range(1, 20)} | {i: ("" if i % 10 == 0 else ("ein" if i % 10 == 1 else UNITS[i % 10]) + "und") + ("zwanzig" if i < 30 else "dreißig") + "sten" for i in range(20, 32)}
REOPEN = r"(?i)\b(doch (interesse|gern|gerne|mal|probieren|machen)|probeessen (klingt|wäre|machen|können|nehmen)|überredet|dann (gern|gerne|machen wir))\b"
CONTACT = r"(?i)(ruf|kontakt|meld|schreib|nummer|liste|werbung|ruhe|mehr|aufhören|schluss|lass)"
NOTHING_ELSE = r"(?i)\bnein,? danke(?=[^?!]{0,12}\b(das war|das wär|sonst nichts|keine fragen))"  # "no thanks, that was all" answers "anything else?"
LATER_INSTEAD = r"(?i)\bnein,? danke(?=[^?!]*\b(ruf|schreib|meld)\w*[^.?!]*\b(wochen?|monate?n?|tagen|" + "|".join(MONTHS) + r")\b)"  # "no thanks, write to me in three months" turns down the slot, not us
LATER = r"(?i)(monat|woche|abwarten|schreib\w* |später|morgen|nächste|übermorgen|zurück|anrufen|ruf\w* |melden|passt (es )?(gerade |jetzt )?nicht|schlecht|keine zeit|besser|termin|besprechung)"
DOUBT = NO + r"|(?i:\b(schon|bereits|problem|schwierig|aufwand|aufwendig|zufrieden|skeptisch|bedenken|zu (viel|wenig|weit|klein|spät|früh))\b)"
NEGATIVE = r"(?i)\b(nicht|kein\w*|nein|nie|aufhören|schluss|ruhe|lassen)\b"


def dates_in(t):
    """(day, month) pairs spoken in a sentence, as figures: 12. Januar, zwölften Januar or 12.01."""
    t = t.lower()
    for i, w in ORDINALS.items(): t = re.sub(rf"\b{w[:-1]}[nr]? (?=({'|'.join(MONTHS)}))", f"{i}. ", t)
    return {(int(d), MONTHS.index(m) + 1) for d, m in re.findall(rf"\b(\d{{1,2}})\.? ({'|'.join(MONTHS)})", t)} | {(int(d), int(m)) for d, m in re.findall(r"\b(\d{1,2})\.(\d{1,2})\.", t)}


def times_in(t):
    """(hour, minute) pairs: 12 Uhr, 12:30, 12 Uhr 30, zwölf Uhr, halb eins."""
    t = t.lower()
    for i, w in enumerate(UNITS):
        t = re.sub(rf"\b{w}s? uhr\b|\bum {w}s?\b(?! uhr)", f"{i} uhr", t); t = re.sub(rf"\bhalb {w}s?\b", f"{(i - 1) % 12 + (12 if i < 4 else 0)}:30", t) if i else t
    out = {(int(h), int(m)) for h, m in re.findall(r"\b(\d{1,2}):(\d{2})\b", t)} | {(int(h), int(m or 0)) for h, m in re.findall(r"(?<!:)\b(\d{1,2}) uhr(?: (\d{2})\b)?", t)}
    return out


NOT_NOW = r"(?i)(\bnicht jetzt\b|\b(jetzt|gerade|momentan|im moment|aktuell) (wirklich |eher )?nicht\b|\bnoch nicht\b|\berst (später|mal|einmal|sehen|schauen)\b|\b(eher|lieber) später\b|\bmöchte\w* (erst |mal )*(sehen|schauen|abwarten)\b|\babwarten\b)"
SUPPLIER = r"(?i)\b(zuliefer\w*|lieferant\w*|cater\w*|essensanbieter\w*|lieferdienst\w*|kantine\w*|betriebsrestaurant\w*)\b"
LEAVING = r"(?i)\b(tschüss?|tschau|ciao|wieder(hören|sehen|schauen)|muss (jetzt |leider )?(los|weg|auflegen|schluss|in )|(keine|wenig) zeit|besprechung|meeting|im termin)\b"


ASKED_WHO = r"(?i)\b(wer|person)\b.*(entscheide|entscheidung|zuständig|verantwortlich|mitprobier|freigeb|freigibt|bestimm)"
WHO_SAID = r"(?i)\b(entscheide\w*|zuständig|verantwortlich|bestimm\w*|gibt .* frei)\b"


def sentences(t): return [x.strip() for x in re.split(r"(?<=[^\d][.!?])\s+(?=[A-ZÄÖÜ])", t) if x.strip()]
def spoken(lines, pattern, who="prospect"): return [s for l in lines if l["who"] == who for s in sentences(l["text"]) if re.search(pattern, s)]


def contact_by(lines):
    """-> (way, sentence): how the prospect said we may get in touch. Only their own words count, and a "not" in the same sentence cancels it."""
    for s in reversed(spoken(lines, r"(?i)\b(kannst|können|könnt|dürfen|darfst|gern|gerne|bitte|am besten|lieber)\b")):
        ways = [w for w, p in (("message", r"(?i)\b(an)?schreib\w*|\be?-?mail\w*"), ("phone", r"(?i)\b(an|zurück)?ruf\w*|\btelefon\w*")) if re.search(p, s)]
        if ways: return (" or ".join(ways), s) if not re.search(r"(?i)\b(nicht|nie|kein\w*)\b", s) else ("", "")
    return "", ""


def holiday(d):
    """Public holidays in Bavaria, and the days between Christmas and New Year when offices are closed."""
    y = d.year; a, b, c = y % 19, y // 100, y % 100  # Easter Sunday, Gregorian calendar
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30; k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7; m = (a + 11 * h + 22 * k) // 451
    easter = dt.date(y, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)
    return (d.month, d.day) in {(1, 1), (1, 6), (5, 1), (8, 15), (10, 3), (11, 1), (12, 24), (12, 25), (12, 26), (12, 31)} or (d - easter).days in (-2, 1, 39, 50, 60)


NUMBER = {w: i for i, w in enumerate(UNITS) if i} | {"einem": 1, "einer": 1, "einen": 1, "eine": 1} | {str(i): i for i in range(1, 32)}


def callback_day(lines, today):
    """-> (day, the prospect's sentence) for a call back, or (None, ""). The last time they named counts; "one or two months" means two."""
    for l in reversed([l for l in lines if l["who"] == "prospect"]):
        for t in reversed([x.strip() for x in sentences(l["text"])]):
            low, day = t.lower(), None
            m = re.search(r"(?<!nicht )\bin (?:etwa |ungefähr |circa |so )*(?:(\w+) (?:oder|bis) )?(\w+) (tag|woche|monat|jahr)(?:en|n|e|s)?\b", low)
            if "halben jahr" in low: day = plus_months(today, 6)
            elif m and m[2] in NUMBER: n = NUMBER[m[2]]; day = today + dt.timedelta(n * (1 if m[3] == "tag" else 7)) if m[3] in ("tag", "woche") else plus_months(today, n * (12 if m[3] == "jahr" else 1))
            elif dates_in(t):
                d, mo = sorted(dates_in(t))[-1]
                try: day = dt.date(today.year, mo, d); day = day if day > today else day.replace(year=today.year + 1)
                except ValueError: pass
            elif re.search(r"\bnächste[rn]? woche\b", low): day = today + dt.timedelta(7)
            elif re.search(r"\bnächste[rn]? monat\b", low): day = plus_months(today, 1)
            elif re.search(r"\bübermorgen\b", low): day = today + dt.timedelta(2)
            elif re.search(r"\bmorgen\b(?! früh nicht)", low) and "guten morgen" not in low: day = today + dt.timedelta(1)
            else:
                m = re.search(r"\b(?:im|ab|anfang|mitte|ende) (" + "|".join(MONTHS) + r")\b", low)
                if m: mo = MONTHS.index(m[1]) + 1; day = dt.date(today.year + (mo <= today.month), mo, 1)
            if day:
                while day.weekday() > 4 or holiday(day): day += dt.timedelta(1)
                return day, t
    return None, ""


def long_date(d): return f"{d.day} {['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][d.month - 1]} {d.year}"


def plus_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    last = (dt.date(d.year + y + (m == 11), (m + 1) % 12 + 1, 1) - dt.timedelta(1)).day
    return dt.date(d.year + y, m + 1, min(d.day, last))


def check_slot(date, time, today):
    """-> (slot, None) or (None, reason). Only a real weekday inside the allowed hours."""
    s = C["slots"]
    try: at = dt.datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
    except (ValueError, TypeError): return None, "not a real date and time"
    ahead = (at.date() - today).days
    if ahead < s["min_days_ahead"]: return None, f"too soon, at least {s['min_days_ahead']} days ahead"
    if ahead > s["max_days_ahead"]: return None, f"too far away, at most {s['max_days_ahead']} days ahead"
    if at.weekday() not in s["weekdays"]: return None, "that is a weekend"
    if holiday(at.date()): return None, "that is a public holiday or company holiday"
    if not s["from"] <= time <= s["to"]: return None, f"tastings are between {s['from']} and {s['to']}"
    return at, None


class Call:
    """One call, from start to a saved record. `heard` holds what the prospect really said, taken from the transcript."""

    def __init__(self, call_id, mode, company, today=None, scenario=None):
        self.scenario = scenario
        self.id, self.mode, self.company, self.today = call_id, mode, company, today or dt.date.today()
        self.started, self.lines, self.fields = now(), [], {}
        self.offer = self.booked = self.closed = None
        self.stop = self.refused = self.finished = self.asked_who = False
        self.callback = None
        self.reopened = False
        self.notes = []  # every tool call with its time and answer

    def said(self, who, text, order=None):
        text = (text or "").strip()
        if not text: return
        self.lines.append(dict(who=who, text=text, at=now(), order=max([l["order"] for l in self.lines], default=-1) + 1 if order is None else order))
        self.lines.sort(key=lambda l: l["order"])
        if who == "prospect":
            if self.refused and re.search(REOPEN, text) and not re.search(NEGATIVE, text): self.reopened = True
            if re.search(STOP, text): self.stop, self.booked, self.offer = True, None, None
            elif re.search(REFUSE, re.sub(LATER_INSTEAD + "|" + NOTHING_ELSE[4:], "", text)): self.reopened = False; self.refused, self.booked, self.offer = True, None, None

    def heard(self): return " ".join(l["text"] for l in self.lines if l["who"] == "prospect")

    def backed(self, field, value):
        """Was it really said? Numbers, names and free text must be in the prospect's own words."""
        h, value = self.heard().lower(), str(value)
        if field == "onsite_headcount":
            n = int(re.sub(r"\D", "", value) or -1)
            h = re.sub(r"\b[\wäöüß]+ uhr( \d+)?\b|\d{1,2}:\d{2}|\b\d{1,2}\.? (" + "|".join(MONTHS) + r")|\b\d{1,2}\.\d{1,2}\.", " ", h)  # clock times and dates are not people
            return n >= 0 and (str(n) in re.findall(r"\d+", re.sub(r"(\d)\.(\d{3})", r"\1\2", h)) or re.search(rf"\b(ein)?{in_words(n)}\b", h) is not None)
        spoken = re.findall(r"[a-zäöüß]{3,}", h)
        near = lambda w: any(w[:5] == x[:5] or difflib.SequenceMatcher(None, w, x).ratio() >= 0.75 for x in spoken)
        if field == "current_lunch" and not re.sub(YES + r"|\b(gerade|mir|es|das|ich|habe?|kurz|zeit|worum|gehts?|geht)\b|[^\wäöüß]", "", value): return False  # "yes, now is fine" says nothing about lunch
        words = [w for w in re.findall(r"[a-zäöüß]{3,}", value.lower()) if w not in ("herr", "frau", "die", "der", "das", "und", "ist", "von", "bei", "uns")]
        if field == "decision_maker" and re.search(r"(?i)\b(entscheide ich|ich entscheide|ich (selbst|selber|allein)|mache? ich (selbst|selber|allein))\b", h) and not set(re.findall(r"\w+", value.lower())) - set(re.findall(r"\w+", self.company["contact"].lower())) - {"ich", "selbst"}: return True
        if field == "decision_maker": return bool(words) and all(near(w) for w in words)  # the whole name and role, spelling may differ a little
        if field == "objection" and re.search(CANTEEN, value): return re.search(CANTEEN, h) is not None
        if field == "objection" and re.search(PRICE, value): return re.search(PRICE + r"|(?i:kostet|geld|günstig|leisten)", h) is not None
        if field == "objection" and not re.search(DOUBT, value): return False  # "yes, now is fine" is not an objection
        return bool(words) and sum(near(w) for w in words) >= len(words) / 2

    def turned_away(self):
        """A surprise call that met a no before the conversation began: it ends at once, without another question."""
        said = [l["text"] for l in self.lines if l["who"] == "prospect"]
        return self.scenario == "surprise" and 0 < len(said) <= 2 and bool(re.search(NEGATIVE, said[-1])) and not self.fields

    def tool(self, name, a, order=None):
        """Called when the voice model wants to record or book. The answer is what the model is told."""
        r = self._tool(name, a, order)
        self.notes.append(dict(at=dt.datetime.now().isoformat(timespec="milliseconds"), tool=name, values=a, answer=r, order=order))
        return r

    def _tool(self, name, a, order=None):
        if self.finished: return dict(ok=False, reason="the call is over")
        if name == "note_answer":
            f, v = a.get("field"), str(a.get("value") or "").strip()
            if f not in ("onsite_headcount", "current_lunch", "decision_maker", "objection", "not_now") or not v: return dict(ok=False, reason="unknown field")
            waiting = spoken(self.lines, NOT_NOW)  # "not now" is a reason to wait, neither an objection to argue with nor a final no
            if waiting and (f == "not_now" or (f == "objection" and re.search(r"(?i)interess|not.?now|call.?back|später|nicht|rückruf|kein.?bedarf", v))): return dict(ok=True)
            if f == "objection" and not self.backed(f, v):  # an objection we didn't expect, or a label of the model's own: keep the prospect's sentence
                last = [s for s in sentences(next((l["text"] for l in reversed(self.lines) if l["who"] == "prospect"), "")) if re.search(DOUBT, s)]
                v = last[-1] if last else ""
            if f == "not_now" or not v or not self.backed(f, v): return dict(ok=False, reason="not saved, because the prospect did not say this. Do not try again and do not mention it, just carry on with the conversation")
            if f == "objection" and (self.stop or self.refused): return dict(ok=True)  # a refusal is not an objection to argue with
            if f == "objection":  # one name for each objection, whatever words the model picked
                v = "canteen" if re.search(CANTEEN, v) else "too_expensive" if re.search(PRICE, v) else v
                if v == "canteen": self.fields.setdefault("current_lunch", next(l["text"] for l in reversed(self.lines) if l["who"] == "prospect") if self.heard() else "canteen")
            if f == "objection": self.fields.setdefault(f, []); self.fields[f] += [v] if v not in self.fields[f] else []
            else: self.fields[f] = int(re.sub(r"\D", "", v)) if f == "onsite_headcount" else v
            return dict(ok=True)
        if self.stop and name != "finish_call": return dict(ok=False, reason="the prospect asked not to be called again: apologise briefly and end the call")
        if self.refused and not self.reopened and name in ("propose_tasting", "confirm_tasting"): return dict(ok=False, reason="the prospect said no: respect it, say goodbye and finish")
        if name == "propose_tasting":
            slot, why = check_slot(a.get("date"), a.get("time"), self.today)
            if not slot: return dict(ok=False, reason=why)
            self.offer = dict(at=slot, order=max([l["order"] for l in self.lines], default=-1) if order is None else order)
            return dict(ok=True, weekday=["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"][slot.weekday()], date=slot.strftime("%d.%m.%Y"), time=a["time"], next="read this back and ask for a clear yes, then call confirm_tasting")
        if name == "confirm_tasting":
            if not self.offer: return dict(ok=False, reason="no slot was proposed yet, call propose_tasting first")
            at, day = self.offer["at"], (self.offer["at"].day, self.offer["at"].month)
            later = [l for l in self.lines if l["order"] > self.offer["order"]]
            read = [l for l in later if l["who"] == "agent" and (dates_in(l["text"]) or times_in(l["text"]))]  # the last time a date or time was read out
            if not read or dates_in(read[-1]["text"]) != {day} or times_in(read[-1]["text"]) != {(at.hour, at.minute)}: return dict(ok=False, reason=f"first read back exactly this slot: {at.day}. {MONTHS[at.month - 1].capitalize()}, {at.hour}:{at.minute:02d} Uhr, and ask for a yes")
            answers = [l["text"] for l in later if l["who"] == "prospect" and l["order"] > read[-1]["order"]]  # only what came after that
            if not answers: return dict(ok=False, reason="the prospect has not answered yet, wait for a clear yes")
            yes = re.sub(r"(?i)kein(e)? (problem|thema|einwände)|gar nicht schlecht", "", answers[-1])
            if not re.search(YES, yes) or re.search(NO, yes): return dict(ok=False, reason="that was not a clear yes, ask again")
            if dates_in(yes) - {day} or times_in(yes) - {(at.hour, at.minute)}: return dict(ok=False, reason="the prospect named another time, propose that one")
            self.booked, self.offer, self.refused = self.offer["at"], None, False
            return dict(ok=True, booked=self.booked.strftime("%d.%m.%Y %H:%M"), note="simulated booking, no invitation is sent")
        if name == "finish_call":
            r = a.get("reason")
            if r not in ("done", "not_interested", "call_back", "do_not_call"): return dict(ok=False, reason="unknown reason")
            if r == "done" and "decision_maker" not in self.fields and not (self.turned_away() or self.refused or self.stop or self.asked_who or spoken(self.lines, ASKED_WHO, "agent") or spoken(self.lines, WHO_SAID) or any(re.search(LEAVING, t) for t in [l["text"] for l in self.lines if l["who"] == "prospect"][-2:])):
                self.asked_who = True  # once only, so a prospect who won't say can still end the call
                return dict(ok=False, reason="not yet: ask, in passing and in one short question, who decides about lunch there. Then call finish_call again")
            if r == "do_not_call":  # when in doubt we don't call, but there must have been some kind of no
                if not self.stop and not any(re.search(NEGATIVE, s) and re.search(CONTACT, s) for l in self.lines if l["who"] == "prospect" for s in sentences(l["text"])): return dict(ok=False, reason="the prospect did not ask for that. Use call_back if you agreed to talk later, not_interested after a clear no, otherwise done")
                self.stop, self.booked = True, None
            if r == "not_interested" and not self.refused and callback_day(self.lines, self.today)[0]: return dict(ok=False, reason="they did not say no, they named a later time: use call_back")
            if r == "not_interested" and not self.booked: self.refused = True
            if r == "call_back" and self.turned_away() and not callback_day(self.lines, self.today)[0] and not spoken(self.lines, r"(?i)\b(ruf\w*|meld\w*|schreib\w*|später|morgen|nächste\w*)\b"): return dict(ok=False, reason="they did not ask for another call: use done, or not_interested after a clear no")
            if r == "call_back":
                if not re.search(LATER, self.heard()): return dict(ok=False, reason="the prospect did not ask for a call back, use done")
                (when, words), last = callback_day(self.lines, self.today), [l["text"] for l in self.lines if l["who"] == "prospect"][-2:]
                said_at = max([l["order"] for l in self.lines if l["who"] == "prospect" and words in l["text"]], default=0) if when else 0
                bit = re.search(r"(?i)(\w+ (?:oder \w+ |bis \w+ )?(?:tag|woche|monat|jahr)\w*|(?:" + "|".join(MONTHS) + r"))", words)
                repeated = not when or any(bit and re.sub(r"\W?(en|n|e)$", "", bit[0].lower()) in l["text"].lower() for l in self.lines if l["who"] == "agent" and l["order"] > said_at) or any(abs(((callback_day([dict(who="prospect", text=l["text"])], self.today)[0] or dt.date.min) - when).days) <= 31 for l in self.lines if l["who"] == "agent" and l["order"] > said_at)
                knows_who = "decision_maker" in self.fields or spoken(self.lines, ASKED_WHO, "agent") or spoken(self.lines, WHO_SAID)
                if not (self.turned_away() or self.asked_who or self.stop or self.refused or any(re.search(LEAVING, t) for t in last)) and not (repeated and knows_who):
                    self.asked_who = True  # once only
                    return dict(ok=False, reason="not yet. In one short turn: " + " and ".join(([] if repeated else [f'say in your own words when we will get in touch again ({bit[0] if bit else words})']) + ([] if knows_who else ["ask who decides about lunch there"])) + ". Then call finish_call again with call_back")
                self.callback = True
            self.closed = r
            return dict(ok=True)
        return dict(ok=False, reason="unknown tool")

    def goodbye(self):
        """The last sentence, written by code, so it can't promise anything that wasn't agreed."""
        if self.stop: return "Entschuldigen Sie die Störung. Wir rufen Sie nicht mehr an. Auf Wiederhören."
        if self.booked: return f"Dann bis {['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag'][self.booked.weekday()]}, den {self.booked.day}. {MONTHS[self.booked.month - 1].capitalize()}, um {self.booked.hour} Uhr{f' {self.booked.minute}' if self.booked.minute else ''}. Einen schönen Tag noch!"
        if self.refused: return "Kein Problem, danke, dass Sie es so klar sagen. Alles Gute!"
        if self.callback:
            when, way = callback_day(self.lines, self.today)[0], contact_by(self.lines)[0]
            if when and (when - self.today).days <= 14: when = f"am {when.day}. {MONTHS[when.month - 1].capitalize()}"
            elif when: when = f"{'Anfang' if when.day <= 10 else 'Mitte' if when.day <= 20 else 'Ende'} {MONTHS[when.month - 1].capitalize()}"
            return f"Dann melden wir uns {when or 'später noch einmal'}" + {"message": ", per Nachricht", "phone": ", telefonisch"}.get(way, "") + ". Bis dahin alles Gute!"
        if self.turned_away(): return "Kein Problem, dann störe ich nicht weiter. Einen schönen Tag noch!"
        return "Danke für das Gespräch. Einen schönen Tag noch!"

    def record(self, minutes, usd):
        """The row for the sheet, built from the recorded facts only. No AI writes this summary."""
        f, day = self.fields, self.today
        if self.stop: outcome, status, step, due = "do not call again", "do not contact (SIMULATED)", "None. Never contact again", ""
        elif self.booked: outcome, status, step, due = "tasting booked", "tasting booked (SIMULATED)", f"Prepare the tasting on {long_date(self.booked)}, {self.booked:%H:%M}" + ("" if self.closed else ". The call was cut off, confirm it first"), (self.booked.date() - dt.timedelta(days=1)).isoformat()
        elif self.refused: outcome, status, step, due = "not interested", "closed: not interested (SIMULATED)", "None", ""
        elif not self.closed: outcome, status, step, due = "incomplete", "call incomplete (SIMULATED)", "Decide whether to try again", next_workday(day, 1).isoformat()
        elif self.callback:
            when, words = callback_day(self.lines, day)
            outcome, status, due = "call back", "follow up (SIMULATED)", (when or next_workday(day, 3)).isoformat()
            way = contact_by(self.lines)[0]
            step = f'Call back around {long_date(when)}' + (f" by {way}" if way else "") + f', as the prospect asked ("{words}")' if when else "Call back" + (f" by {way}" if way else "") + ". No time was named, so this date is only a reminder"
        else: outcome, status, step, due = "finished without a booking", "follow up (SIMULATED)", "Decide on a follow-up", next_workday(day, 3).isoformat()
        if self.booked and not self.closed: outcome, status = "tasting booked, then cut off", "tasting booked, call cut off (SIMULATED)"
        size, who = f.get("onsite_headcount"), f.get("decision_maker")
        lunch, wait = f.get("current_lunch") or " ".join(f'not asked, but mentioned: "{s}"' for s in spoken(self.lines, SUPPLIER)[-1:]) or "unknown", " ".join(spoken(self.lines, NOT_NOW))
        interest = bool(self.booked or (self.callback and not self.refused and not self.stop))
        missing = ([] if size and size >= C["min_onsite"] else ["on-site headcount unknown" if not size else f"only {size} on site"]) + ([] if who else ["no decision-maker named"]) + ([] if interest else ["no clear interest"])
        parts = [f"SIMULATED {(label(self.scenario) or 'call').lower()} with {self.company['contact']}, {self.company['name']}.", f"On site: {size or 'unknown'}.", f"Lunch today: {lunch.rstrip('.')}.", f"Decides: {who or 'unknown'}.",
                 f"Objections: {', '.join(f.get('objection', [])) or 'none'}."] + ([f"Why not now: {wait}"] if wait and self.callback else []) + [f"Result: {outcome}" + (f" for {self.booked:%Y-%m-%d %H:%M}." if self.booked else ".")]
        said_ai = any(re.search(r"\bKI\b|künstliche", l["text"]) for l in [l for l in self.lines if l["who"] == "agent"][:1])
        if not said_ai: parts.append("WARNING: the AI did not say it is an AI in its first sentence.")
        return dict(call_id=self.id, scenario=label(self.scenario), said_it_is_an_ai=said_ai, ended="normally" if self.closed else "cut off", started=self.started, date=self.started, domain=self.company["domain"], company=self.company["name"], contact=self.company["contact"], outcome=outcome, status=status,
                    booked_slot=self.booked.strftime("%Y-%m-%d %H:%M") if self.booked else "", on_site_headcount=size or "unknown", current_lunch=lunch, waiting_because=wait, contact_by=dict(zip(("way", "said"), contact_by(self.lines))), decision_maker=who or "unknown",
                    objections=", ".join(f.get("objection", [])) or "none", qualified="yes" if not missing else "no: " + ", ".join(missing), do_not_contact=self.stop, summary=" ".join(parts), follow_up=step, due_date=due,
                    minutes=round(minutes, 1), model=C["models"][self.mode]["name"], usd=round(usd, 4), recording=f"data/outreach/calls/{self.id}", simulated="SIMULATED", notes=self.notes, transcript=self.lines)

    def keep(self, openai_id=None, folder=None):
        """Written after every sentence, so a crash or restart can't lose a refusal or a booking."""
        save((folder or FOLDER) / self.id / "progress.json", dict(id=self.id, scenario=self.scenario, mode=self.mode, company=self.company, started=self.started, today=self.today.isoformat(), openai_id=openai_id, lines=self.lines, fields=self.fields,
             booked=self.booked.isoformat() if self.booked else None, closed=self.closed, stop=self.stop, refused=self.refused, callback=self.callback, notes=self.notes))

    def finish(self, minutes, usd, folder=None):
        """Saving twice returns the first record, so there is never a second row or task."""
        path = (folder or FOLDER) / self.id / "call.json"
        old = load(path)
        if old: return old
        self.finished = True
        r = self.record(minutes, usd); save(path, r)
        return r

    def late(self, who, text, order, folder=None):
        """A sentence that arrives after the call was saved can only make the result stricter, never add a booking."""
        path = (folder or FOLDER) / self.id / "call.json"
        old, before = load(path), (self.stop, self.refused)
        self.said(who, text, order)
        if old: self.keep((load(path.with_name("progress.json"), {}) or {}).get("openai_id"), folder)
        if not old or before == (self.stop, self.refused): return False
        save(path, self.record(old["minutes"], old["usd"])); return True


def label(scenario): return C["scenarios"][scenario]["label"] if scenario else ""


def scenario_of(record):
    """Older calls didn't save it. Only an opening that is word for word the first script's shows which one it was."""
    first = next((l["text"] for l in record.get("transcript", []) if l["who"] == "agent"), "")
    return record.get("scenario") or (label("first") if first == C["scenarios"]["first"]["opening"].format(contact=record.get("contact")) else "")


def restore(d):
    """A call as it was last saved."""
    c = Call(d["id"], d["mode"], d["company"], dt.date.fromisoformat(d["today"]), d.get("scenario"))
    c.started, c.lines, c.fields, c.closed, c.stop, c.refused, c.callback, c.notes = d["started"], d["lines"], d["fields"], d["closed"], d["stop"], d["refused"], d["callback"], d.get("notes", [])
    c.booked = dt.datetime.fromisoformat(d["booked"]) if d["booked"] else None
    return c


def recover(folder=None):
    """After a restart: finish calls that were still open. -> [(call, openai id)] to hang up."""
    out = []
    for p in sorted((folder or FOLDER).glob("*/progress.json")):
        if (p.parent / "call.json").exists(): continue
        d = load(p); c = restore(d)
        c.finish(max(0, (dt.datetime.now() - dt.datetime.fromisoformat(d["started"])).total_seconds() / 60) if not d["lines"] else (dt.datetime.fromisoformat(d["lines"][-1]["at"]) - dt.datetime.fromisoformat(d["started"])).total_seconds() / 60, 0, folder)
        out.append((c, d["openai_id"]))
    return out


def next_workday(d, n):
    while n: d += dt.timedelta(days=1); n -= d.weekday() < 5 and not holiday(d)
    return d


def saved(folder=None):
    return [load(p) for p in sorted((folder or FOLDER).glob("*/call.json"))]


def suppressed(dom, folder=None):
    """Also counts a call that never got saved properly."""
    open_ = [load(p) for p in (folder or FOLDER).glob("*/progress.json")]
    return any(c["domain"] == dom and c["do_not_contact"] for c in saved(folder)) or any(c["company"]["domain"] == dom and c["stop"] for c in open_)
