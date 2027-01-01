"""Local web service for n8n. Listens on this Mac only. It has no function that can contact a company."""
import json, http.server
from . import export, goahead, run
class H(http.server.BaseHTTPRequestHandler):
    def _send(self, code, d):
        b = json.dumps(d, ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self._send(200, dict(ok=True)) if self.path == "/health" else self._send(404, dict(error="not found"))
    def do_POST(self):
        try:
            if "json" not in self.headers.get("Content-Type", ""): return self._send(415, dict(error="send JSON"))
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"); step = self.path.strip("/")
            if step == "start": r = run.start(d["city"], d.get("limit") or 10, d.get("radius"), d.get("only") or None)
            elif step == "sheet_rows": r = run.load(d["run"]); goahead.showing(r["id"]); return self._send(200, goahead.with_answers(export.table(r["ranking"], r["city"])))
            elif step == "keep_answers": return self._send(200, goahead.keep(d["rows"]))
            elif step == "go_ahead": return self._send(200, goahead.check(d["rows"]))
            elif step == "sheet_done": return self._send(200, goahead.free())
            elif step in run.STEPS | run.EXTRA: r = (run.STEPS | run.EXTRA)[step](d["run"])
            else: return self._send(404, dict(error="unknown step"))
            self._send(200, run.summary(r))
        except (KeyError, ValueError, FileNotFoundError) as e: self._send(400, dict(error=str(e)))
        except Exception as e: self._send(500, dict(error=type(e).__name__ + ": " + str(e)[:200]))
    def log_message(self, *a): pass
if __name__ == "__main__": print("Lead engine on http://127.0.0.1:8765", flush=True); http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
