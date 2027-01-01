"""Build 3 service, on this Mac only (127.0.0.1:8780). It shows finished files read-only, with seeking in videos, and takes two orders from
n8n: make ads, and decide what goes into the "Creatives" tab. It has no function that can publish or send anything.
python -m creative.server"""
import http.server, json, mimetypes, re, secrets, threading, time
from urllib.parse import unquote, urlparse
from . import batch, briefing, pipeline, sheet
from .common import DATA, OUT, SETTINGS, load, save

PORT = 8780
STORY = "carousel + notice + video"        # one brief, three formats, one story
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
WORK = threading.Lock()                   # one order at a time
TYPES = {".html", ".png", ".jpg", ".pdf", ".mp4", ".mp3", ".csv"}


def find(path):
    """Only plain files lying directly in the folder of a batch that settings.yaml shows. Anything else does not exist."""
    m = re.fullmatch(r"/([a-z0-9-]+)/([A-Za-z0-9][A-Za-z0-9_-]*\.[a-z0-9]+)", unquote(urlparse(path).path))
    f = m and m[1] in SETTINGS["service"]["shows"] and OUT / m[1] / m[2]
    return f if f and f.suffix in TYPES and f.is_file() and not f.is_symlink() else None


def single(order):
    """One brief from the form -> a batch with one idea, in one or three formats. Everything is checked against what the settings and layouts know."""
    base, text = briefing.read(), lambda k, n: re.sub(r"\s+", " ", str(order.get(k) or "")).strip()[:n]
    layout, fmt, city = text("layout", 30), text("format", 30), text("city", 30) or base["city"]
    if city not in SETTINGS["cities"]: raise ValueError("city is not in creative/settings.yaml: " + city)
    if not layout and not fmt: layout, fmt = "words", STORY          # the form may leave this open
    if text("palette", 10) not in ("", *SETTINGS["auto"]["colours"]): raise ValueError("unknown colour")
    fmts = STORY.split(" + ") if (layout, fmt) == ("words", STORY) else [fmt]
    if not all((pipeline.BOOK.get(layout, {}).get(f) or {}).get("slots") for f in fmts): raise ValueError(f"the AI can write these forms: {', '.join(ready())}")
    if not text("angle", 300): raise ValueError("the angle is empty")
    if text("cta", 20) and text("cta", 20) not in SETTINGS["other_ctas"]: raise ValueError("unknown call to action")
    hook = [text("hook", 80), text("hook_en", 80) or text("hook", 80)] if text("hook", 80) else None
    name = f"brief-{time.strftime('%m%d-%H%M%S')}-{secrets.token_hex(2)}"          # two orders in the same second stay apart
    return dict(batch="form", city=city, language="German", ideas={name: dict(persona=text("persona", 40) or "Office manager", angle=text("angle", 300), layout=layout, hook=hook, wish=text("wish", 200) or None, cta=text("cta", 20) or None, joke_numbers=["12", "1", "2"], ads={f: dict(palette=text("palette", 10) or "green") for f in fmts})})


def ready(): return [f"words/{STORY}"] + [f"{l}/{f}" for l, x in pipeline.BOOK.items() for f, s in x.items() if isinstance(s, dict) and s.get("slots") and not x.get("picture") and "script" not in s and len(s["slots"]) < 10]          # no paid pictures and no audio from the form


def make(order):
    """-> the records of the ads that were just made. mode: single (one brief) or batch (the automatic run of all briefs in batch-nuernberg.yaml; finished ads are kept).
    With only: one idea of the hand-written style examples is drawn again."""
    if order.get("mode") == "single":
        b = single(order); recs = pipeline.run(briefs=b); new = next(iter(b["ideas"]))
        keep = [r for r in recs if r["idea"] == new]; old = load(DATA / "form.json", []); save(DATA / "form.json", old + keep)
        return keep
    if order.get("mode") != "batch": raise ValueError("mode must be single or batch")
    only = str(order.get("only") or "") or None
    if not only: batch.run(); return load(OUT / batch.read()["batch"] / "batch.json", [])
    if only not in briefing.read()["ideas"]: raise ValueError("unknown idea: " + only)
    known = {a["id"] for a in briefing.ads(briefing.read(), only)}
    return [r for r in pipeline.run(only) if r["id"] in known]


def for_sheet():
    """Every real ad. A rehearsal never gets there, and the hand-written examples say what they are."""
    hand = briefing.read()["batch"]
    return [r | (dict(notes=["style example, text written by hand", *(r.get("notes") or [])]) if b == hand else {}) for b in SETTINGS["service"]["shows"] if not b.endswith("-dry") for r in load(OUT / b / "batch.json", [])]


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"; timeout = 30          # a sender who stops halfway is let go

    def log_message(self, *a): pass

    def reply(self, code, body=b"", kind="text/plain; charset=utf-8", **head):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Cache-Control", "no-cache")
        for k, v in head.items(): self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS: return self.reply(403, b"only on this Mac")   # stops other websites from reading along
        if self.path == "/": return self.reply(302, Location=f"/{SETTINGS['service']['shows'][0]}/gallery.html")
        f = find(self.path)
        if not f: return self.reply(404, b"not found")
        body, kind = f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        r = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if not r or not (r[1] or r[2]): return self.reply(200, body, kind, Accept_Ranges="bytes")
        a = int(r[1]) if r[1] else max(0, len(body) - int(r[2])); b = min(int(r[2]) if r[1] and r[2] else len(body) - 1, len(body) - 1)
        if a > b: return self.reply(416, Content_Range=f"bytes */{len(body)}")
        self.reply(206, body[a:b + 1], kind, Accept_Ranges="bytes", Content_Range=f"bytes {a}-{b}/{len(body)}")

    do_HEAD = do_GET

    def do_POST(self):
        """Only n8n on this Mac: a browser page cannot send this header without asking first, and it never gets a yes."""
        if self.headers.get("Host") not in HOSTS or self.headers.get("Origin") or self.headers.get("X-Creative") != "n8n": return self.answer(403, dict(error="only n8n on this Mac"))
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0: return self.answer(400, dict(error="bad length"))
            if n > 5_000_000: return self.answer(413, dict(error="too large"))
            d = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(d, dict): raise ValueError("the order must be an object")
            if self.path == "/make":
                if not WORK.acquire(blocking=False): return self.answer(409, dict(error="another order is still being worked on"))
                try: recs = make(d)
                finally: WORK.release()
                return self.answer(200, dict(made=sum(r["state"] == "passed" for r in recs), a_person_must_decide=[f"{r['id']}: {'; '.join(r['reasons'])}" for r in recs if r["state"] == pipeline.DECIDE], stopped=[f"{r['id']}: {'; '.join(r['reasons'])}" for r in recs if r["state"] not in (pipeline.PASSED, pipeline.DECIDE)], gallery=f"http://127.0.0.1:{PORT}/{'form' if d['mode'] == 'single' else SETTINGS['service']['shows'][0] if d.get('only') else batch.read()['batch']}/gallery.html"))
            if self.path == "/sheet":
                recs = for_sheet()
                return self.answer(200, sheet.sync(recs, d.get("rows") or []))
            self.answer(404, dict(error="not found"))
        except (ValueError, KeyError) as e: self.answer(400, dict(error=str(e)))
        except Exception as e: self.answer(500, dict(error=f"{type(e).__name__}: {str(e)[:200]}"))

    def answer(self, code, d): self.reply(code, json.dumps(d, ensure_ascii=False).encode(), "application/json")


if __name__ == "__main__":
    print(f"http://127.0.0.1:{PORT}/", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
