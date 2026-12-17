import { DatabaseSync } from "node:sqlite";
import { createServer } from "node:http";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { createHmac, randomBytes } from "node:crypto";
import worker from "../worker.mjs";
const db = new DatabaseSync(":memory:");
db.exec(readFileSync(new URL("../schema.sql", import.meta.url), "utf8"));
const env = {
  TEST_SECRET: randomBytes(32).toString("hex"),
  SECRET: randomBytes(32).toString("hex"),
  DB: {
    batch: async (queries) => queries.map((q) => q.run()),
    prepare(sql) {
      const st = db.prepare(sql);
      return {
        bind(...args) {
          return {
            all: () => ({ results: st.all(...args) }),
            run: () => st.run(...args),
          };
        },
      };
    },
  },
};
const server = createServer(async (req, res) => {
  let body = "";
  for await (const chunk of req) body += chunk;
  // Short English words can occur by chance inside megabytes of base64.
  const msg = JSON.parse(body);
  if (msg.op === "write") {
    const { payload, ...meta } = msg;
    if (
      JSON.stringify(meta).includes("Gold") ||
      !/^[A-Za-z0-9+/]+={0,2}$/.test(payload) ||
      Buffer.from(payload, "base64").length < 28 ||
      Buffer.from(payload, "base64").includes('"Gold"')
    )
      throw Error("plaintext event");
  }
  const result = await worker.fetch(
    new Request("http://localhost" + req.url, {
      headers: req.headers,
      method: req.method,
      body,
    }),
    env,
  );
  res.writeHead(result.status);
  res.end(await result.text());
});
server.listen(0, "127.0.0.1", () => {
  const root = process.env.HOME + "/.t3-cloud";
  mkdirSync(root, { recursive: true, mode: 0o700 });
  const config = {url:"http://127.0.0.1:"+server.address().port, ready:true};
  if (process.argv.includes("--grant")) {
    config.grant = randomBytes(16).toString("hex")+"."+(Math.floor(Date.now()/1000)+600);
    config.key = createHmac("sha256",env.TEST_SECRET).update("test-v1:"+config.grant).digest("hex");
  } else {
    config.account = "0".repeat(32);
    config.name = "t3-trial-" + "0".repeat(16);
    config.secret = env.SECRET;
  }
  writeFileSync(
    root + "/relay.json",
    JSON.stringify(config),
    { flag: "wx", mode: 0o600 },
  );
  console.log("ready");
});
