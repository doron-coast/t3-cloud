import { test } from "node:test";
import assert from "node:assert/strict";
import { random, open, seal, post } from "../relay.mjs";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createHmac } from "node:crypto";
import { fileURLToPath } from "node:url";
test("ciphertext bound to thread and event", () => {
  const c = { room: random(), key: random() + random() };
  const event = { type: "answer", choice: "Gold" };
  const row = seal(c, event);
  assert.deepEqual(open(c, row), event);
  assert.throws(() => open({ ...c, room: random() }, row));
  assert.throws(() => open(c, { ...row, uid: random() }));
});
test(
  "Worker rejects wrong credentials, isolates threads and deduplicates retries",
  { timeout: 9000 },
  async (t) => {
    const home = mkdtempSync(join(tmpdir(), "relay-"));
    const p = spawn(
      process.execPath,
      [fileURLToPath(new URL("relay.mjs", import.meta.url))],
      { env: { HOME: home }, stdio: ["ignore", "pipe", "inherit"] },
    );
    t.after(() => {
      p.kill();
      rmSync(home, { recursive: true, force: true });
    });
    await once(p.stdout, "data");
    const { url, secret } = JSON.parse(
      readFileSync(join(home, ".t3-cloud/relay.json")),
    );
    const room = () => {
      const id = random();
      return {
        room: id,
        url,
        proof: createHmac("sha256", secret).update(id).digest("hex"),
        key: random() + random(),
      };
    };
    const a = room(),
      b = room(),
      body = seal(a, { text: "Gold" });
    const query = { op: "read", after: 0 };
    await assert.rejects(() => post({ ...a, proof: b.proof }, query), /403/);
    await post(a, body);
    await post(a, body);
    assert.deepEqual(await post(b, query), []);
    const rows = await post(a, query);
    assert.equal(rows.length, 1);
    assert.equal(open(a, rows[0]).text, "Gold");
    assert.deepEqual(await post(a, { ...query, after: rows[0].seq }), []);
  },
);
