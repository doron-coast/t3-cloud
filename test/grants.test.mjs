import test from "node:test";
import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import worker from "../worker.mjs";
import { roomProof } from "../room-proof.mjs";

test("Python issuer and both adapters agree with Worker isolation, expiry and rotation", async t => {
  const home = mkdtempSync(join(tmpdir(), "test-grants-"));
  t.after(() => rmSync(home, {recursive:true, force:true}));
  const secret = randomBytes(32).toString("hex");
  const test_secret = randomBytes(32).toString("hex");
  mkdirSync(join(home,".t3-cloud"));
  const url = "https://t3-trial-"+"0".repeat(16)+"."+"example.workers"+".dev";
  writeFileSync(join(home,".t3-cloud/relay.json"), JSON.stringify({secret,test_secret,url,ready:true}));
  const issue = () => {
    const result = spawnSync("python3",["setup.py","grant","7"], {env:{...process.env, HOME:home}});
    assert.equal(result.status,0);
    const cfg = JSON.parse(result.stdout);
    assert.deepEqual(Object.keys(cfg).sort(), ["grant","key","ready","url"]);
    return cfg;
  };
  const env = {SECRET:secret, TEST_SECRET:test_secret, DB:{
    prepare: () => ({bind: room => ({all: () => ({results:[room]})})})
  }};
  const room = "a".repeat(32);
  const read = async (proof, id=room) => {
    const res = await worker.fetch(new Request(url+"/v1", {method:"POST",
      headers:{"X-Room":id,"X-Proof":proof},body:'{"op":"read","after":0}'}),env);
    return res.ok ? (await res.json())[0] : res.status;
  };
  const cfg = issue(), proof = roomProof(cfg,room);
  assert.equal(await read(roomProof({secret},room)),room);
  assert.equal(await read(proof),"test:"+cfg.grant+":"+room);
  assert.notEqual(await read(proof),await read(roomProof(issue(),room)));
  assert.equal(await read(proof,"b".repeat(32)),403);
  assert.equal(await read(proof.replace(cfg.grant,cfg.grant.split(".")[0]+".9999999999")),403);
  const grant = cfg.grant.split(".")[0]+".1000000000";
  const mac = (k,v) => createHmac("sha256",k).update(v).digest("hex");
  assert.equal(await read("test."+grant+"."+mac(mac(test_secret,"test-v1:"+grant),room)),403);
  assert.throws(()=>roomProof({...cfg,grant},room),/expired/);
  env.TEST_SECRET = "rotated";
  assert.equal(await read(proof),403);
  assert.equal(await read(roomProof({secret},room)),room);
});
