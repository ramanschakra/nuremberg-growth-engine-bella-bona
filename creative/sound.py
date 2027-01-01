"""Voice and simple noises for the ads. The noises are calculated here, nothing is downloaded. The voice comes from providers.py."""
import re, tempfile, pathlib, wave
import numpy as np
from .common import SETTINGS
from .providers import use

SR = 44100


def read(path):
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2: a = a.reshape(-1, 2).mean(1)
        return np.interp(np.arange(0, len(a), w.getframerate() / SR), np.arange(len(a)), a).astype(np.float32)


def write(path, a):
    """Same loudness for every ad, never clipped."""
    a = a / max(1e-6, np.abs(a).max()) * .89
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((a * 32767).astype(np.int16).tobytes())


def t(sec): return np.arange(int(sec * SR)) / SR
def fade(a, i=.01, o=.05):
    n, m = int(i * SR), int(o * SR); a = a.copy(); a[:n] *= np.linspace(0, 1, n); a[-m:] *= np.linspace(1, 0, m); return a
def noise(sec, low):
    """Soft noise: `low` is how dull it is."""
    a = np.random.default_rng(7).normal(size=int(sec * SR)); k = np.ones(low) / low
    a = np.convolve(a, k, "same"); return a / np.abs(a).max()


NOISES = {                                # name -> function(seconds)
    "hum": lambda s=1: fade(.06 * (np.sin(2 * np.pi * 100 * t(s)) + .5 * np.sin(2 * np.pi * 200 * t(s)) + .25 * np.sin(2 * np.pi * 300 * t(s))) * (1 + .12 * np.sin(2 * np.pi * 3 * t(s))), .2, .05),
    "ding": lambda s=1.4: .55 * sum(g * np.sin(2 * np.pi * f * t(s)) for f, g in ((1976, 1), (3951, .35), (5300, .15))) * np.exp(-t(s) * 4.2),
    "beep": lambda s=.45: fade(.25 * np.sin(2 * np.pi * 1000 * t(s))),
    "thud": lambda s=.22: (.55 * np.sin(2 * np.pi * (150 * t(s) - 190 * t(s) ** 2)) + .25 * noise(s, 60)) * np.exp(-t(s) * 22),
    "door": lambda s=.3: (.7 * noise(s, 14) * np.exp(-t(s) * 40) + .5 * np.sin(2 * np.pi * 90 * t(s)) * np.exp(-t(s) * 18)),
    "paper": lambda s=.45: fade(.28 * noise(s, 3) * np.sin(np.pi * t(s) / s) ** 2),
}


ONES = "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn".split()
TENS = "zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig".split()


def number(n): return ONES[n] if n < 20 else ((("ein" if n % 10 == 1 else ONES[n % 10]) + "und") if n % 10 else "") + TENS[n // 10 - 2]


def say(text):
    """How the voice has to read a text: 12:04 becomes zwölf Uhr vier, Lunch becomes Lansch. What people see stays as it is."""
    text = re.sub(r"\b(\d{1,2}):(\d\d)\b", lambda m: (number(int(m[1])) + " Uhr" + ("" if m[2] == "00" else " " + number(int(m[2])))).replace("eins Uhr", "ein Uhr"), text)
    for a, b in SETTINGS["say"].items(): text = text.replace(a, b)
    return re.sub(r"\b\d{1,2}\b", lambda m: number(int(m[0])), text)


def speak(text, speaker):
    """One line, trimmed. pitch below 1 is deeper; `robot` adds the tinny sound of a small speaker."""
    s = SETTINGS["providers"]["voice"]["piper"]["speakers"][speaker]
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.wav"; got = use("voice")(text, f, speaker); a = read(f)
    p = s.get("pitch", 1)
    if p != 1: a = np.interp(np.arange(0, len(a), p), np.arange(len(a)), a)
    if s.get("robot"):
        x = t(len(a) / SR)[:len(a)]; a = a[:len(x)]
        a = .72 * a + .38 * a * np.sin(2 * np.pi * 62 * x); d = int(.011 * SR); a[d:] += .32 * a[:-d]
    on = np.nonzero(np.abs(a) > .012)[0]
    a = a[max(0, on[0] - 400):on[-1] + 2200] if len(on) else a
    return fade(a / max(1e-6, np.abs(a).max()) * .8, .005, .04), got


def put(track, a, at):
    i = int(at * SR); n = min(len(a), len(track) - i)
    if n > 0: track[i:i + n] += a[:n]


def for_video(cue):
    """Voice and noises at fixed moments. -> (sound, problems): a line that runs into the next one is reported."""
    tr, bad = np.zeros(int(cue["seconds"] * SR), np.float32), []
    for name, *rest in ([n, at, *r] for at, n, *r in cue.get("sounds", [])): put(tr, NOISES[name](*rest[1:]) * .8, rest[0])
    v = cue.get("voice", [])
    for i, (at, who, text) in enumerate(v):
        a, _ = speak(text, who); put(tr, a, at)
        end, nxt = at + len(a) / SR, v[i + 1][0] if i + 1 < len(v) else cue["seconds"]
        if end > nxt + .05: bad.append(f"spoken line {i + 1} runs {end - nxt:.1f} s into the next one")
    return tr, bad


def for_audio(script):
    """Lines one after the other. -> (sound, captions with real times, loudness per frame at 30 a second)"""
    parts, caps, at = [np.zeros(int(.25 * SR), np.float32)], [], .25
    for key, who, text, after in script:
        a, _ = speak(text, who)
        gap = NOISES[after]() * .8 if isinstance(after, str) else np.zeros(int(after * SR))
        if after == "beep": gap = np.concatenate([np.zeros(int(.12 * SR)), gap, np.zeros(int(.25 * SR))])
        caps.append([round(at, 3), round(at + (len(a) + len(gap)) / SR, 3), key, who]); parts += [a, gap]; at = caps[-1][1]
    caps[0][0] = 0; tr = np.concatenate(parts).astype(np.float32)
    n = SR // 30; lv = np.sqrt([np.mean(tr[i:i + n] ** 2) for i in range(0, len(tr), n)])
    return tr, caps, [round(float(x), 3) for x in np.clip(lv / np.percentile(lv, 97), 0, 1)]
