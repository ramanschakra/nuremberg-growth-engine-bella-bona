"""One small interface to the AI. OpenAI if a key is set, otherwise Qwen3 on this Mac."""
import json, os, pathlib, threading, requests
ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL, PRICE_IN, PRICE_OUT = "gpt-6-luna", 0.10, 0.50  # US dollars per million tokens, OpenAI pricing page, 29 Dec 2026
LIMIT_USD = 5.0  # raised from 3 by Raman on 29 Dec 2026; the engine refuses to call OpenAI once its own recorded spend reaches this
LEDGER = ROOT / "data" / "spend.json"; _lock = threading.Lock()
class SpendLimit(Exception): pass
def env(k):
    if os.environ.get(k): return os.environ[k]
    f = ROOT / ".env"
    for l in f.read_text().splitlines() if f.exists() else []:
        if l.startswith(k + "="): return l.split("=", 1)[1].strip() or None
def which(): return MODEL if env("OPENAI_API_KEY") else "qwen3:8b"
def spent(): return json.loads(LEDGER.read_text())["usd"] if LEDGER.exists() else 0.0
def record(tokens_in, tokens_out, extra_usd=0.0):
    with _lock:
        d = json.loads(LEDGER.read_text()) if LEDGER.exists() else dict(usd=0.0, calls=0, tokens_in=0, tokens_out=0)
        d["usd"] = round(d["usd"] + (tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1e6 + extra_usd, 6); d["calls"] += 1; d["tokens_in"] += tokens_in; d["tokens_out"] += tokens_out
        LEDGER.parent.mkdir(exist_ok=True); LEDGER.write_text(json.dumps(d))
SEARCH_USD = 0.01  # per web search call, https://developers.openai.com/api/docs/pricing
def web_search(query):
    """Backup search through the existing OpenAI key. -> page addresses only; the engine reads and checks the pages itself."""
    if spent() >= LIMIT_USD: raise SpendLimit(f"spending limit of ${LIMIT_USD} reached")
    r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, timeout=60, json=dict(model=MODEL, store=False, max_output_tokens=1500, reasoning=dict(effort="low"),
        tools=[dict(type="web_search", search_context_size="low", user_location=dict(type="approximate", country="DE"))], tool_choice="required", max_tool_calls=1, include=["web_search_call.action.sources"], input="Search the web once with this query and list the most relevant pages: " + query))
    r.raise_for_status(); d = r.json(); calls = [o for o in d["output"] if o["type"] == "web_search_call"]
    record(d["usage"]["input_tokens"], d["usage"]["output_tokens"], SEARCH_USD * max(1, len(calls)))
    return list(dict.fromkeys(x["url"] for o in calls for x in (o.get("action") or {}).get("sources", []) if x.get("url")))
def ask(prompt, schema):
    """One retry with more room when the answer comes back empty or cut off."""
    try: return _ask(prompt, schema)
    except json.JSONDecodeError: return _ask(prompt, schema, 9000)
def _ask(prompt, schema, room=4000):
    if which() == MODEL:
        if spent() >= LIMIT_USD: raise SpendLimit(f"spending limit of ${LIMIT_USD} reached")
        r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + env("OPENAI_API_KEY")}, timeout=90,
            json=dict(model=MODEL, input=prompt, store=False, max_output_tokens=room, reasoning=dict(effort="low"), text=dict(format=dict(type="json_schema", name="facts", strict=True, schema=schema))))
        if not r.ok: raise RuntimeError(f"OpenAI {r.status_code}: {(r.json().get('error') or {}).get('code')} {(r.json().get('error') or {}).get('param')}")
        d = r.json(); u = d["usage"]; record(u["input_tokens"], u["output_tokens"])
        return json.loads("".join(c["text"] for o in d["output"] if o["type"] == "message" for c in o["content"] if c["type"] == "output_text"))
    r = requests.post("http://localhost:11434/api/chat", timeout=180, json=dict(model=which(), stream=False, think=False, format=schema, keep_alive="60s",
        options=dict(temperature=0, num_ctx=12288, num_predict=1500), messages=[dict(role="user", content=prompt)]))
    r.raise_for_status(); return json.loads(r.json()["message"]["content"])
