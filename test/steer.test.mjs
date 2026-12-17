import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import {
  mkdtempSync,
  rmSync,
  readFileSync,
  readdirSync,
  existsSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as wait } from "node:timers/promises";
test(
  "steering, project setup, permission reconnect, deny, allow, native review and remembered check",
  { timeout: 48000 },
  async (t) => {
    const home = mkdtempSync(join(tmpdir(), "steer-"));
    const children = [];
    t.after(() => {
      for (const child of children) child.kill();
      rmSync(home, { recursive: true, force: true });
    });
    function start(...args) {
      const child = spawn(process.execPath, args, {
        env: { HOME: home, PATH: process.env.PATH },
        stdio: ["pipe", "pipe", "inherit"],
      });
      children.push(child);
      return child;
    }
    const relay = start("test/relay.mjs");
    await once(relay.stdout, "data");
    const proc = start("claude.mjs", resolve("test/claude"));
    const send = (obj) =>
      proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", ...obj }) + "\n");
    const replies = new Map();
    const tools = [];
    let output = "";
    let prompts = 0,
      cancelledForm = false;
    createInterface({ input: proc.stdout }).on("line", (line) => {
      const r = JSON.parse(line);
      if (
        r.method === "elicitation/create" &&
        r.params.message.startsWith("Claude permission") &&
        !cancelledForm
      ) {
        cancelledForm = true;
        send({
          method: "session/cancel",
          params: { sessionId: r.params.sessionId },
        });
        return;
      }
      if (r.method === "elicitation/create")
        send({
          id: r.id,
          result: {
            action: "accept",
            content: {
              choice: r.params.message.startsWith("Claude permission")
                ? [
                    "Deny",
                    "Allow once",
                    "Review in Claude",
                    "Allow identical request this session",
                    "Allow once",
                  ][prompts++]
                : r.params.message.includes("Allow one read")
                  ? "Allow setup"
                  : "Blue",
            },
          },
        });
      else if (r.method === "session/update") {
        if (r.params.update.sessionUpdate.startsWith("tool_call"))
          tools.push(r.params.update);
        else output += r.params.update.content.text;
      }
      else replies.get(r.id)?.(r);
    });
    function rpc(id, method, params) {
      return new Promise((ok, bad) => {
        replies.set(id, (r) =>
          r.error ? bad(Error(r.error.message)) : ok(r.result),
        );
        send({ id, method, params });
      });
    }
    const { sessionId } = await rpc(1, "session/new", { cwd: home });
    const prompt = (id, text) =>
      rpc(id, "session/prompt", {
        sessionId,
        prompt: [{ type: "text", text }],
      });
    const first = prompt(2, "ask color");
    let dir;
    for (let i = 0; i < 500; i++) {
      dir = join(
        home,
        readdirSync(home).find((x) => x.startsWith("session_")) || "missing",
      );
      if (existsSync(join(dir, "test-choice"))) break;
      await wait(20);
    }
    assert.equal(readFileSync(join(dir, "test-choice"), "utf8"), "Blue");
    output = "";
    send({ method: "session/cancel", params: { sessionId } });
    const second = prompt(3, "CHECK-7 color");
    assert.equal((await first).stopReason, "cancelled");
    assert.equal((await second).stopReason, "end_turn");
    assert.match(output, /queued/);
    assert.match(output, /CHECK-7 Blue/);
    assert.doesNotMatch(output, /^Blue$/m);
    await prompt(
      4,
      "<t3_code_instructions>test</t3_code_instructions>\n<user_request>[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\nreconnect</user_request>",
    );
    assert.deepEqual(
      readFileSync(join(dir, "test-submissions"), "utf8")
        .trim()
        .split("\n")
        .map((x) => JSON.parse(x)),
      ["ask color", "CHECK-7 color"],
    );
    const fresh = await rpc(5, "session/new", { cwd: home });
    output = "";
    await rpc(6, "session/prompt", {
      sessionId: fresh.sessionId,
      prompt: [{ type: "text", text: "PROJECT TEST example/api demo/web" }],
    });
    assert.match(output, /Hook returned allow for add_repo example\/api/);
    assert.match(output, /Hook returned allow for add_repo demo\/web/);
    assert.match(output, /Simulated approval complete/);
    output = "";
    const interrupted = await rpc(7, "session/prompt", {
      sessionId: fresh.sessionId,
      prompt: [{ type: "text", text: "PERMISSION-PROBE" }],
    });
    assert.equal(interrupted.stopReason, "cancelled");
    await rpc(8, "session/prompt", {
      sessionId: fresh.sessionId,
      prompt: [{ type: "text", text: "reconnect" }],
    });
    assert.match(output, /PROBE deny allow native allow allow/);
    assert.equal(prompts, 4);
    assert.match(output, /Claude requested approval again/);
    assert.match(output, /Cloud hook verified the allow/);
    assert.match(output, /approval is still required/);
    output = "";
    const probe = await rpc(9, "session/new", { cwd: home });
    await rpc(10, "session/prompt", {
      sessionId: probe.sessionId,
      prompt: [{ type: "text", text: "TRACE CHECK example/demo" }],
    });
    assert.equal(prompts, 5);
    assert.match(output, /request 1 .*suggestions 1/);
    assert.match(output, /identical updatedInput/);
    assert.match(output, /request 2 .*changed suggestions/);
    assert.match(output, /PostToolUse .*same ID/);
    assert.match(output, /Simulated native result/);
    assert.doesNotMatch(output, /Claude needs your attention|Sent allow for/);
    assert.deepEqual(tools.map(t => [t.sessionUpdate, t.status]), [
      ["tool_call", "in_progress"],
      ["tool_call_update", "completed"],
    ]);
    assert.equal(tools[0].toolCallId, tools[1].toolCallId);
    assert.doesNotMatch(JSON.stringify(tools), /example-use|example\/demo/);
    const wrong = await rpc(11, "session/new", { cwd: home });
    await assert.rejects(rpc(12, "session/prompt", {
      sessionId: wrong.sessionId,
      prompt: [{ type: "text", text: "WRONG-SESSION" }],
    }), /Unexpected Claude session/);
  },
);

