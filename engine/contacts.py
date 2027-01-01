"""Find a named HR, office or finance person on a company's own pages and job ads. Plain code, no AI: name and role must stand together."""
import re
from . import fetch
from .identify import MENU, NOTNAME
P = r"(?:(?:Dr|Prof|Dipl)\.[\w.\-]*\s+)*[A-ZÄÖÜ][a-zäöüßéè]+(?:-[A-ZÄÖÜ][a-zäöüßé]+)?(?:\s+(?:von|van|de|zu))?(?:[ \t]+[A-ZÄÖÜ][a-zäöüßéè]+(?:-[A-ZÄÖÜ][a-zäöüßé]+)?){1,2}"
KINDS = [  # how a role text is recognised; who comes first is persona_order in config.yaml
    ("HR lead", r"personalleit\w*|personalchef\w*|(?:leit\w*|head of|director|vp)\W+(?:\w+\W+){0,2}?(?:personal\w*|hr|people|human resources)|hr[- ]?(?:leit\w*|director|lead)|chief (?:people|human)\w*|people (?:&|and|und) (?:culture|organi[sz]ation)\w*"),
    ("Office manager", r"office[- ]?manag\w*|büroleit\w*|office[- ]?lead"),
    ("Workplace or facility", r"(?:facility|workplace)[- ]?manag\w*|leit\w* facility\w*"),
    ("Management assistant", r"assistenz der geschäftsf\w*|executive assistant"),
    ("HR", r"personalreferent\w*|personalabteilung|personalwesen|personalmanag\w*|personalsachbearb\w*|hr[- ]?(?:manag\w*|business partner|generalist\w*|specialist\w*|referent\w*)|human resources|people (?:manag\w*|partner\w*)|(?:people|personnel) contact|personnel|\bpersonal\b|\bhr\b"),
    ("Finance", r"\bcfo\b|finanzvorst\w*|chief financial|kaufmännische\w* (?:leit\w*|geschäftsf\w*)|leit\w* (?:finanzen|rechnungswesen)|head of finance"),
    ("Managing director", r"managing director|managing partner|geschäftsführ\w*|vorstand\w*|\bceo\b"),
    ("Other senior", r"prokurist\w*"),
    ("Recruiting", r"recruit\w*|talent acquisition")]
FIRM = re.compile(r"\b(?:gmbh|ag|kg|se|inc|ltd|eg|llc|mbh)\b|\b(?:von|der|bei|at|of)\s+(?!geschäft|personal|abteilung|finan|human|people|hr\b|office)[A-ZÄÖÜ]\w+", re.I)
NOISE = re.compile(r"public policy|personalagentur|berat|consult|software|vertrieb|sales|kunden|customer|bewerb|abteilung |referenz|\(m/w|m/w/d|werkstud|ausbildung|gesucht|\d{3}", re.I)
WORDS = re.compile(r"kammer|verband|gmbh|\bag\b|team|bewerb|unser|ihre?\b|dein|jetzt|mehr|fragen|abteilung|human|resources|office|manage|people|culture|recruit|business|senior|junior|leiter|head|nürnberg|ansprech|frau\b|herr\b|stellen|jobs?\b|benefit|datev|personal|finan|project|software|data|sales|account|monitoring|agents?\b|digital|engineering|podcast|zur\b|regierung|bezirk|landrat|empfang|zentrale|talent|acquisition|assistant|integration|arbeits", re.I)
def kind(role):
    """-> buyer type of a role text, or None"""
    if re.search(r"recruit|talent acq", role, re.I) and not re.search(r"leit|head|director", role, re.I): return "Recruiting"
    return next((k for k, rx in KINDS if re.search(rx, role, re.I)), None)
def order():
    """Buyer types from first to last choice, as set in config.yaml. Types left out there come last."""
    from . import run
    first = run.config().get("persona_order") or []; return first + [k for k, _ in KINDS if k not in first]
def is_name(n): return bool(re.fullmatch(P, n)) and not NOTNAME.search(n) and not MENU.search(n) and not WORDS.search(n)
def people(text):
    """Name and role in one line, or on two lines next to each other. -> [(name, role, quote)]"""
    L = [re.sub(r"[*#•]+", " ", l).strip(" -|:") for l in text.split("\n")]; L = [l for l in L if l]; out = []
    clean = lambda n: re.sub(r"^(?:Frau|Herrn?|Ansprechpartner(?:in)?:?)\s+", "", n.strip())
    for i, l in enumerate(L):
        if len(l) < 140:
            for m in re.finditer(rf"({P})\s*(?:\(|,|–|—|\||-\s)\s*([^()|]{{2,60}})", l):
                r = m[2].strip(" ),.;"); 
                if is_name(clean(m[1])) and kind(r) and not NOISE.search(r): out.append((clean(m[1]), r, m[0].strip()))
        if i + 1 < len(L) and is_name(clean(l)) and len(L[i + 1]) < 70 and kind(L[i + 1]) and not NOISE.search(L[i + 1]) and not is_name(L[i + 1]): out.append((clean(l), L[i + 1].strip("()"), l + " " + L[i + 1]))
    return out
def other_firm(line, tk):
    """A customer or partner quoted on the page: the line names a firm that is not this company."""
    return bool(FIRM.search(line)) and not any(t in line.lower() for t in tk)
def find(store, c, ads=20):
    """Up to 16 of the company's own pages and 20 of its ads. -> evidence rows, best buyer type first"""
    from . import jobs
    from .identify import tokens
    tk = tokens(c["name"])
    own = fetch.host(c["home"]); home = fetch.page(store, c["home"]); rx = r"team|kontakt|contact|ansprechpartner|karriere|career|jobs?\b|ueber-uns|über uns|about|unternehmen|personal"
    skip = re.compile(r"datenschutz|privacy|referenz|blog|news|kunden|\.pdf|\.jpg|login|(?<!ansprech)partner|gremien|erfolg|case|stories", re.I)
    links = lambda p, x: [u for u, l in p.get("links", []) if fetch.host(u) == own and re.search(x, u + " " + l, re.I) and not skip.search(u)]
    first = list(dict.fromkeys(links(home, rx)))[:8]; more = list(dict.fromkeys(u for f in first for u in links(fetch.page(store, f), r"team|ansprechpartner|kontakt|contact") if u not in first))[:4]
    base = c["home"].split("/", 3); base = "/".join(base[:3]); usual = [u for u in (base + p for p in ("/team", "/ansprechpartner", "/kontakt", "/karriere")) if not any(x.rstrip("/").endswith(u.rsplit("/", 1)[1]) for x in first + more)]
    src = [(u, fetch.page(store, u).get("text") or "", None) for u in [c["home"]] + first + more + usual]
    for a in c.get("ads", [])[:ads]:
        try: src.append((jobs.ad_link(a["ref"]), fetch.html_text(jobs.detail(store, a["ref"]).get("stellenangebotsBeschreibung") or ""), a.get("date")) if a.get("ref") else (a["link"], fetch.page(store, a["link"]).get("text") or "", a.get("date")))
        except Exception: continue
    out = {}
    for u, t, d in src:
        for n, r, q in people(t):
            i = t.find(n); line = t[i:i + 160].split("\n"); near = " ".join(line[:2]) if kind(line[0]) is None else line[0]
            if other_firm(near, tk) or any(w in n.lower().split() for w in tk): continue
            out.setdefault(n, dict(field="person", value=f"{n}, {r}", quote=q[:300], url=u, date=d, kind=kind(r)))
    rank = order(); return sorted(out.values(), key=lambda e: rank.index(e["kind"]))[:5]
