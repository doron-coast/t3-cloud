import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import {
  mkdtempSync,
  mkdirSync,
  rmSync,
  writeFileSync,
  readFileSync,
  readdirSync,
} from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { context, command, takeWake, deliver, importArgs } from "../team.mjs";
test("T3 tickets are scoped, single-use and cannot cause a return loop", (t) => {
  const home = mkdtempSync(join(tmpdir(), "ticket-"));
  const old = process.env.HOME;
  process.env.HOME = home;
  t.after(() => {
    process.env.HOME = old;
    rmSync(home, { recursive: true, force: true });
  });
  const team = randomUUID(),
    lead = randomUUID(),
    worker = randomUUID();
  context(team, lead, "Claude");
  context(team, worker, "Codex");
  command(team, lead, "TEAM LEAD");
  const dir = join(home, ".t3-cloud", "teams", team);
  assert.match(command(team, lead, "TEAM REVIEWS"), /No automatic/);
  const review = {
    batch: "sample",
    time: 10000,
    provider: "claude-cloud",
    status: "completed",
    summary: "one review",
    checkpoints: ["a".repeat(64)],
  };
  for (const name of ["one", "two"])
    writeFileSync(join(dir, name + ".review"), JSON.stringify(review));
  const history = command(team, lead, "TEAM REVIEWS");
  assert.equal(history.match(/one review/g).length, 1);
  assert.ok(history.includes("TEAM IMPORT " + "a".repeat(64)));
  assert.match(command(randomUUID(), lead, "TEAM REVIEWS"), /No automatic/);
  const fail = (message) => {
    throw Error(message);
  };
  const issue = (report = false, expires = Date.now() + 60000) => {
    const key = randomUUID();
    writeFileSync(
      join(dir, key + ".ticket"),
      JSON.stringify({
        report,
        key,
        from: report ? worker : lead,
        to: report ? lead : worker,
        body: "sample",
        expires,
      }),
    );
    return (
      "<user_request>\n[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n\nProject " +
      (report ? "report" : "assignment") +
      " · " +
      key +
      "\n</user_request>"
    );
  };
  const request = issue();
  assert.throws(() => takeWake(team, lead, request, fail));
  assert.throws(() => takeWake(team, worker, issue(false, 0), fail));
  const first = takeWake(team, worker, request, fail);
  assert.equal(first.body, "sample");
  assert.throws(() => takeWake(team, worker, request, fail));
  deliver(team, worker, "T3_SEND lead done", first);
  deliver(
    team,
    lead,
    "T3_SEND " + worker + " again",
    takeWake(team, lead, issue(true), fail),
  );
  const notes = readdirSync(dir)
    .filter((x) => x.endsWith(".note"))
    .map((x) => JSON.parse(readFileSync(join(dir, x))));
  assert.equal(notes.find((x) => x.body === "done").kind, "report");
  assert.equal(notes.find((x) => x.body === "again").kind, null);
});

test("T3 CLI checkpoint imports survive the envelope and stay first-line only", () => {
  const key = "a".repeat(64);
  const wrap = (body) =>
    `<user_request>[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n${body}</user_request>`;
  const fail = (msg) => {
    throw Error(msg);
  };
  const input = wrap("TEAM IMPORT " + key + "\nVerify both checkouts");
  assert.deepEqual(importArgs(input, false, fail), ["--checkpoint", key]);
  assert.throws(() => importArgs(input, true, fail), /fresh project/);
  assert.deepEqual(
    importArgs(wrap("Explain\nTEAM IMPORT " + key), false, fail),
    [],
  );
});

