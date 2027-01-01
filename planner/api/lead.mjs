// The only door to the server. It takes one entry and answers yes or no. It never shows what is saved.
import {readFileSync} from "node:fs";
import {check} from "../lib/check.mjs";
import {save} from "../lib/save.mjs";
const settings = JSON.parse(readFileSync(new URL("../settings.json", import.meta.url), "utf8"));
const answer = (status, body) => new Response(JSON.stringify(body), {status, headers: {"content-type": "application/json", "cache-control": "no-store"}});

// Slows down one sender before anything touches the sheet. Kept in memory only, so each server instance counts for itself.
const seen = new Map();
function tooMany(ip, max, now = Date.now()) {
  if (!ip) return false;
  for (const [k, t] of seen) if (t.at(-1) < now - 600_000) seen.delete(k);
  const t = (seen.get(ip) || []).filter(x => x > now - 600_000);
  if (t.length >= max) return true;
  seen.set(ip, [...t, now]); return false;
}

export async function POST(req) {
  const from = req.headers.get("origin"), host = req.headers.get("x-forwarded-host") || req.headers.get("host");
  let same = false; try { same = new URL(from).host === host; } catch {}
  if (!same) return answer(403, {ok: false, error: "origin"});
  if (!(req.headers.get("content-type") || "").startsWith("application/json")) return answer(415, {ok: false, error: "type"});
  const raw = await req.text();
  if (raw.length > 8000) return answer(413, {ok: false, error: "size"});
  let d; try { d = JSON.parse(raw); } catch { return answer(400, {ok: false, error: "json"}); }
  if (d && d.homepage) return answer(200, {ok: true});  // a field people can't see: only bots fill it in, and nothing is saved
  const c = check(d, settings.page);
  if (!c.ok) return answer(422, {ok: false, error: "fields", fields: c.wrong});
  if (tooMany(req.headers.get("x-real-ip"), settings.rules.max_per_visitor_in_10_minutes)) return answer(429, {ok: false, error: "busy"});
  try { const r = await save(c.lead, settings); console.log("saved", r.id, r.priority, r.repeat ? "again" : "new"); return answer(200, {ok: true}); }
  catch (e) { console.error("not saved:", e.message); return answer(e.code === 429 ? 429 : 502, {ok: false, error: e.code === 429 ? "busy" : "saving"}); }
}
