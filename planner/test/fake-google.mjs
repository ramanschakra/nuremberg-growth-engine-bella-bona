// A stand-in for Google Sheets that runs on this computer, so tests never touch the real sheet.
import http from "node:http";
const letters = s => [...s].reduce((n, c) => n * 26 + c.charCodeAt(0) - 64, 0) - 1;
export function fake(tabs = {}) {
  const s = {tabs, down: false, calls: 0};
  s.server = http.createServer(async (q, r) => {
    let b = ""; for await (const c of q) b += c;
    const send = (code, d) => { r.writeHead(code, {"content-type": "application/json"}); r.end(JSON.stringify(d)); };
    s.calls++;
    if (s.down) return send(503, {});
    if (q.url === "/token") return send(200, {access_token: "t", expires_in: 3600});
    const u = decodeURIComponent(q.url.split("?")[0]).replace(/^\/v4\/spreadsheets\/[^/:]+/, ""), d = b ? JSON.parse(b) : null;
    const at = x => { const m = x.match(/^'(.+)'!([A-Z]+)(\d+)/); return {tab: m[1], c: letters(m[2]), r: +m[3] - 1}; };
    const put = (x, values) => { const {tab, c, r: row} = at(x); values.forEach((v, i) => { const line = s.tabs[tab][row + i] ??= []; v.forEach((y, k) => { while (line.length < c + k) line.push(""); line[c + k] = y; }); }); };
    if (u === ":batchUpdate") { const t = d.requests[0].addSheet.properties.title; if (s.tabs[t]) return send(400, {}); s.tabs[t] = []; return send(200, {}); }
    if (u === "/values:batchUpdate") { d.data.forEach(x => put(x.range, x.values)); return send(200, {}); }
    const x = u.replace("/values/", ""), {tab} = at(x); if (!s.tabs[tab]) return send(400, {});
    if (q.method === "GET") return send(200, {values: structuredClone(s.tabs[tab])});
    if (q.method === "PUT") { put(x, d.values); return send(200, {}); }
    s.tabs[tab].push(...d.values); send(200, {});
  });
  s.rows = tab => (s.tabs[tab] || []).slice(1).map(r => Object.fromEntries(s.tabs[tab][0].map((h, i) => [h, r[i] ?? ""])));
  return s;
}
export async function start(s) {
  await new Promise(ok => s.server.listen(0, "127.0.0.1", ok)); const base = "http://127.0.0.1:" + s.server.address().port;
  const {generateKeyPairSync} = await import("node:crypto"), {privateKey} = generateKeyPairSync("rsa", {modulusLength: 2048});
  Object.assign(process.env, {TEST_TOKEN_URL: base + "/token", TEST_SHEETS_URL: base, GOOGLE_SHEET_ID: "x", GOOGLE_SERVICE_ACCOUNT_JSON: JSON.stringify({client_email: "a@b.c", private_key: privateKey.export({type: "pkcs8", format: "pem"})})});
}
export const COMPANIES = [["rank", "company", "website", "canteen", "signals", "score"], ["1", "Bechtle AG", "https://bechtle.com", "unknown", "office_move +20: invented for the test", "40"], ["7", "Kantinen Muster GmbH & Co. KG", "https://kantinenmuster.example", "yes", "", "10"]];
