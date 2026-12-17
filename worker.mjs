// One authenticated, opaque event stream per thread. Never persist cleartext.
export default {
  async fetch(req, env) {
    const reject = (status = 403) => new Response(null, { status });
    if (req.method !== "POST" || new URL(req.url).pathname !== "/v1")
      return reject(404);
    if (Number(req.headers.get("content-length") || 0) > 600000)
      return reject(413);
    const room = req.headers.get("X-Room") || "";
    let proof = req.headers.get("X-Proof") || "";
    if (!/^[0-9a-f]{32}$/.test(room))
      return reject();
    const enc = new TextEncoder();
    let storage = room;
    let signingKey = env.SECRET;
    if (!/^[a-f0-9]{64}$/.test(proof)) {
      const match = /^test\.([a-f0-9]{32}\.([0-9]{10}))\.([a-f0-9]{64})$/.exec(proof);
      if (!match || !env.TEST_SECRET || Number(match[2]) * 1000 <= Date.now())
        return reject();
      const root = await crypto.subtle.importKey(
        "raw", enc.encode(env.TEST_SECRET), {name:"HMAC", hash:"SHA-256"}, false, ["sign"]
      );
      const key = await crypto.subtle.sign("HMAC", root, enc.encode("test-v1:" + match[1]));
      signingKey = Array.from(new Uint8Array(key), b => b.toString(16).padStart(2,"0")).join("");
      storage = "test:" + match[1] + ":" + room;
      proof = match[3];
    }
    const secret = await crypto.subtle.importKey(
      "raw",
      enc.encode(signingKey),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["verify"],
    );
    if (
      !(await crypto.subtle.verify(
        "HMAC",
        secret,
        Uint8Array.from(proof.match(/../g), (x) => parseInt(x, 16)),
        enc.encode(room),
      ))
    )
      return reject();
    const body = await req.json().catch(() => null);
    const now = Date.now();
    if (
      body?.op === "read" &&
      Number.isSafeInteger(body.after) &&
      body.after >= 0
    ) {
      const { results } = await env.DB.prepare(
        "SELECT seq,uid,payload FROM mail WHERE room=? AND seq>? AND expires>? ORDER BY seq LIMIT 4",
      )
        .bind(storage, body.after, now)
        .all();
      return Response.json(results);
    }
    if (
      body?.op === "write" &&
      /^[a-f0-9]{32}$/.test(body.uid) &&
      typeof body.payload === "string" &&
      body.payload.length <= 550000
    ) {
      await env.DB.batch([
        env.DB.prepare("DELETE FROM mail WHERE expires<=?").bind(now),
        env.DB.prepare(
          "INSERT OR IGNORE INTO mail(room,uid,payload,expires) VALUES(?,?,?,?)",
        ).bind(storage, body.uid, body.payload, now + 86400000),
      ]);
      return Response.json({ ok: true });
    }
    return reject(400);
  },
};
