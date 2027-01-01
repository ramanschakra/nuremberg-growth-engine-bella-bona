"""Turns a finished ad (texts plus layout) into files: PNG, PDF, MP4. Chrome draws, FFmpeg packs. No AI in here."""
import concurrent.futures as cf, io, json, multiprocessing as mp, re, subprocess, tempfile
import imageio_ffmpeg
from PIL import Image
from playwright.sync_api import sync_playwright
from .common import HERE, SETTINGS

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SIZES = dict(square=(1080, 1080), tall=(1080, 1920), page=(1080, 1350), a4=(794, 1123))
MEASURE = (HERE / "layouts" / "measure.js").read_text()


def size_of(layout, page):
    return SIZES[re.search(rf'data-page="{page}"[^>]*data-size="(\w+)"', (HERE / "layouts" / f"{layout}.html").read_text())[1]]


class Studio:
    """One browser for a whole batch. with Studio() as s: s.png(...)"""

    def __enter__(self):
        self.pw = sync_playwright().start()
        try: self.browser = self.pw.chromium.launch(channel="chrome")
        except Exception: self.browser = self.pw.chromium.launch()
        return self

    def __exit__(self, *a):
        self.browser.close(); self.pw.stop()

    def open(self, layout, page, copy, data, t=0, scale=1):
        """A page with the ad's texts in it. Script errors and missing pictures stop the ad."""
        w, h = size_of(layout, page)
        ctx = self.browser.new_context(viewport=dict(width=w, height=h), device_scale_factor=scale)   # right size from the start: resizing later tiled the picture at double resolution
        p, errors = ctx.new_page(), []
        p.on("pageerror", lambda e: errors.append(str(e)))
        ad = dict(page=page, copy=copy, data=data, t=t, colours=SETTINGS["brand"]["colours"])
        p.add_init_script("window.AD=" + json.dumps(ad, ensure_ascii=False))
        p.goto((HERE / "layouts" / f"{layout}.html").as_uri())
        try: p.wait_for_function("window.ready===true", timeout=15000)
        except Exception: raise RuntimeError(f"{layout}/{page}: " + "; ".join(errors or ["the page did not finish"])) from None
        return p

    def png(self, layout, page, copy, data, out, t=0, scale=1):
        """-> what the browser measured on this page (text sizes, overflow, contrast)."""
        p = self.open(layout, page, copy, data, t, scale)
        p.screenshot(path=str(out), animations="disabled")
        facts = self.measure(p)
        p.context.close()
        return facts

    def measure(self, p):
        """Text boxes from the browser, contrast from the real pixels behind the text."""
        boxes = p.evaluate(MEASURE)
        p.add_style_tag(content="section *{color:transparent!important}[data-strike]{visibility:hidden!important}").evaluate("e=>e.id='hide'")
        bg = Image.open(io.BytesIO(p.screenshot())).convert("RGB")
        p.evaluate("document.getElementById('hide').remove()")
        z = bg.width / p.viewport_size["width"]          # print pages are drawn at double size
        for b in boxes:
            b["text"] = b["text"].replace("\u00a0", " ")
            x0, y0, x1, y1 = (max(0, int(v * z)) for v in (b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]))
            if x1 <= x0 or y1 <= y0 or x0 >= bg.width or y0 >= bg.height: b["contrast"] = 21; continue
            px = bg.crop((x0, y0, min(x1, bg.width), min(y1, bg.height))).resize((1, 1), Image.BOX).getpixel((0, 0))
            b["contrast"] = round(contrast(b["color"], px), 2)
        return boxes

    def pdf(self, layout, page, copy, data, out):
        p = self.open(layout, page, copy, data)
        w, h = size_of(layout, page)
        p.add_style_tag(content=f"@page{{size:{w}px {h}px;margin:0}}")
        p.pdf(path=str(out), width=f"{w}px", height=f"{h}px", print_background=True, page_ranges="1")
        p.context.close()

    def video(self, layout, page, copy, data, seconds, fps, out, probe=(), stills=None):
        """Every frame is drawn on its own, so it never stutters. Three browsers share the frames. `probe`: moments at which the texts are measured."""
        w, h = size_of(layout, page); n = round(seconds * fps)
        with tempfile.TemporaryDirectory() as d:
            step = -(-n // WORKERS)
            with cf.ProcessPoolExecutor(WORKERS, mp_context=mp.get_context("spawn")) as pool:
                jobs = [pool.submit(_frames, layout, page, copy, data, range(a, min(n, a + step)), fps, d) for a in range(0, n, step)]
                p, seen = self.open(layout, page, copy, data), []
                for t in probe:
                    p.evaluate(f"seek({t})"); seen.append((t, self.measure(p)))
                    if stills: p.screenshot(path=str(stills / f"{len(seen):02d}.png"))
                p.context.close()
                for j in jobs: j.result()
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", f"{d}/%05d.jpg", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                            "-vf", f"scale={w}:{h}:in_range=pc:out_range=tv,format=yuv420p", "-movflags", "+faststart", str(out)], check=True)
        return seen


WORKERS = 3


def _frames(layout, page, copy, data, which, fps, folder):
    with Studio() as s:
        p = s.open(layout, page, copy, data)
        for i in which:
            p.evaluate(f"seek({i / fps})"); p.screenshot(path=f"{folder}/{i:05d}.jpg", type="jpeg", quality=95)


def contrast(css, rgb):
    """The WCAG formula: 21 is black on white, 4.5 is the usual minimum, 3 for large text."""
    def lum(c):
        c = [v / 255 for v in c]; c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    c = [float(v) for v in re.findall(r"[\d.]+", css[css.index("("):])[:3]]          # "rgb(1, 2, 3)" or "color(srgb 0.1 0.2 0.3)"
    if css.startswith("color("): c = [v * 255 for v in c]
    a, b = sorted((lum(c), lum(rgb)), reverse=True)
    return (a + .05) / (b + .05)


def pages_to_pdf(pngs, out):
    """Swipeable pages as one PDF, sharp enough for LinkedIn."""
    first, *rest = [Image.open(p).convert("RGB") for p in pngs]
    first.save(out, save_all=True, append_images=rest, resolution=144, quality=92)


def sheet(pngs, out, height=900, per_row=4):
    """Several pictures side by side, for the AI look and the gallery."""
    ims = [Image.open(p).convert("RGB") for p in pngs]; ims = [i.resize((round(i.width * height / i.height), height)) for i in ims]
    w, rows = max(i.width for i in ims) + (24 if len(ims) > 1 else 0), -(-len(ims) // per_row)
    s = Image.new("RGB", (w * min(per_row, len(ims)), height * rows), "white")
    for n, i in enumerate(ims): s.paste(i, (n % per_row * w, n // per_row * height))
    s.save(out, quality=88)


def mp3(wav, out): subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "160k", str(out)], check=True)


def add_sound(video, wav, out):
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(video), "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)], check=True)


def probe(path):
    """Size, length and codecs of a video, read back from the finished file."""
    s = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s); v = re.search(r"Video: (\w+).*?(\d{3,5})x(\d{3,5})", s)
    return dict(seconds=int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]) if d else 0, codec=v[1] if v else None, size=[int(v[2]), int(v[3])] if v else None, audio="Audio:" in s)
