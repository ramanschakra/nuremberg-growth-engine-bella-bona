"""Optional local extra: member lists named in config.yaml. Cities without an entry simply skip this."""
import re
from . import fetch
SOCIAL = re.compile(r"linkedin|instagram|facebook|xing|youtube|twitter|x\.com|tiktok|google|hsforms|vimeo|github|meetup|eventbrite", re.I)
def discover(store, city, cfg):
    out, notes = {}, []
    for d in (cfg.get("directories") or {}).get(city, []):
        n0 = len(out)
        for i in range(1, d.get("pages", 1) + 1):
            u = d["url"] + (f"?page={i}" if d.get("pages") else ""); p = fetch.page(store, u)
            if "error" in p: notes.append(f"{u}: {p['error']}"); continue
            for link, label in p["links"]:
                own = fetch.host(link) == fetch.host(p["url"])
                if d.get("member_path"):
                    if own and d["member_path"] in link and link.rstrip("/") != d["url"].rstrip("/") and len(label) > 2: out.setdefault(label, dict(name=label, ads=[], website_hint=None))
                elif not own and link.startswith("http") and not SOCIAL.search(link):
                    h = fetch.host(link); out.setdefault(h, dict(name=re.sub(r"[-.]", " ", h.rsplit(".", 1)[0]), ads=[], website_hint=link))
        notes.append(f"{d['url']}: {len(out) - n0} names")
    return list(out.values()), notes
