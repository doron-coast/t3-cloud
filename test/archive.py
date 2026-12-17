"""Run the actual transfer decoder against authenticated synthetic data."""

import base64
import hashlib
import json
import os
from pathlib import Path
import runpy
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

restore = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "codex_transfer.py")
)["restore"]
cipher = AESGCM(AESGCM.generate_key(bit_length=256))
room, uid = "test", "event"
for filename in [
    "cloud_project.py",
    "other.py",
    "../client.bundle",
    ".git/config",
    "a/b.bundle",
    "client.bundle.py",
]:
    data = json.dumps({filename: "YWJj"}).encode()
    payload = json.dumps({"part": 0, "data": base64.b64encode(data).decode()}).encode()
    nonce = os.urandom(12)
    enc = nonce + cipher.encrypt(nonce, payload, (room + uid).encode())
    row = {"seq": 1, "uid": uid, "payload": base64.b64encode(enc).decode()}
    with (
        patch.dict(restore.__globals__, post=lambda _: [row], cipher=cipher, room=room),
        patch("builtins.open") as writer,
        patch("subprocess.run") as runner,
    ):
        try:
            restore(1, hashlib.sha256(data).hexdigest())
        except ValueError as error:
            assert "Invalid filename" in str(error)
        else:
            raise AssertionError(filename)
        writer.assert_not_called()
        runner.assert_not_called()
print("Authenticated relay cannot install scripts or arbitrary paths")

import tempfile

main = runpy.run_path(str(Path(__file__).resolve().parents[1] / "cloud_project.py"))[
    "main"
]
with (
    tempfile.TemporaryDirectory() as directory,
    patch("subprocess.check_output") as git,
):
    root = Path(directory)
    main.__globals__["ROOT"] = root

    def rejected(name, commit="a" * 40, branch="t3/" + "a" * 36):
        (root / "project.json").write_text(
            json.dumps({"repos": {name: commit}, "branch": branch})
        )
        try:
            main("setup")
        except ValueError:
            pass
        else:
            raise AssertionError(name)
        git.assert_not_called()

    for name in ["..", "../example", "/tmp", "folder/sub", ".git", "ready", "x" * 41]:
        rejected(name)
    rejected("client", "HEAD")
    rejected("client", branch="-f")
    (root / "repos").symlink_to(root, target_is_directory=True)
    rejected("client")
    (root / "repos").unlink()
    (root / "repos").mkdir()
    (root / "repos/client").symlink_to(root, target_is_directory=True)
    rejected("client")
print("Traversal, invalid metadata and redirected roots rejected before Git")

# Use the same relay client identity as the deployed Worker preflight.
post = restore.__globals__["post"]
with (
    patch.dict(
        post.__globals__, url="https://example.invalid", room="fake", proof="fake"
    ),
    patch("urllib.request.build_opener") as opener,
):
    opener.return_value.open.side_effect = RuntimeError("offline")
    try:
        post({"op": "read", "after": 0})
    except RuntimeError as err:
        assert str(err) == "offline"
    request = opener.return_value.open.call_args.args[0]
    assert request.get_header("User-agent") == "CloudTrial/1"
print("Codex transfer uses the same client identifier as preflight")
