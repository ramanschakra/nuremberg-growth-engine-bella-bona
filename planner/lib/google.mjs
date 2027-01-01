// A very small Google Sheets client. The key exists only on the server and may open only the sheets shared with it.
import {createSign} from "node:crypto";
const b64 = v => Buffer.from(typeof v === "string" ? v : JSON.stringify(v)).toString("base64url");
let token = {value: "", until: 0};

function key() {
  let k; try { k = JSON.parse(process.env.GOOGLE_SERVICE_ACCOUNT_JSON || ""); } catch { throw Error("GOOGLE_SERVICE_ACCOUNT_JSON is missing or not valid JSON"); }
  if (!k.client_email || !k.private_key) throw Error("GOOGLE_SERVICE_ACCOUNT_JSON has no client_email or private_key");
  return k;
}
async function login() {
  if (token.until > Date.now() + 60_000) return token.value;
  const k = key(), t = Math.floor(Date.now() / 1000), url = process.env.TEST_TOKEN_URL || "https://oauth2.googleapis.com/token";
  const head = b64({alg: "RS256", typ: "JWT"}) + "." + b64({iss: k.client_email, scope: "https://www.googleapis.com/auth/spreadsheets", aud: "https://oauth2.googleapis.com/token", iat: t, exp: t + 3600});
  const assertion = head + "." + createSign("RSA-SHA256").update(head).sign(k.private_key.replace(/\\n/g, "\n"), "base64url");
  const r = await fetch(url, {method: "POST", body: new URLSearchParams({grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion}), signal: AbortSignal.timeout(10_000)});
  if (!r.ok) throw Error("Google login failed: " + r.status);
  const d = await r.json(); token = {value: d.access_token, until: Date.now() + d.expires_in * 1000}; return token.value;
}
async function call(path, method = "GET", body) {
  const base = (process.env.TEST_SHEETS_URL || "https://sheets.googleapis.com") + "/v4/spreadsheets/" + encodeURIComponent(process.env.GOOGLE_SHEET_ID || "");
  const r = await fetch(base + path, {method, headers: {authorization: "Bearer " + await login(), "content-type": "application/json"}, body: body && JSON.stringify(body), signal: AbortSignal.timeout(12_000)});
  if (!r.ok) { const e = Error(`Google Sheets answered ${r.status} for ${method} ${path.split("?")[0]}`); e.status = r.status; throw e; }
  return r.json();
}
const range = (tab, cells) => "/values/" + encodeURIComponent(`'${tab.replace(/'/g, "''")}'!${cells}`);
const column = n => n < 26 ? String.fromCharCode(65 + n) : column(Math.floor(n / 26) - 1) + String.fromCharCode(65 + n % 26);

export async function read(tab) {  // rows as objects, each with its row number
  const v = (await call(range(tab, "A1:AZ5000"))).values || [], head = v[0] || [];
  return {head, rows: v.slice(1).map((r, i) => ({_row: i + 2, ...Object.fromEntries(head.map((h, k) => [h, r[k] ?? ""]))}))};
}
export async function ready(tab, columns) {  // makes the tab the first time, and adds columns that are new
  let t; try { t = await read(tab); } catch (e) { if (e.status !== 400) throw e; }
  if (!t) { try { await call(":batchUpdate", "POST", {requests: [{addSheet: {properties: {title: tab, gridProperties: {frozenRowCount: 1}}}}]}); } catch (e) { if (e.status !== 400) throw e; } t = {head: [], rows: []}; }
  const head = [...t.head, ...columns.filter(c => !t.head.includes(c))];
  if (head.length !== t.head.length) await call(range(tab, "A1") + "?valueInputOption=RAW", "PUT", {values: [head]});
  return {...t, head};
}
export const add = (tab, head, row) => call(range(tab, "A1") + ":append?valueInputOption=RAW&insertDataOption=INSERT_ROWS", "POST", {values: [head.map(h => row[h] ?? "")]});
export const change = (tab, head, rowNumber, row) => call("/values:batchUpdate", "POST", {valueInputOption: "RAW", data: head.flatMap((h, i) => h in row ? [{range: `'${tab.replace(/'/g, "''")}'!${column(i)}${rowNumber}`, values: [[row[h] ?? ""]]}] : [])});
