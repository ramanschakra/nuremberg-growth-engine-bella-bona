"""The four things that can come from outside: text, picture, clip, voice. Each kind has one small signature, and
creative/settings.yaml says which provider is used. To add one (say a gateway with FLUX, Veo or ElevenLabs), write one function
with the same signature and add it to the table at the bottom. Layouts and checks never know who made what.

text(role, prompt, schema, room, ledger, image=None) -> dict
picture(prompt, size, out, refs, ledger, transparent) -> dict(source, usd)     writes a PNG to `out`
clip(prompt, seconds, out, ledger) -> dict(source, usd)                         writes an MP4 to `out`
voice(text, out, speaker, ledger) -> dict(source, usd)                          writes a WAV to `out`"""
import base64, datetime as dt, json, secrets, subprocess, sys
import requests
from .common import DATA, SETTINGS, Ledger, SpendLimit, env

P = SETTINGS["providers"]


class Refused(RuntimeError):
    """The provider will not do it (not verified, content policy). Trying again won't help."""


def _key(what): return f"{what}-{dt.datetime.now().timestamp()}-{secrets.token_hex(4)}"          # two calls in the same instant stay two entries


def _fail(r):
    if "spend_limit" in r.text or "insufficient_quota" in r.text: raise SpendLimit("OpenAI refuses every call: the spending limit of the API key or the account is used up. Only the owner of the key can change it.")
    err = (r.json().get("error") or {}) if "json" in r.headers.get("content-type", "") else {}
    msg = f"OpenAI {r.status_code}: {err.get('code') or ''} {(err.get('message') or '')[:250]}"
    raise (Refused if r.status_code in (400, 401, 403) else RuntimeError)(msg)


def openai_text(role, prompt, schema, room=3000, ledger=None, image=None):
    """image: a PNG or JPEG path the model should look at."""
    m, ledger, key = P["text"]["openai"][role], ledger or Ledger(), _key(role)
    content = [dict(type="input_text", text=prompt)]
    if image:
        kind = "jpeg" if str(image).endswith(("jpg", "jpeg")) else "png"
        content.append(dict(type="input_image", detail="high", image_url=f"data:image/{kind};base64," + base64.b64encode(open(image, "rb").read()).decode()))
    most = len((prompt + json.dumps(schema)).encode()) + 1500 + (20000 if image else 0)          # a token is at least one byte, so this is a true upper bound for the text
    ledger.reserve(key, (most * m["in"] + room * m["out"]) / 1e6, m["name"])
    r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, timeout=240,
                      json=dict(model=m["name"], input=[dict(role="user", content=content)], store=False, max_output_tokens=room, reasoning=dict(effort=m["effort"]),
                                text=dict(format=dict(type="json_schema", name="answer", strict=True, schema=schema))))
    if not r.ok: ledger.settle(key, 0); _fail(r)
    d = r.json()
    ledger.settle(key, (d["usage"]["input_tokens"] * m["in"] + d["usage"]["output_tokens"] * m["out"]) / 1e6)
    if d.get("status") != "completed": raise RuntimeError("OpenAI answer was cut off")
    return json.loads("".join(c["text"] for o in d["output"] if o["type"] == "message" for c in o["content"] if c["type"] == "output_text"))


def openai_picture(prompt, size, out, refs=(), ledger=None, transparent=True):
    m, ledger, key = P["picture"]["openai"], ledger or Ledger(), _key("picture")
    ledger.reserve(key, m["reserve_usd"], m["name"])
    f = dict(model=m["name"], prompt=prompt, size=size, quality=m["quality"], n=1, output_format="png", background="transparent" if transparent else "opaque")
    head = {"Authorization": "Bearer " + env("OPENAI_API_KEY")}
    if refs:
        r = requests.post("https://api.openai.com/v1/images/edits", headers=head, timeout=300, data=f, files=[("image[]", (f"ref{i}.png", open(p, "rb"), "image/png")) for i, p in enumerate(refs)])
    else: r = requests.post("https://api.openai.com/v1/images/generations", headers=head, timeout=300, json=f)
    if not r.ok: ledger.settle(key, 0); _fail(r)
    d = r.json(); u = d.get("usage")
    if not u: raise RuntimeError("no token count in the answer, the full reserve stays counted")
    i = u.get("input_tokens_details") or {}
    img = i.get("image_tokens", 0)
    usd = ((u["input_tokens"] - img) * m["text_in"] + img * m["image_in"] + u["output_tokens"] * m["image_out"]) / 1e6
    ledger.settle(key, usd)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(d["data"][0]["b64_json"]))
    return dict(source=m["name"], usd=round(usd, 5))


def no_clip(prompt, seconds, out, ledger=None):
    """Default: the scene stays an animated drawing. A clip file named in a brief is used without any provider."""
    return None


def piper_voice(text, out, speaker, ledger=None):
    """Free, runs on this Mac. speaker: a name from settings, for example 'microwave'."""
    s = P["voice"]["piper"]["speakers"][speaker]
    cmd = [sys.executable, "-m", "piper", "-m", str(DATA / "voices" / (s["model"] + ".onnx")), "-f", str(out), "--length-scale", str(s.get("slow", 1.0)), "--sentence-silence", str(s.get("pause", 0.1))]
    if "id" in s: cmd += ["-s", str(s["id"])]
    r = subprocess.run(cmd, input=text, text=True, capture_output=True)
    if r.returncode: raise RuntimeError("Piper: " + r.stderr[-300:])
    return dict(source="Piper " + s["model"], usd=0.0)


TABLE = dict(text=dict(openai=openai_text), picture=dict(openai=openai_picture), clip=dict(none=no_clip), voice=dict(piper=piper_voice))


def use(kind): return TABLE[kind][P[kind]["use"]]
