"""The free rehearsal. Same signatures as the real providers, but nobody is asked and nothing is paid. Every text and picture is an obvious placeholder.
The ledger still gets an entry per call, with what such a call has really cost on average so far, so the run ends with an estimate."""
import hashlib, re
from PIL import Image, ImageDraw
from .common import SETTINGS, Ledger
from .providers import P, TABLE, _key

PARTS = "ba ko li mu ra te no si vek fe gam lor pen tis wan zol".split()      # nonsense syllables, as long as German words, never by chance a real line
COST = dict(writer=0.0035, checker=0.0004, picture=0.042)       # fallback; replaced by the averages of the real ledger
FAULTS = 6                                                      # every sixth text order is wrong on purpose the first time, to rehearse the way back


def averages():
    seen = {}
    for k, v in Ledger().entries().items():
        if v["settled"] and v["usd"]: seen.setdefault(k.split("-")[0], []).append(v["usd"])
    return COST | {k: round(sum(v) / len(v), 6) for k, v in seen.items() if k in COST and len(v) > 1}


def filler(seed, most):
    """Placeholder words, nearly as long as allowed, so the rehearsal shows whether long texts fit."""
    out, i = "", 0
    while True:
        n = int(hashlib.sha256(f"{seed}{i}".encode()).hexdigest(), 16); w = "".join(PARTS[n >> 8 * j & 15] for j in range(1 + n % 5)); i += 1
        if len(out) + len(w) + 2 > most: return (out[:1].upper() + out[1:] or "Probe"[:most - 1]) + "."
        out += (" " if out else "") + w


def text(role, prompt, schema, room=3000, ledger=None, image=None):
    m = P["text"]["openai"][role]; key = _key(role)
    ledger.reserve(key, ((len((prompt + str(schema)).encode()) + 1500 + (20000 if image else 0)) * m["in"] + room * m["out"]) / 1e6, "rehearsal, " + m["name"]); ledger.settle(key, AVERAGE[role])
    props, seed = schema["properties"], hashlib.sha256(prompt.encode()).hexdigest()
    if "problems" in props: return dict(problems=[])
    if "layout" in props: o = props["layout"]["enum"]; return dict(layout=o[int(seed, 16) % len(o)], hook_en="(placeholder, English headline)", reason="Placeholder: chosen by chance, so form and headline may not match.", picture="Placeholder: an object from the brief." if "needs a picture" in prompt.lower() else "")
    wrong = int(seed, 16) % FAULTS == 0 and "was refused" not in prompt
    return {k: dict(de=("Lecker. " if wrong and i == 0 else "") + filler(seed + k, int(re.search(r"at most (\d+)", d["description"])[1]) - (8 if wrong and i == 0 else 0)), en="(placeholder)") for i, (k, d) in enumerate(props.items())}


def picture(prompt, size, out, refs=(), ledger=None, transparent=True):
    key = _key("picture"); ledger.reserve(key, P["picture"]["openai"]["reserve_usd"], "rehearsal picture"); ledger.settle(key, AVERAGE["picture"])
    w, h = map(int, size.split("x")); im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im); seed = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
    d.rounded_rectangle((w * .1, h * .15, w * .9, h * .85), 60, fill="#FE84B0", outline="#1D0505", width=10)
    for x in (.36, .64): d.ellipse((w * x - 90, h * .5 - 90, w * x + 90, h * .5 + 90), fill="#F9FFE9"); d.ellipse((w * x - 40 + seed % 50, h * .5 - 30, w * x + 30 + seed % 50, h * .5 + 40), fill="#1D0505")
    out.parent.mkdir(parents=True, exist_ok=True); im.save(out); return dict(source="placeholder, drawn in code", usd=AVERAGE["picture"])


AVERAGE = COST
def switch_on():
    global AVERAGE
    AVERAGE = averages(); TABLE["text"]["dry"], TABLE["picture"]["dry"] = text, picture; P["text"]["use"] = P["picture"]["use"] = "dry"