test("board and recovery expose scoped metadata and never dispatch on inspection", (t) => {
  const home = mkdtempSync(join(tmpdir(), "board-"));
  const previous = process.env.HOME;
  process.env.HOME = home;
  t.after(() => {
    process.env.HOME = previous;
    rmSync(home, { recursive: true, force: true });
  });
  const team = randomUUID(),
    lead = randomUUID(),
    worker = randomUUID();
  const query = (text) => command(team, lead, text);
  context(team, lead, "Claude");
  context(team, worker, "Codex");
  query("TEAM LEAD");
  assert.match(query("TEAM CHANGES"), /No completed capture/);
  const dir = join(home, ".t3-cloud", "teams", team);
  const put = (file, value) =>
    writeFileSync(join(dir, file), JSON.stringify(value));
  const repos = {
    api: { base: "one", src: "local-secret", origin: "private-remote" },
  };
  const changes = { api: "sensitive diff" };
  for (const id of [lead, worker]) {
    const run = join(home, ".t3-cloud", "runs", id);
    mkdirSync(run, { recursive: true });
    writeFileSync(
      join(run, "state.json"),
      JSON.stringify({ team, repos, readonly: id === lead, changes }),
    );
  }
  put("active", { members: [lead, worker], expires: Date.now() + 10000 });
  put("x.delivery", {
    source: worker,
    target: lead,
    time: 1,
    kind: "report",
    status: "completed",
  });
  const board = query("TEAM BOARD");
  for (const term of [
    "Lead (here)",
    "Research",
    "Editable",
    "report · completed",
    "@" + worker.slice(0, 8),
  ])
    assert.ok(board.includes(term), term);
  assert.match(query("TEAM RECOVER"), /No recorded/);
  mkdirSync(join(dir, "checkpoints"));
  const [a, b, c, d] = Array.from("abcd", (x) => x.repeat(64));
  for (const key of [a, b, c, d])
    put("checkpoints/" + key + ".json", {
      source: worker,
      changes,
      repos: key === d ? {} : repos,
    });
  put("old.review", {
    time: 1,
    batch: "one",
    status: "completed",
    checkpoints: [a],
  });
  put("stale.review", {
    time: 2,
    batch: "two",
    status: "completed",
    checkpoints: [d],
  });
  put("new.review", {
    time: 3,
    batch: "three",
    status: "conflict",
    checkpoints: [b, c],
    detail: "Overlap in api",
  });
  const before = readdirSync(dir);
  const choices = query("TEAM RECOVER");
  assert.match(query("TEAM BOARD"), /TEAM RECOVER/);
  for (const key of [a, b, c])
    assert.ok(choices.includes("TEAM IMPORT " + key));
  assert.ok(!choices.includes(d) && !choices.includes(b + "," + c));
  assert.doesNotMatch(
    board + choices,
    /local-secret|private-remote|sensitive diff/,
  );
  assert.deepEqual(readdirSync(dir), before);
  const prefix = "@" + worker.slice(0, 8);
  assert.match(query("TEAM SEND " + prefix + " test"), /queued/);
  context(team, worker.slice(0, 8) + randomUUID().slice(8), "Claude");
  assert.match(query("TEAM SEND " + prefix + " test"), /ambiguous/);
  assert.equal(readdirSync(dir).filter((f) => f.endsWith(".note")).length, 1);
});

test("peer questions require opt-in, answer once and isolate the inbox", (t) => {
  const old = process.env.HOME;
  const home = mkdtempSync(join(tmpdir(), "peer-"));
  process.env.HOME = home;
  t.after(() => {
    process.env.HOME = old;
    rmSync(home, { recursive: true, force: true });
  });
  const team = randomUUID(),
    lead = randomUUID(),
    a = randomUUID(),
    b = randomUUID();
  const dir = join(home, ".t3-cloud", "teams", team);
  const write = (name, obj) =>
    writeFileSync(join(dir, name), JSON.stringify(obj));
  const request = (id) => command(team, id, "TEAM INBOX");
  for (const member of [lead, a, b]) context(team, member, "Claude");
  command(team, lead, "TEAM LEAD");
  const enable = (peers) =>
    write("active", {
      members: [lead, a, b],
      expires: Date.now() + 90000,
      peers,
    });
  const ask = (from, to) =>
    command(team, from, "TEAM ASK " + to + " Which field?");
  enable(false);
  assert.match(ask(a, b), /not queued/);
  enable(true);
  for (const pair of [
    [lead, b],
    [a, a],
    [a, "all"],
  ])
    assert.match(ask(...pair), /not queued/);
  assert.match(ask(a, "@" + b.slice(0, 8)), /queued/);
  const file = readdirSync(dir).find((n) => n.endsWith(".note"));
  write(file.replace(".note", ".delivery"), {
    status: "held",
    reason: "needs two remaining turns",
  });
  assert.match(request(a), /held · needs two/);
  assert.match(request(b), /Which field/);
  assert.doesNotMatch(request(lead), /Which field/);
  const key = randomUUID();
  write(key + ".ticket", {
    key,
    lead,
    from: a,
    to: b,
    body: "Which field?",
    peer: "question",
    report: false,
    expires: Date.now() + 60000,
  });
  const use = (to, kind = "question") =>
    takeWake(team, to, "Project " + kind + " · " + key, (m) => {
      throw Error(m);
    });
  assert.throws(() => use(a));
  assert.throws(() => use(b, "answer"));
  enable(false);
  assert.throws(() => use(b));
  enable(true);
  const wake = use(b);
  assert.throws(() => use(b));
  assert.match(deliver(team, b, "T3_SEND lead unrelated", wake), /No further/);
  assert.match(deliver(team, b, "T3_ASK " + a + " nested", wake), /not queued/);
  assert.match(
    deliver(team, b, "T3_SEND " + a + " next_cursor", wake),
    /queued/,
  );
  assert.match(request(a), /next_cursor/);
  assert.match(
    deliver(team, a, "T3_SEND " + b + " again", { peer: "answer", from: b }),
    /No further/,
  );
  assert.equal(readdirSync(dir).filter((n) => n.endsWith(".note")).length, 2);
  assert.match(ask(a, "lead"), /queued/);
  assert.match(request(lead), /Which field/);
});
