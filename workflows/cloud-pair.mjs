// Loaded by T3 Code's workflow runtime. Install only on a trusted local server.
import { createHash } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const load = (...parts) =>
  JSON.parse(readFileSync(join(homedir(), ".t3-cloud", ...parts), "utf8"));

function member(turn) {
  const id = /^Project ([0-9a-f-]{36}) · /.exec(turn.value)?.[1];
  if (!id) throw Error("Missing project receipt. Check the thread before resuming.");
  return id;
}

function validate(input) {
  const folder = realpathSync(input.project);
  const id = createHash("sha256").update(folder).digest("hex");
  const cfg = load("projects", id + ".json");
  if (input.project !== folder || cfg.folder !== folder || !/^[0-9a-f-]{36}$/.test(cfg.team) || !cfg.codex || cfg.plan || cfg.readonly)
    throw Error("Choose an editable team project with the Codex relay enabled. Plan and research projects are excluded.");
  if (!input.client.trim() || !input.service.trim()) throw Error("Supply both tasks.");
  return cfg.team;
}

T3.workflow("cloud-pair", {
  version: 1, resumeAfter: [],
  payload: Schema.Struct({
    project: Schema.String, client: Schema.String, service: Schema.String,
    pauseBeforeReview: Schema.Boolean,
  }),
}, input => Effect.gen(function* () {
  const team = validate(input);
  const start = (title, instanceId, brief) => T3.agent(title, {
    project: input.project, title, model: {instanceId, model:"default"}, brief,
  });
  const task = text => "Work on this project task in your own snapshot. Do not publish, delegate or send team messages. Leave changes for review.\n" + text;
  const [client,service] = yield* Effect.all([
    start("Client", "codex-cloud", task(input.client)),
    start("Service", "claude-cloud", task(input.service)),
  ], {concurrency:2});
  const keys = [];
  for (const [label,worker] of [["Client",client],["Service",service]]) {
    const saved = yield* T3.agent("Save " + label, {thread:worker.thread,brief:"TEAM SHARE"});
    const match = /^TEAM IMPORT ([a-f0-9]{64})$/.exec(saved.value.trim());
    if (!match) throw Error(label + " has no confirmed checkpoint. Check its thread before resuming.");
    const checkpoint = load("teams", team, "checkpoints", match[1] + ".json");
    if (checkpoint.source !== member(worker))
      throw Error("Unexpected checkpoint owner. Check the worker thread.");
    keys.push(match[1]);
  }
  const result = {client:client.thread.threadId,service:service.thread.threadId,checkpoints:keys};
  if (input.pauseBeforeReview) {
    const decision = yield* T3.ask("review", {
      title:"Send both saved proposals to Claude Cloud for a research review?",
      choices:["Review","Stop"],
    });
    if (!Option.isSome(decision) || decision.value.choice !== "Review")
      return {...result,review:"skipped"};
  }
  const review = yield* start("Combined review","claude-cloud",
    "RESEARCH TEAM IMPORT " + keys.join(",") + "\nReview the combined snapshot for compatibility between the client and service. Base history is unavailable. Report concrete findings and paths. Do not run repository code, edit, publish or delegate.");
  const state = load("runs", member(review), "state.json");
  if (state.team !== team || !state.readonly ||
      JSON.stringify(state.imports) !== JSON.stringify(keys) ||
      !state.changes || !Object.keys(state.repos).every(name => state.changes[name] === ""))
    throw Error("Review capture unconfirmed. Inspect the review thread.");
  return {...result,review:review.thread.threadId};
}));
