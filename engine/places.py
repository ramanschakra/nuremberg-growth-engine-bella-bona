"""City names: spellings, and whether a sentence is about this office or another one."""
import re
PAIRS = {"nuremberg": "nürnberg", "munich": "münchen", "cologne": "köln", "hanover": "hannover", "vienna": "wien", "zurich": "zürich", "dusseldorf": "düsseldorf", "brunswick": "braunschweig"}
TITLE = {k: v.capitalize() for k, v in PAIRS.items()}
def canonical(city):
    """'nuremberg' -> 'Nürnberg', so reruns and local settings do not depend on the language typed."""
    c = " ".join(str(city).split()); return TITLE.get(c.lower(), c[:1].upper() + c[1:])
def names(city):
    """Regex matching the city in German or English. 'Frankfurt am Main' also matches 'Frankfurt', never Frankfurt (Oder)."""
    c = canonical(city).lower(); alts = [c] + [e for e, g in PAIRS.items() if g == c]
    first = c.split()[0]
    if " " in c and first not in ("bad", "neu", "sankt", "st."): alts.append(first)
    tail = r"(?!\s*(?:\(oder|an der oder))" if first == "frankfurt" and "oder" not in c else ""
    return r"\b(?:" + "|".join(sorted(map(re.escape, alts), key=len, reverse=True)) + r")(?:er)?\b" + tail
PLACES = """berlin hamburg münchen köln frankfurt stuttgart düsseldorf leipzig dortmund essen bremen dresden hannover nürnberg duisburg bochum wuppertal bielefeld bonn münster
mannheim karlsruhe augsburg wiesbaden mönchengladbach braunschweig kiel aachen chemnitz magdeburg freiburg lübeck mainz erfurt rostock kassel saarbrücken potsdam oldenburg heidelberg
darmstadt regensburg würzburg ingolstadt ulm fürth erlangen bamberg bayreuth ansbach schwabach coburg schwandorf wien zürich graz linz basel bern london paris deutschland österreich schweiz europa
weltweit bundesweit germany austria switzerland china india indien usa europe worldwide global polen rumänien italien frankreich spanien kirkel nuremberg munich cologne hanover vienna""".split()
def here(text, city, street="", town=""):
    """Does the text name this city, the office's own town, or its street or building?"""
    place = re.sub(r"[\d\W]+$", "", street or "").lower()
    return bool(re.search(names(city), text, re.I) or (town and re.search(names(town), text, re.I)) or (len(place) > 5 and place in text.lower()))
def elsewhere(text, city, town=""):
    """First other place named in the text, or None. 'Essen' (also: food) counts only after in/aus/nach/Standort."""
    own = names(city) + ("|" + names(town) if town else "")
    for t in PLACES:
        rx = r"\b(?:[Ii]n|[Aa]us|[Nn]ach|[Ss]tandort)\s+Essen\b" if t == "essen" else rf"\b{t}\b"
        m = re.search(rx, text, 0 if t == "essen" else re.I)
        if m and not re.fullmatch(own, m.group(), re.I) and not (t == "essen" and re.search(own, "Essen", re.I)): return t
    return None
