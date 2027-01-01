"""Find the official website and confirm it with the Impressum (legal notice)."""
import re, requests, math, threading, time
GEO = threading.Lock()
from . import fetch, jobs, search
from .places import names
BOARDS = ("arbeitsagentur", "persy", "finest-jobs", "gute-jobs", "get-in-it", "stepstone", "indeed", "jobexport", "yourfirm", "baugpt", "aktuelle-jobs",
    "haveanicejob", "linkedin", "xing", "facebook", "instagram", "youtube", "kununu", "google", "softgarden", "personio", "gmail", "gmx", "web.de", "t-online", "outlook", "twitter", "x.com", "bit.ly")
LEGAL = {"gmbh", "ag", "kg", "mbh", "co", "se", "und", "der", "die", "vertriebs", "service", "deutschland", "germany", "holding", "group", "aktiengesellschaft", "gesellschaft", "beschränkter", "haftung", "mit"}
def tokens(name): return [t for t in re.findall(r"[a-z0-9äöüß]+", name.lower()) if t not in LEGAL and len(t) > 1]
def slug(s): return s.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
def candidates(name, texts):
    found = []
    for t in texts:
        for d in re.findall(r"(?:https?://|www\.|@)([a-z0-9äöü.-]+\.[a-z]{2,10})", t.lower()):
            d = d.removeprefix("www.").strip(".")
            if not any(b in d for b in BOARDS) and d not in found: found.append(d)
    tk = [slug(t) for t in tokens(name)]
    guess = []
    for parts in (tk[:2], tk[:1], tk[:3]):
        for sep in ("-", ""):
            g = sep.join(parts) + ".de"
            if len(g) > 5 and g not in guess: guess.append(g)
    return [(d, "job ad") for d in found[:4]] + [(g, "name") for g in guess if g not in found]
def impressum(store, home):
    for u, label in home.get("links", []):
        if re.search(r"impressum|legal.?notice|imprint", (u + " " + label).lower()): 
            p = fetch.page(store, u)
            if "error" not in p: return p
    root = "https://" + home["url"].split("/")[2]
    for x in ("/impressum", "/de/impressum", "/imprint"):  # some sites build their footer with scripts
        p = fetch.page(store, root + x)
        if "error" not in p and re.search(r"impressum|imprint", p["text"][:3000], re.I): return p
    return None
ADDR = re.compile(r"([A-ZÄÖÜ][\wäöüß.\- ]{2,45}?\s\d{1,4}\s?[a-zA-Z]?(?:\s?[-–]\s?\d+)?)\s*[,\n|•·]*\s*(?:D[- ])?(\d{5})\s+([A-ZÄÖÜ][\wäöüß.\- ]{2,40})")
def addresses(text): return [dict(street=a.strip(), plz=b, town=c.strip()) for a, b, c in ADDR.findall(text) if not re.search(r"\bHR ?[AB]\b|telefon|\btel\b|\bfax\b", a, re.I)]
_plz = {}
def geo_plz(store, plz, a=None):
    """Where a postcode lies. Asked as a postcode, because a free-text search quietly answers with the city centre when it doesn't know one.
    Postcodes of single large companies aren't on the map, so those use the street address."""
    if plz not in _plz: _plz[plz] = geocode(store, "plz " + plz, dict(postalcode=plz, country="de"))
    return _plz[plz] or (geocode(store, f"{a['street']}, {a['town']}") if a and a.get("street") else [])
REFER = re.compile(r"referenz|kunde|client|partner|gestaltung|design|umsetzung|konzept|realisi|hosting|programmier|agentur:|webdesign|bildnachweis|foto", re.I)
FORM = re.compile(r"\b(?:gmbh|mbh|ag|kg|kgaa|se|ohg|eg|gbr|mbb|ug|e\.\s?k|partg|ltd|inc|aktiengesellschaft|gesellschaft mit)\b", re.I)
def compact(x): return re.sub(r"[^a-z0-9]", "", slug(x.lower()))
def name_parts(name, city=""):
    """Ways a company may write its name: map entries add slogans, branches and legal forms."""
    drop = {"ohg", "kg", "ag", "se", "mbh", "gmbh", "standort", "niederlassung", "filiale", "büro", "zentrale", "betriebshof", "headquarters"} | set(city.lower().split())
    out = []
    for part in [name] + re.split(r"\s[-–|]\s|\s*\|\s*|\(|\)", name):
        t = [x for x in tokens(part) if x not in drop]
        if t and t not in out: out.append(t)
    return out
