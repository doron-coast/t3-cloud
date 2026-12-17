import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { mkdtempSync, rmSync, readFileSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
const file = (name) => fileURLToPath(new URL(name, import.meta.url));
function client(t, home, cli = file("simulator.mjs")) {
  const proc = spawn(
    process.execPath,
    [file("bridge.mjs"), "--codex", cli, "--env", "example"],
    {
      env: { HOME: home, PATH: process.env.PATH },
      stdio: ["pipe", "pipe", "inherit"],
    },
  );
  t.after(() => proc.kill());
  const updates = [],
    pending = new Map();
  createInterface({ input: proc.stdout }).on("line", (line) => {
    const v = JSON.parse(line);
    if (v.method) updates.push(v.params.update.content.text);
    else pending.get(v.id)(v);
  });
  let i = 0;
  function call(method, params = {}) {
    const id = ++i;
    return new Promise((r) => {
      pending.set(id, r);
      proc.stdin.write(
        JSON.stringify({ method, id, params, jsonrpc: "2.0" }) + "\n",
      );
    });
  }
  return {
    updates,
    call,
    stop: () => proc.kill(),
    ask: (sessionId, text) =>
      call("session/prompt", { sessionId, prompt: [{ type: "text", text }] }),
  };
}
async function setup(t, cli) {
  const home = mkdtempSync(join(tmpdir(), "acp-test-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const c = client(t, home, cli);
  assert.equal(
    (await c.call("initialize", { protocolVersion: 1 })).result.protocolVersion,
    1,
  );
  const id = (await c.call("session/new", { cwd: home })).result.sessionId;
  return { home, c, id };
}
test("two final messages, stdin, private state and resume after restart", async (t) => {
  const { home, c, id } = await setup(t);
  assert.equal((await c.ask(id, "question")).result.stopReason, "end_turn");
  assert.equal(c.updates.length, 3);
  const f = join(home, ".codex-cloud-acp", id + ".json");
  const s = readFileSync(f, "utf8");
  assert.equal(statSync(f).mode & 511, 384);
  assert(!s.includes("question"));
  const thread = JSON.parse(s).thread;
  assert(c.updates[2].includes("start " + thread));
  c.stop();
  const b = client(t, home);
  assert((await b.call("session/resume", { sessionId: id, cwd: home })).result);
  assert((await b.ask(id, "--help")).result);
  assert(b.updates.at(-1).includes("resume " + thread + " --help"));
  assert((await b.ask(id, "mismatch")).error);
});
test("parallel sessions stay separate and incomplete stream fails", async (t) => {
  const { home, c, id } = await setup(t);
  const other = (await c.call("session/new", { cwd: home })).result.sessionId;
  const [first, second] = await Promise.all([
    c.ask(id, "disconnect"),
    c.ask(other, "ok"),
  ]);
  assert(first.error);
  assert(second.result);
  assert(
    (await c.call("session/resume", { sessionId: "../bad", cwd: home })).error,
  );
});
test("cancel and concurrent turn guard", async (t) => {
  const { c, id } = await setup(t);
  const a = c.ask(id, "wait");
  assert((await c.ask(id, "second")).error);
  await c.call("session/cancel", { sessionId: id });
  assert.equal((await a).result.stopReason, "cancelled");
});
test("unsupported CLI fails before dispatch", async (t) => {
  const { c, id } = await setup(t, "/usr/bin/false");
  assert.match((await c.ask(id, "hello")).error.message, /flags unavailable/);
});
