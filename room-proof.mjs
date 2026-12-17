import { createHmac } from "node:crypto";

export function roomProof(cfg, room) {
  if (!/^[a-f0-9]{32}$/.test(room)) throw Error("Invalid room.");
  if (!Object.hasOwn(cfg, "grant"))
    return createHmac("sha256", cfg.secret).update(room).digest("hex");
  if (!/^[a-f0-9]{32}\.[0-9]{10}$/.test(cfg.grant) ||
      !/^[a-f0-9]{64}$/.test(cfg.key) ||
      Number(cfg.grant.split(".")[1]) * 1000 <= Date.now())
    throw Error("Test relay grant invalid or expired.");
  return "test." + cfg.grant + "." +
    createHmac("sha256", cfg.key).update(room).digest("hex");
}
