// Counts how many people have the job board open right now, and how many visits it's had today.
//
//   POST /ping   body: a random id for the open tab. Sent every 30 seconds while the tab is in view.
//   POST /count  body: the owner's key. Answers { now, today }; anyone else gets a 401.
//
// Stores only the random id and the time it was last heard from, and deletes yesterday's ids.
// No addresses, cookies or browser details. Bodies are plain text so browsers skip the extra
// permission request (CORS preflight), which would double the traffic.
import { DurableObject } from "cloudflare:workers";

const HERE_FOR = 75_000;   // ms of quiet before a tab stops counting as "now"
const MAX_TABS = 20_000;   // a day's limit, so nobody can fill the storage
const ID = /^[a-z0-9-]{16,40}$/;

const sydneyDay = t => new Date(t).toLocaleDateString("en-CA", { timeZone: "Australia/Sydney" });

export class Counter extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS tabs (id TEXT PRIMARY KEY, day TEXT, last INTEGER) WITHOUT ROWID");
  }
  ping(id) {
    const now = Date.now(), day = sydneyDay(now);
    const known = this.sql.exec("SELECT day FROM tabs WHERE id = ?", id).toArray()[0];
    if (known?.day !== day) {  // a new visit, or a tab left open past midnight
      this.sql.exec("DELETE FROM tabs WHERE day <> ?", day);
      if (this.sql.exec("SELECT COUNT(*) AS n FROM tabs").one().n >= MAX_TABS) return;
    }
    this.sql.exec("INSERT OR REPLACE INTO tabs (id, day, last) VALUES (?, ?, ?)", id, day, now);
  }
  count() {
    const now = Date.now();
    return this.sql.exec(
      "SELECT COALESCE(SUM(last > ?), 0) AS now, COALESCE(SUM(day = ?), 0) AS today FROM tabs",
      now - HERE_FOR, sydneyDay(now)).one();
  }
}

async function sameKey(given, real) {
  if (!real) return false;
  const hash = s => crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  const [a, b] = await Promise.all([hash(given), hash(real)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

export default {
  async fetch(request, env) {
    const headers = { "Access-Control-Allow-Origin": env.ALLOWED_ORIGIN, "Cache-Control": "no-store" };
    const answer = (status, body = null) => new Response(body, { status, headers });
    const { pathname } = new URL(request.url);
    if (request.method !== "POST" || !["/ping", "/count"].includes(pathname)) return answer(404);
    if (request.headers.get("Origin") !== env.ALLOWED_ORIGIN) return answer(403);
    if (Number(request.headers.get("Content-Length") || 0) > 200) return answer(413);
    const body = (await request.text()).slice(0, 200);
    const counter = env.COUNTER.get(env.COUNTER.idFromName("site"));
    if (pathname === "/ping") {
      if (!ID.test(body)) return answer(400);
      await counter.ping(body);
      return answer(204);
    }
    if (!(await sameKey(body, env.VIEW_KEY))) return answer(401);
    headers["Content-Type"] = "application/json";
    return answer(200, JSON.stringify(await counter.count()));
  },
};
