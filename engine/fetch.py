"""Polite page reader: obeys robots.txt, waits between requests, saves every page."""
import re, time, threading, socket, ipaddress, urllib.parse as up, urllib.robotparser as rp, requests
import warnings
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
UA = "Mozilla/5.0 (compatible; LeadResearch/0.1)"
_last, _lock, _robots = {}, threading.Lock(), {}
def host(u): return up.urlparse(u).netloc.lower().removeprefix("www.")
class Blocked(requests.RequestException): pass
def safe(u):
    """Only public web addresses: a link on a page must never lead to this Mac or the home network."""
    x = up.urlparse(u)
    if x.scheme not in ("http", "https") or not x.hostname or x.port not in (None, 80, 443): raise Blocked("address not allowed")
    try: ips = {i[4][0] for i in socket.getaddrinfo(x.hostname, None)}
    except (socket.gaierror, UnicodeError): raise requests.ConnectionError("unknown host")
    if not all(ipaddress.ip_address(i.split("%")[0]).is_global for i in ips): raise Blocked("address not allowed")
def get(u, timeout):
    """GET that checks every redirect before following it, and stops at 3 MB."""
    for _ in range(6):
        safe(u); r = requests.get(u, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.7"}, timeout=timeout, allow_redirects=False, stream=True)
        if not r.is_redirect:
            r._content = r.raw.read(3_000_000, decode_content=True); return r
        u = up.urljoin(u, r.headers["location"]); r.close()
    raise requests.TooManyRedirects()
def _allowed(u):
    h = up.urlparse(u).netloc
    if h not in _robots:
        p = rp.RobotFileParser()
        try:
            r = get(f"{up.urlparse(u).scheme}://{h}/robots.txt", (4, 8))
            p.parse(r.text.splitlines() if r.ok else [])
        except requests.RequestException: p.parse([])
        _robots[h] = p
    return _robots[h].can_fetch(UA, u)
def page(store, url):
    """-> dict(url,text,links,title,date) or dict(url,error)"""
    hit = store.get("page:" + url, 14)
    if hit: return hit | dict(text=hit.get("text", "").replace("\xad", ""))
    try:
        if not _allowed(url): return store.put("page:" + url, dict(url=url, error="robots.txt does not allow it"))
        with _lock:
            wait = _last.get(host(url), 0) + 1.0 - time.time(); _last[host(url)] = max(time.time(), time.time() + wait)
        if wait > 0: time.sleep(wait)
        r = get(url, (4, 12))
        r.raise_for_status()
        if "html" not in r.headers.get("content-type", ""): return dict(url=url, error="not a web page")
        if "charset" not in r.headers.get("content-type", "").lower(): r.encoding = r.apparent_encoding
    except requests.RequestException as e: return dict(url=url, error=type(e).__name__)
    s = BeautifulSoup(r.text, "lxml")
    m = s.find("meta", property="article:published_time"); t = s.find("time", datetime=True)
    date = (m and m.get("content") or t and t["datetime"] or "")[:10] or None
    links = [[up.urljoin(r.url, a["href"]).split("#")[0], a.get_text(" ", strip=True)[:80]] for a in s.find_all("a", href=True) if not a["href"].startswith(("mailto", "tel", "javascript"))]
    for x in s(["script", "style", "noscript", "svg"]): x.decompose()
    text = re.sub(r"[ \t\xa0]+", " ", s.get_text("\n", strip=True).replace("\xad", ""))
    return store.put("page:" + url, dict(url=r.url, title=(s.title.get_text(strip=True) if s.title else ""), text=text[:60000], links=links[:600], date=date))
def html_text(h): return BeautifulSoup(h or "", "lxml").get_text("\n", strip=True)
def published(store, url):
    """Publishing date a page carries in its hidden data or next to its headline. -> 'YYYY-MM-DD' or None"""
    k = "pub:" + url; hit = store.get(k, 30)
    if hit is not None: return hit or None
    d = ""
    try:
        if _allowed(url):
            h = get(url, (4, 12)); h.raise_for_status(); t = h.text
            m = re.search(r'"datePublished"\s*:\s*"(20\d\d-\d\d-\d\d)', t) or re.search(r'(?:article:published_time|name="date"|itemprop="datePublished")[^>]*content="(20\d\d-\d\d-\d\d)', t)
            if m: d = m[1]
            else:
                s = BeautifulSoup(t, "lxml"); h1 = s.find("h1"); near = " ".join(x.get_text(" ", strip=True) for x in ([h1.parent] if h1 and h1.parent else []))[:400]
                m = re.search(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?(20\d\d)\b", near)
                if m and int(m[2]) <= 12: d = f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    except requests.RequestException: pass
    return store.put(k, d) or None
