// node test/local.mjs: the whole site on this computer. Saves into the stand-in unless the real Google key is set.
import http from "node:http"; import {readFile} from "node:fs/promises";
import {COMPANIES, fake, start} from "./fake-google.mjs";
export const sheet = fake({Companies: structuredClone(COMPANIES)});
if (!process.env.GOOGLE_SERVICE_ACCOUNT_JSON) await start(sheet);
const {POST} = await import("../api/lead.mjs"), type = {html: "text/html; charset=utf-8", mjs: "text/javascript", css: "text/css", svg: "image/svg+xml", woff2: "font/woff2", txt: "text/plain"};
const {headers} = JSON.parse(await readFile(new URL("../vercel.json", import.meta.url), "utf8")), extra = Object.fromEntries(headers[0].headers.map(h => [h.key, h.value]));
export const server = http.createServer(async (q, r) => {
  const path = new URL(q.url, "http://x").pathname;
  if (path === "/api/lead" && q.method === "POST") { let b = ""; for await (const c of q) b += c; const a = await POST(new Request("http://" + q.headers.host + q.url, {method: "POST", headers: q.headers, body: b})); r.writeHead(a.status, Object.fromEntries(a.headers)); return r.end(await a.text()); }
  if (path === "/sheet" && sheet.server.listening) { r.writeHead(200, {"content-type": "application/json"}); return r.end(JSON.stringify({inbound: sheet.rows("Inbound"), tasks: sheet.rows("Follow-ups")}, null, 1)); }
  try { const f = path === "/" ? "/index.html" : path; if (!/^\/[\w.-]+$/.test(f)) throw 0; const b = await readFile(new URL("../public" + f, import.meta.url)); r.writeHead(200, {"content-type": type[f.split(".").pop()], ...extra}); r.end(b); } catch { r.writeHead(404); r.end("not found"); }
});
server.listen(+process.env.PORT || 8790, "127.0.0.1", () => console.log("http://127.0.0.1:" + server.address().port));
