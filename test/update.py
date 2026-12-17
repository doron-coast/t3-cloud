"""Exercise the real updater and installer with isolated files and no GitHub traffic."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch
import zipfile


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"unexpected success for {args}")


def run(*args):
    with patch.object(sys, "argv", ["update.py", *args]):
        update.main()


def github(directory, *args, timeout):
    calls.append(args[0])
    if args[0] == "api":
        assert args[3].startswith("repos/example/project/releases/")
        return json.dumps(metadata)
    if args[0] == "release":
        assert args[1:5] == ("download", tag, "--repo", "github.com/example/project")
        shutil.copyfile(bundle, args[-1])
        return
    assert args[:2] == ("attestation", "verify")
    assert "--deny-self-hosted-runners" in args
    assert args[args.index("--cert-identity")+1] == (
        "https://github.com/example/project/.github/workflows/release.yml@refs/tags/v2.0.0")
    if not verified:
        raise ValueError("Signature rejected")


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    os.environ["HOME"] = str(home)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import install
    import update

    old = install.ROOT / "release-original"
    old.mkdir(parents=True)
    (old / "package.json").write_text('{"version":"1.0.0"}')
    (old / "t3-cloud").touch()
    install.point(install.CURRENT, old)
    tag = "v2.0.0"
    bundle = home / "t3-cloud-2.0.0.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        for name in sorted(update.REQUIRED):
            file = home / "source" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('{"version":"2.0.0"}' if name == "package.json" else "raise AssertionError")
            z.write(file, "t3-cloud/" + name)
    digest = "sha256:" + hashlib.sha256(bundle.read_bytes()).hexdigest()
    asset = dict(name=bundle.name, digest=digest, size=bundle.stat().st_size)
    metadata = dict(tag_name=tag, draft=False, prerelease=False, assets=[asset],
                    html_url="https://github.com/example/project/releases/tag/" + tag)
    calls = []
    verified = False
    with patch.object(install, "SOURCE", old), patch.object(update, "gh", github):
        run("--startup")
        rejects(run, "--source", "https://other.example/project")
        run("--source", "example/project")
        rejects(run, "--source", "example/other")
        run("--startup")
        rejects(run, "--apply", "../bad")
        assert not calls
        run("--enable-auto")
        run("--startup")
        run("--startup")
        assert calls == ["api"]
        run("--disable-auto")
        with patch.dict(metadata, html_url="https://other.example"):
            rejects(run, "--apply", tag)
        with patch.dict(metadata, tag_name="v0.1.0", html_url="https://github.com/example/project/releases/tag/v0.1.0"):
            rejects(run, "--apply", "v0.1.0")
        with patch.dict(asset, digest="sha256:wrong"):
            rejects(run, "--apply", tag)
        assert "attestation" not in calls
        rejects(run, "--apply", tag)
        assert calls[-1] == "attestation"
        assert install.target(install.CURRENT) == old
        verified = True
        run("--apply", tag)
        assert install.target(install.CURRENT) != old
        assert install.target(install.PREVIOUS) == old
        install.activate(rollback=True)
        assert install.target(install.CURRENT) == old
        run("--reset")
        assert not update.CONFIG.exists()

    for path, mode in (("t3-cloud/../escape", 0o100644), ("/escape", 0o100644), ("t3-cloud/link", 0o120777)):
        with zipfile.ZipFile(bundle, "w") as z:
            entry = zipfile.ZipInfo(path)
            entry.external_attr = mode << 16
            z.writestr(entry, "escape")
        rejects(update.unpack, bundle, home / "extracted", tag)
        assert not (home / "escape").exists()
        assert not (home / "extracted").exists()
    print("Update tests passed")