def operator(text, tk, dom, linked=False):
    """True when the legal notice names this company as the site's operator, not as a customer or web designer.
    linked = a map or directory already ties this website to the company, so its brand plus a legal form is enough."""
    L = [l.strip() for l in text.split("\n") if l.strip()]; label = compact(".".join(dom.split(".")[:-1])); brand = compact(tk[0])
    on_domain = len(brand) >= 3 and brand in label
    for i, l in enumerate(L):
        w = set(re.findall(r"[a-z0-9äöüß&]+", l.lower())); near = " ".join(L[max(0, i - 1):i + 1]); flatline = compact(l)
        share = sum(t in w or (len(t) > 4 and compact(t) in flatline) for t in tk) / len(tk)
        if not (tk[0] in w or (len(brand) > 4 and brand in flatline)) or len(l) > 160: continue
        if REFER.search(near) and not (on_domain and FORM.search(l) and not re.search(r"referenz|kunde", near, re.I)): continue
        if share >= 0.6 and (addresses("\n".join(L[i:i + 6])) or (FORM.search(l) and on_domain)): return True
        if linked and on_domain and (FORM.search(l) or addresses("\n".join(L[i:i + 6]))): return True
    return False
def geocode(store, q, ask=None):
    k = "geo:" + q; hit = store.get(k, 365)
    if hit is not None: return hit
    with GEO:
        time.sleep(1.1)  # OpenStreetMap allows one request a second, across all threads
        try: r = requests.get("https://nominatim.openstreetmap.org/search", params=(ask or dict(q=q, countrycodes="de")) | dict(format="json", limit=1), headers={"User-Agent": "LeadResearch/0.1"}, timeout=15).json()
        except (requests.RequestException, ValueError): return []
    return store.put(k, [float(r[0]["lat"]), float(r[0]["lon"])] if r else [])
def km(a, b):
    la, lo, lb, lp = map(math.radians, (a[0], a[1], b[0], b[1]))
    return 6371 * 2 * math.asin(math.sqrt(math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2))
ROLE = re.compile(r"geschäftsführ|vorstand\b|vertreten durch|vertretungsberechtigt|managing director|represented by|^management$", re.I)
NAME = re.compile(r"((?:(?:Dr|Prof|Dipl)[\w.\-]*\s*(?:\([A-Z]+\)\s*)?)*[A-ZÄÖÜ][a-zäöüßé]+(?:-[A-ZÄÖÜ][a-zäöüßé]+)?(?:\s+(?:von|van|de|zu))?(?:\s+[A-ZÄÖÜ][a-zäöüßé]+(?:-[A-ZÄÖÜ][a-zäöüßé]+)?){1,2})(?=$|\s*[,(|]|\s+und\s|\s+and\s)")
NOTNAME = re.compile(r"amtsgericht|gericht|stra(ß|ss)e|telefon|handels|register|sitz|umsatz|aufsicht|vorsitz|kontakt|deutschland|germany|court|impressum|verwaltung|geschäft|gesellschaft|vorstand", re.I)
MENU = re.compile(r"standort|relations|location|overview|unsere|kontakt|portal|login|impressum|datenschutz|service|karriere|partner", re.I)
def directors(text):
    """First named managing director or board member after a legal-representative label."""
    L = [l.strip() for l in text.split("\n") if l.strip()]
    for i, l in enumerate(L):
        m = ROLE.search(l)
        if not m or "aufsichtsrat" in l.lower(): continue
        rest = re.sub(r"^[^:]{0,40}:\s*", "", l[m.start():]) if ":" in l[m.start():] else ""
        for c in [rest] + L[i + 1:i + 5]:
            n = NAME.match(c.lstrip(": "))
            if n and not NOTNAME.search(n[1]) and not MENU.search(n[1]): return dict(name=n[1], quote=(l + " " + c if c != rest else l)[:200])
            if ROLE.search(c) and c != rest: break
    return None
def head_office_here(store, c, city, radius):
    """True only when the legal notice ties the registered office to the local address."""
    text = fetch.page(store, c["impressum"]).get("text", ""); A = {a["plz"]: a for a in addresses(text)}; local = c.get("address") or {}
    if local.get("plz") not in A: return False
    if len(A) == 1: return True  # one address in the whole legal notice
    town = local.get("town", "").split("\n")[0]
    return bool(re.search(rf"(?:hauptsitz|sitz der gesellschaft|firmensitz|registergericht|amtsgericht|handelsregister|headquarter)[^\n]{{0,25}}\n?[^\n]{{0,25}}(?:{names(town) if town else names(city)}|{names(city)})", text, re.I))
