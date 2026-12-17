"""Run inside the Codex Cloud session. One encrypted relay room per turn."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post(body):
    request = urllib.request.Request(
        url + "/v1",
        json.dumps(body).encode(),
        {
            "X-Room": room,
            "X-Proof": proof,
            "Content-Type": "application/json",
            "User-Agent": "CloudTrial/1",
        },
    )
    with urllib.request.build_opener(Direct()).open(request, timeout=15) as response:
        return json.load(response)


def send(event):
    nonce = os.urandom(12)
    uid = os.urandom(16).hex()
    data = cipher.encrypt(nonce, json.dumps(event).encode(), (room + uid).encode())
    if not post(
        dict(op="write", uid=uid, payload=base64.b64encode(nonce + data).decode())
    )["ok"]:
        raise RuntimeError("Delivery failed")


def restore(count, digest):
    offset = 0
    data = bytearray()
    index = 0
    while index < count:
        rows = post(dict(op="read", after=offset))
        if not rows:
            raise RuntimeError("Incomplete transfer")
        for row in rows:
            enc = base64.b64decode(row["payload"])
            chunk = json.loads(
                cipher.decrypt(enc[:12], enc[12:], (room + row["uid"]).encode())
            )
            if chunk["part"] != index:
                raise RuntimeError("Unexpected part")
            data.extend(base64.b64decode(chunk["data"], validate=True))
            offset = row["seq"]
            index += 1
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError("Snapshot digest mismatch")
    files = json.loads(data)
    if not isinstance(files, dict) or any(
        not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}\.bundle", name) for name in files
    ):
        raise ValueError("Invalid filename")
    expected = json.loads(Path("project.json").read_text())["repos"]
    if set(files) != {name + ".bundle" for name in expected}:
        raise ValueError("Unexpected bundle set")
    for filename, content in files.items():
        with open(filename, "xb") as file:
            file.write(base64.b64decode(content, validate=True))
    subprocess.run([sys.executable, "cloud_project.py", "setup"], check=True)


if __name__ == "__main__":
    os.umask(0o077)
    url, room, proof, key, count, digest = json.load(sys.stdin)
    cipher = AESGCM(bytes.fromhex(key))
    if sys.argv[1] == "begin":
        if count:
            restore(count, digest)
        if not Path("repos/ready").is_file():
            raise RuntimeError("Missing workspace")
        send({"type": "ready"})
    elif sys.argv[1] == "finish":
        changes = subprocess.check_output(
            [sys.executable, "cloud_project.py", "capture"]
        )
        send({"type": "changes", "changes": json.loads(changes)})
