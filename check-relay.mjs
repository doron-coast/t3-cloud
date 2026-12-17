// Run on your Mac. No writes or vendor requests.
import { roomProof } from "./room-proof.mjs";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import { createDecipheriv } from "node:crypto";
export function open(c, row) {
  const b = Buffer.from(row.payload, "base64");
  const d = createDecipheriv(
    "aes-256-gcm",
    Buffer.from(c.key, "hex"),
    b.subarray(0, 12),
  );
  d.setAAD(Buffer.from(c.room + row.uid));
  d.setAuthTag(b.subarray(-16));
  return JSON.parse(
    Buffer.concat([d.update(b.subarray(12, -16)), d.final()]).toString(),
  );
}
export async function post(c, body) {
  const res = await fetch(c.url + "/v1", {
    method: "POST",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      "X-Room": c.room,
      "X-Proof": c.proof,
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(9000),
  });
  if (!res.ok) throw Error("Relay HTTP " + res.status);
  return res.json();
}

const load = (file) => JSON.parse(readFileSync(file, "utf8"));
const root = join(homedir(), ".t3-cloud");
async function main() {
  const cfg = load(join(root, "relay.json"));
  if (
    !/^https:\/\/t3-trial-[a-f0-9]{16}\.[a-z0-9-]+\.workers\.dev$/.test(cfg.url)
  )
    throw Error("Unexpected relay hostname");
  const dir = join(root, "sessions");
  const states = readdirSync(dir)
    .filter((f) => /^[a-f0-9-]{36}\.json$/.test(f))
    .map((f) => join(dir, f))
    .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)
    .map(load)
    .filter((s) => s.url === cfg.url && s.room);
  if (!states.length) {
    console.log("No matching local Claude session records.");
    return;
  }
  for (const [i, s] of states.slice(0, 3).entries()) {
    const c = {
      room: s.room,
      key: s.key,
      url: cfg.url,
      proof: roomProof(cfg, s.room),
    };
    let after = 0,
      summary = [],
      remote = "absent";
    for (let page = 0; page < 5; page++) {
      const rows = await post(c, { op: "read", after });
      for (const row of rows) {
        after = row.seq;
        const e = open(c, row);
        summary.push(
          [
            "tool",
            "start",
            "question",
            "answer",
            "text",
            "stop",
            "attention",
            "failure",
          ].includes(e.type)
            ? e.type
            : "other",
        );
        if (e.type === "start")
          remote = !e.remote
            ? "missing"
            : /^(session_|cse_)[a-zA-Z0-9_-]{12,}$/.test(e.remote)
              ? "valid"
              : "unexpected format";
      }
      if (rows.length < 4) break;
    }
    console.log(
      [
        i === 0 ? "Most recently updated" : "Earlier " + i,
        s.thread ? "linked" : "unlinked",
        s.pending ? "pending" : "idle",
        "remote ID " + remote,
        "events " + (summary.join(", ") || "none"),
      ].join(" | "),
    );
  }
}
main().catch((e) => {
  console.error(
    /^Relay HTTP \d+$/.test(e.message)
      ? e.message
      : "Check failed (" + (e.code || e.name) + "). Run on your Mac.",
  );
  process.exitCode = 1;
});