def count_offices(store, c):
    """Offices published on the company's own location, contact and legal pages, counted by postcode. -> dict(n, url) or None"""
    home = fetch.page(store, c["home"]); own = fetch.host(c["home"]); P = {}
    urls = list(dict.fromkeys(u for u, l in home.get("links", []) if fetch.host(u) == own and re.search(r"standort|niederlassung|location|filial|kontakt|contact|office", u + l, re.I)))[:4]
    if not urls: return None  # no page where other offices would be listed
    for u in [c["impressum"]] + urls:
        for a in addresses(fetch.page(store, u).get("text", "")): P.setdefault(a["plz"], u)
    return dict(n=len(P), url=urls[0]) if P else None
def confirm(store, employer, city, radius):
    """-> company dict with status confirmed / needs_review / outside_area"""
    ads = [a for a in employer["ads"] if a.get("ref")][:4]; det = []
    for a in ads:
        try: det.append((a, jobs.detail(store, a["ref"])))
        except requests.RequestException: pass
    c = dict(name=employer["name"], ads=employer["ads"], found_in=employer.get("found_in", ["job ads"]), seed_pages=employer.get("seed_pages", []), named=employer.get("named", False), ad_pages=[dict(url=jobs.ad_link(a["ref"]), title=d.get("stellenangebotsTitel"), date=a["date"], text=fetch.html_text(d.get("stellenangebotsBeschreibung"))) for a, d in det], tried=[])
    if any(d.get("istArbeitnehmerUeberlassung") or d.get("istPrivateArbeitsvermittlung") for _, d in det): return c | dict(status="removed", why="recruitment or temporary staffing (flag in the ad)")
    tk = tokens(employer["name"])
    def options():
        seen = set()
        if employer.get("website_hint"): d = fetch.host(employer["website_hint"] if "//" in employer["website_hint"] else "https://" + employer["website_hint"]); seen.add(d); yield d, "directory or map"
        for d, how in candidates(employer["name"], [p["text"] for p in c["ad_pages"]]):
            if d not in seen: seen.add(d); yield d, how
        if not (employer["ads"] or employer.get("seed_pages")): return  # keep paid-for searches for companies with some evidence
        for p in search.search(store, f"{employer['name']} {city} Impressum offizielle Website"):  # only when the cheap guesses fail
            d = fetch.host(p["url"])
            if d not in seen and tk and slug(tk[0]) in ".".join(d.split(".")[-2:]) and not any(b in d for b in BOARDS): seen.add(d); yield d, "web search"
    for dom, how in options():
        home = fetch.page(store, "https://www." + dom)
        if "error" in home: home = fetch.page(store, "https://" + dom)
        if "error" in home and how != "name" and home["error"] in ("SSLError", "ConnectionError"): home = fetch.page(store, "http://" + dom)
        if "error" in home: c["tried"].append([dom, home["error"]]); continue
        imp = impressum(store, home)
        if not imp: c["tried"].append([dom, "no Impressum found"]); continue
        if not any(operator(imp["text"], t, fetch.host(home["url"]), how == "directory or map") for t in name_parts(employer["name"], city)): c["tried"].append([dom, "Impressum names another company"]); continue
        c |= dict(website="https://" + fetch.host(home["url"]), home=home["url"], impressum=imp["url"], found_by=how)
        centre = geocode(store, city + ", Deutschland"); best = None
        pages = [imp] + [fetch.page(store, u) for u, l in home["links"] if re.search(r"standort|kontakt|location|contact", (u + l).lower()) and fetch.host(u) == fetch.host(home["url"])][:3]
        for p in pages:
            for a in addresses(p.get("text", "")):
                g = geo_plz(store, a["plz"], a)
                if g and centre:
                    d = round(km(centre, g), 1)
                    if best is None or d < best["km"]: best = a | dict(km=d, source=p["url"])
        if best is None or best["km"] > radius:
            a = search.local_address(store, employer["name"], tk, city, fetch.host(home["url"]), addresses); g = a and geo_plz(store, a["plz"], a)
            if g and centre: best = a | dict(km=round(km(centre, g), 1))
        c["address"] = best; dm = directors(imp["text"])
        if dm: c["director"] = dm | dict(role="Managing director", source=imp["url"])
        if not best: return c | dict(status="needs_review", why="no address found")
        return c | (dict(status="confirmed") if best["km"] <= radius else dict(status="outside_area", why=f"nearest address is {best['km']} km away"))
    return c | dict(status="needs_review", why="website not confirmed")