test("Codex sends redacted native tool progress and preserves an actionable failure", { timeout: 10000 }, async (t) => {
  const { writeFileSync } = await import("node:fs");
  const home = mkdtempSync(join(tmpdir(), "timeline-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const cli = join(home, "codex");
  writeFileSync(cli, `#!/usr/bin/env node
if (process.argv.includes("--help")) {
  console.log("--cloud --json");
  process.exit();
}
const emit = value => console.log(JSON.stringify(value));
emit({type:"thread.started",thread_id:"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"});
const item = {id:"PRIVATE_ID", type:"command_execution", command:"PRIVATE_COMMAND"};
emit({type:"item.started",item});
emit({type:"item.started",item});
emit({type:"item.completed",item:{...item,exit_code:1, aggregated_output:"PRIVATE_OUTPUT"}});
emit({type:"item.completed",item:{id:"other",type:"file_change",status:"completed"}});
emit({type:"turn.failed",error:{message:"remote thread already has an active turn PRIVATE_DETAIL"}});
`, {mode: 0o700});
  const child = spawn(process.execPath, ["bridge.mjs", "--codex", cli], {
    env: { HOME: home, PATH: process.env.PATH },
  });
  t.after(() => child.kill());
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  const send = (id, method, params) =>
    child.stdin.write(JSON.stringify({jsonrpc:"2.0",id,method,params}) + "\n");
  const read = async () => {
    const line = (await lines.next()).value;
    assert.doesNotMatch(line, /PRIVATE_/);
    return JSON.parse(line);
  };
  send(1, "session/new", {cwd:home});
  const {sessionId} = (await read()).result;
  send(2, "session/prompt", {sessionId, prompt:[{type:"text",text:"test"}]});
  const start = (await read()).params.update;
  assert.equal(start.sessionUpdate, "tool_call");
  assert.equal(start.status, "in_progress");
  const end = (await read()).params.update;
  assert.equal(end.sessionUpdate, "tool_call_update");
  assert.equal(end.toolCallId, start.toolCallId);
  assert.equal(end.status, "failed");
  const edit = (await read()).params.update;
  assert.equal(edit.kind, "edit");
  assert.equal(edit.status, "completed");
  assert.match((await read()).error.message, /Remote turn already active/);
});
