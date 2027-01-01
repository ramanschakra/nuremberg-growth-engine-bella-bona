"""Third source: offices with a website on OpenStreetMap. Works for any city and does not depend on hiring."""
import re, requests
from . import identify
KINDS = "company|it|insurance|financial|financial_advisor|tax_advisor|accountant|lawyer|engineer|architect|consulting|advertising_agency|telecommunication|energy_supplier|research|newspaper|publisher|marketing|logistics|software|bank"
def discover(store, city, radius):
    k = f"osm:{city}:{radius}"; hit = store.get(k, 14)
    if hit is None:
        c = identify.geocode(store, city + ", Deutschland")
        if not c: return []
        a = f"(around:{radius * 1000},{c[0]},{c[1]})"
        q = f'[out:json][timeout:50];(nwr["office"~"^({KINDS})$"]["name"]{a};nwr["industrial"]["name"]["website"]{a};nwr["man_made"="works"]["name"]{a};);out tags center;'
        r = requests.post("https://overpass-api.de/api/interpreter", data=dict(data=q), headers={"User-Agent": "LeadResearch/0.1"}, timeout=60); r.raise_for_status()
        hit = store.put(k, [dict(tags=e["tags"], at=[e.get("lat") or e["center"]["lat"], e.get("lon") or e["center"]["lon"]]) for e in r.json()["elements"]])
    out = []
    for e in hit:
        t = e["tags"]; w = t.get("website") or t.get("contact:website") or t.get("url")
        out.append(dict(name=t["name"], ads=[], website_hint=w, kind=t.get("office") or t.get("industrial") or "works", street=" ".join(x for x in (t.get("addr:street"), t.get("addr:housenumber")) if x), plz=t.get("addr:postcode"), town=t.get("addr:city"), at=e["at"]))
    return out
