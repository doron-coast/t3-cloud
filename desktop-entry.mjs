// Finder launches can have a minimal PATH. Use the installation's explicit tools.
import { dirname } from "node:path";
const [raw, provider, ...args] = process.argv.slice(2);
const {base, tools} = JSON.parse(raw);
process.env.T3CODE_HOME = base;
process.env.T3_CLOUD_DESKTOP = tools.t3;
process.env.PATH = [...Object.values(tools).map(dirname), process.env.PATH].join(":");
process.argv.splice(2, Infinity, ...(provider === "codex" ? ["--codex"] : []), tools[provider], ...args);
if (provider === "codex") await import("./bridge.mjs");
else if (provider === "claude") await import("./claude.mjs");
else throw Error("Unknown provider");
