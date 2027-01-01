"""Shared by Build 2: settings, files and a spending limit of its own. Nothing in this folder can contact a company."""
import contextlib, datetime as dt, fcntl, json, os, pathlib, re
import requests, yaml
from engine.llm import env  # reads .env, nothing else is shared with Build 1

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "outreach"
SETTINGS = yaml.safe_load((ROOT / "outreach" / "settings.yaml").read_text())


class SpendLimit(Exception):
    pass


def domain(url):
    return re.sub(r"^www\.", "", re.sub(r"^https?://", "", (url or "").strip().lower()).split("/")[0])


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def load(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, d):
    """Written to a second file first, so a crash can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    os.replace(tmp, path)


class Ledger:
    """Money is set aside BEFORE a request and corrected afterwards. If we never hear back, the full amount stays counted."""

    def __init__(self, path=None, limit=None):
        self.path = path or DATA / "spend.json"
        self.limit = SETTINGS["spend"]["limit_usd"] if limit is None else limit

    @contextlib.contextmanager
    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            d = load(self.path, {"entries": {}})
            yield d
            save(self.path, d)

    def spent(self):
        return round(sum(e["usd"] for e in load(self.path, {"entries": {}})["entries"].values()), 6)

    def reserve(self, key, usd, what):
        with self._open() as d:
            total = sum(e["usd"] for e in d["entries"].values())
            if total + usd > self.limit:
                raise SpendLimit(f"Build 2 has used ${total:.2f} of ${self.limit:.2f}; this step needs up to ${usd:.2f}")
            d["entries"][key] = dict(usd=usd, what=what, at=now(), settled=False)

    def settle(self, key, usd):
        with self._open() as d:
            d["entries"][key].update(usd=round(usd, 6), settled=True)


def ask(role, prompt, schema, room, ledger=None):
    """One structured answer from OpenAI, inside the Build 2 limit."""
    m = SETTINGS["models"][role]
    ledger = ledger or Ledger()
    key = f"{role}-{dt.datetime.now().timestamp()}"
    ledger.reserve(key, (len(prompt) / 2 * m["in"] + room * m["out"]) / 1e6, m["name"])
    r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, timeout=(10, 100),
                      json=dict(model=m["name"], input=prompt, store=False, max_output_tokens=room, reasoning=dict(effort=m["effort"]),
                                text=dict(format=dict(type="json_schema", name="answer", strict=True, schema=schema))))
    if not r.ok:
        ledger.settle(key, 0)
        raise RuntimeError(f"OpenAI {r.status_code}: {(r.json().get('error') or {}).get('message', '')[:200]}")
    d = r.json()
    ledger.settle(key, (d["usage"]["input_tokens"] * m["in"] + d["usage"]["output_tokens"] * m["out"]) / 1e6)
    if d.get("status") != "completed":
        raise RuntimeError("OpenAI answer was cut off")
    return json.loads("".join(c["text"] for o in d["output"] if o["type"] == "message" for c in o["content"] if c["type"] == "output_text"))
