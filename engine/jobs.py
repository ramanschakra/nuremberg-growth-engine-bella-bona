"""Find employers through the Federal Employment Agency job search (public but unofficial)."""
import base64, re, requests, collections, concurrent.futures as cf
BASE = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/"
AGENCY = ["personal", "zeitarbeit", "recruit", "vermittlung", "headhunt"]
H = {"X-API-Key": "jobboerse-jobsuche"}
def _get(store, path, params=None):
    k = "ba:" + path + repr(sorted((params or {}).items()))
    hit = store.get(k, 2)
    if hit is not None: return hit
    r = requests.get(BASE + path, params=params, headers=H, timeout=25); r.raise_for_status()
    return store.put(k, r.json())
def norm(name):
    n = re.sub(r"\b(gmbh|ag|se|kg|kgaa|co|mbh|ohg|e\.?v|niederlassung|standort|zweigniederlassung)\b\.?", " ", name.lower())
    return re.sub(r"[^a-z0-9äöüß]+", " ", n).strip()
def excluded(name, words):
    n = name.lower(); return next((w for w in words if w in n), None)
def title_key(t):
    """'Office Manager', 'Office Manager (m/w/d)' and 'Office Manager Vollzeit' are one job."""
    t = re.sub(r"\berfahrene in:.*|\(.*?\)|\b[mwfdx](?:\s?[/|]\s?[mwfdx]){1,3}\b", " ", (t or "").lower())
    return " ".join(w for w in re.findall(r"[a-zäöüß0-9+#]+", t) if w not in ("vollzeit", "teilzeit", "in", "ab", "sofort", "befristet", "unbefristet"))
def ad(j, radius):
    """A usable ad, or None when it is undated or outside the search area."""
    loc = (j.get("stellenlokationen") or [{}])[0].get("adresse", {}); d = (j.get("veroeffentlichungszeitraum") or {}).get("von"); km = j.get("entfernung")
    try: far = km is not None and float(km) > radius
    except (TypeError, ValueError): far = False
    if not d or far: return None
    return dict(title=j.get("stellenangebotsTitel"), ref=j.get("referenznummer"), date=d, town=loc.get("ort"), plz=loc.get("plz"), km=km, url=j.get("externeURL"))
def discover(store, city, radius, cfg):
    """Returns (employers, removed). Each employer has its deduplicated current ads."""
    s = cfg["search"]
    def one(a):
        t, p = a
        try: return _get(store, "v6/jobs", dict(wo=city, umkreis=radius, size=100, page=p, angebotsart=1, was=t)).get("ergebnisliste", [])
        except requests.RequestException as e: return [{"_error": f"{t}: {e}"}]
    todo = [(t, p) for t in s["job_titles"] for p in range(1, s["max_ad_pages_per_title"] + 1)]
    with cf.ThreadPoolExecutor(3) as ex: pages = list(ex.map(one, todo))
    out, removed, errors = {}, {}, []
    for j in (x for pg in pages for x in pg):
        if "_error" in j: errors.append(j["_error"]); continue
        f = j.get("firma")
        if not f: continue
        w = excluded(f, cfg["exclude_name_words"])
        if w: removed[f] = f"name contains '{w}'"; continue
        a = ad(j, radius)
        if a: out.setdefault(norm(f), dict(name=f, ads={}))["ads"][title_key(a["title"])] = a
    for e in out.values(): e["ads"] = list(e["ads"].values())
    return sorted(out.values(), key=lambda e: -len(e["ads"])), removed, errors
def by_name(store, city, radius, name):
    """One named employer (from search, a map or a person) with its own local ads, if any."""
    want = set(norm(name).split()); ads = {}
    if len(want) == 1 and next(iter(want)).startswith(city.lower()[:7]): return dict(name=name, ads=[])  # too generic to match ads safely
    for j in _get(store, "v6/jobs", dict(wo=city, umkreis=radius, size=100, page=1, angebotsart=1, was=name)).get("ergebnisliste", []):
        have = set(norm(j.get("firma") or "").split()); extra = have - want
        if want and want <= have and len(extra) <= 2 and not excluded(j["firma"], AGENCY) and (a := ad(j, radius)): ads[title_key(a["title"])] = a
    return dict(name=name, ads=list(ads.values()))
def detail(store, ref):
    return _get(store, "v4/jobdetails/" + base64.b64encode(ref.encode()).decode())
def ad_link(ref): return "https://www.arbeitsagentur.de/jobsuche/jobdetail/" + ref

GENDER = re.compile(r"\(\s*(?:m|w|f|d|x|i|gn|all genders?)\s*(?:[/|*,]\s*(?:m|w|f|d|x|i|gn)\s*){0,4}\)|\ball genders\b", re.I)
FILLED = re.compile(r"verstärkung gefunden|stelle (?:ist |wurde )?(?:bereits )?besetzt|nicht mehr (?:verfügbar|aktuell|online|ausgeschrieben)|no longer (?:available|accepting|open)|position (?:has been|is) filled", re.I)
def open_here(text, town_rx):
    """The ad's own page says where the job is and does not say it is filled. A town in the footer or in the text about the company is not enough."""
    return bool(text) and not FILLED.search(text) and bool(re.search(rf"(?:standort|arbeitsort|einsatzort|dienstort|location|büro)\w*\W{{0,20}}[^\n]{{0,60}}(?:{town_rx})", text, re.I) or re.search(rf"\b(?:in|für)\s+(?:{town_rx})", text[:500], re.I))
def career_page(store, home, town_rx, single_site, today):
    """Open jobs listed on the company's own career pages. A job counts as local when it names the town its own page places it there, or a source says the company has one office."""
    from . import fetch
    own = fetch.host(home); base = own.split(".")[-2] if "." in own else own
    ours = lambda u: fetch.host(u) == own or base in fetch.host(u)  # also karriere.firma.de and firma.jobs.personio.de
    seen, out, todo = set(), {}, [u for u, l in fetch.page(store, home).get("links", []) if ours(u) and re.search(r"karriere|career|jobs?\b|stellen", u + " " + l, re.I)]
    for u in list(dict.fromkeys(todo))[:3]:
        for link, text in fetch.page(store, u).get("links", []):
            if ours(link) and GENDER.search(text) and link not in seen and len(seen) < 40:
                seen.add(link); body = fetch.page(store, link).get("text", "")
                if FILLED.search(body) or not (single_site or re.search(town_rx, text + " " + link, re.I) or open_here(body, town_rx)): continue
                out.setdefault(title_key(text), dict(title=text, ref=None, date=today, town=None, plz=None, km=None, url=link, link=link))
    return list(out.values())
