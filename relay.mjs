import { randomBytes, createCipheriv, createDecipheriv } from "node:crypto";
export const random = () => randomBytes(16).toString("hex");
export const pause = (ms) => new Promise((r) => setTimeout(r, ms));
export function seal(c, event) {
  const uid = random(),
    iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", Buffer.from(c.key, "hex"), iv);
  cipher.setAAD(Buffer.from(c.room + uid));
  const data = Buffer.concat([
    iv,
    cipher.update(JSON.stringify(event)),
    cipher.final(),
    cipher.getAuthTag(),
  ]);
  return { op: "write", uid, payload: data.toString("base64") };
}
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
