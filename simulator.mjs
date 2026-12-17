#!/usr/bin/env node
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
const [, , ...args] = process.argv;
if (args.join(" ") === "exec --help") {
  console.log("--cloud --env --json");
  process.exit(0);
}
if (args.slice(0, 3).join(" ") !== "exec --cloud --json" || args.at(-1) !== "-")
  process.exit(10);
const resume = args[3] === "resume";
const raw = readFileSync(0, "utf8").trim();
const message = (
  raw.match(/<user_request>([\s\S]*?)<\/user_request>/)?.[1] ?? raw
)
  .trim()
  .replace(/^\[T3 Code:.*?\]/, "")
  .trim();
const emit = (v) => console.log(JSON.stringify(v));
const id = resume && message !== "mismatch" ? args[4] : randomUUID();
emit({ type: "thread.started", thread_id: id });
emit({ type: "turn.started" });
function reply(text, phase = "final_answer") {
  emit({
    type: "item.completed",
    item: { type: "agent_message", text, phase },
  });
}
reply("Simulated progress", "commentary");
if (message === "wait") {
  reply("Which language?");
  await new Promise((r) => setTimeout(r, 30000));
}
if (message === "disconnect") process.exit(0);
if (message === "question") {
  reply("Which language?");
  await new Promise((r) => setTimeout(r, 75));
}
reply("SIMULATED " + (resume ? "resume" : "start") + " " + id + " " + message);
emit({ type: "turn.completed" });
