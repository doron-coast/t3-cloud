"""Check a locally pinned GitHub repository for signed release updates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

import install

CONFIG = Path.home() / ".t3-cloud/releases.json"
LIMIT = 16 * 1024 * 1024
REQUIRED = {"package.json", "t3-cloud", "install.py", "start.sh", "release.py",
            "update.py", "bridge.mjs", "claude.mjs", "workflows/cloud-pair.mjs"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def repository(name):
    require(isinstance(name, str) and re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}", name),
        "Specify a trusted GitHub OWNER/REPO.")
    return name


def version(tag):
    require(isinstance(tag, str) and re.fullmatch(r"v(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", tag),
            "Expected a stable release tag such as v1.2.3.")
    return tuple(map(int, tag[1:].split(".")))


def save(config):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, mode="w", delete=False) as f:
        json.dump(config, f)
    Path(f.name).replace(CONFIG)


def gh(directory, *args, timeout=30):
    env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1")
    env.pop("GH_REPO", None)
    proc = subprocess.run(["gh", *args], cwd=directory, env=env, timeout=timeout,
                          stdin=subprocess.DEVNULL, capture_output=True)
    require(proc.returncode == 0, f"GitHub {args[0]} failed. Check gh version, authentication and release provenance.")
    return proc.stdout


def unpack(archive, directory, tag):
    names = []
    seen = set()
    size = 0
    with zipfile.ZipFile(archive) as bundle:
        require(len(bundle.infolist()) <= 512, "Too many archive entries.")
        for entry in bundle.infolist():
            parts = entry.filename.split("/")
            require(entry.filename == entry.orig_filename and len(parts) >= 2 and
                    parts[0] == "t3-cloud" and all(
                        re.fullmatch(r"[a-zA-Z0-9._-]+", s) and s not in (".", "..")
                        for s in parts[1:]) and stat.S_ISREG(entry.external_attr >> 16),
                    "Unsafe release entry.")
            size += entry.file_size
            name = "/".join(parts[1:])
            require(name.lower() not in seen and size <= 4 * LIMIT, "Duplicate entry or expanded size limit.")
            seen.add(name.lower())
            names.append(name)
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(bundle.read(entry))
    require(REQUIRED.issubset(names), "Incomplete release.")
    info = json.loads((directory / "package.json").read_text())
    require(info["version"] == tag[1:], "Package version differs from the release tag.")
    return names


def check(directory, repo, requested, startup):
    tag_or_latest = "latest"
    if requested:
        version(requested)
        tag_or_latest = "tags/" + requested
    meta = json.loads(gh(directory, "api", "--hostname", "github.com",
                         f"repos/{repo}/releases/{tag_or_latest}", timeout=4 if startup else 30))
    tag = meta["tag_name"]
    release = version(tag)
    require(meta["draft"] is False and meta["prerelease"] is False and
            meta["html_url"] == f"https://github.com/{repo}/releases/tag/{tag}" and
            (not requested or tag == requested), "Unexpected repository, release or tag.")
    installed = version("v" + json.loads((install.SOURCE / "package.json").read_text())["version"])
    if release <= installed:
        require(not requested, "Only newer releases can be applied. Use rollback for the previous installation.")
        if not startup:
            print("No newer stable release.")
        return
    if not requested:
        print(f"New release at {meta['html_url']}. Review it and stop T3 before running t3-cloud update --apply {tag}.")
        return

    name = f"t3-cloud-{tag[1:]}.zip"
    matches = [a for a in meta["assets"] if a["name"] == name]
    require(len(matches) == 1 and 0 < matches[0]["size"] <= LIMIT, "Missing or oversized release package.")
    archive = directory / name
    gh(directory, "release", "download", tag, "--repo", "github.com/" + repo,
       "--pattern", name, "--output", str(archive), timeout=120)
    require(archive.stat().st_size == matches[0]["size"] and
            matches[0].get("digest") == "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest(),
            "GitHub asset digest missing or incorrect.")
    gh(directory, "attestation", "verify", str(archive), "--repo", repo,
       "--cert-identity", f"https://github.com/{repo}/.github/workflows/release.yml@refs/tags/{tag}",
       "--deny-self-hosted-runners", timeout=90)
    candidate = directory / "candidate"
    files = unpack(archive, candidate, tag)
    require(install.target(install.CURRENT) == install.SOURCE,
            "Run the update from the current installation. A source checkout cannot update another version.")
    # Only the currently installed installer runs. New code runs after the user's next launch.
    install.activate(source=candidate, files=files)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--source", metavar="OWNER/REPO", help="Trust this canonical GitHub repo for release updates")
    group.add_argument("--apply", metavar="TAG", help="Verify and activate a newer signed version")
    group.add_argument("--enable-auto", action="store_true", help="Check metadata on start at most daily")
    group.add_argument("--disable-auto", action="store_true")
    group.add_argument("--reset", action="store_true", help="Clear the trusted source and disable checks")
    group.add_argument("--startup", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    require(not CONFIG.is_symlink(), "Unexpected update configuration link.")
    if args.reset:
        CONFIG.unlink(missing_ok=True)
        return
    config = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if args.source is not None:
        require(not config, "Release source already selected. Review it before using --reset.")
        save(dict(repo=repository(args.source), auto=False))
        print(f"Trusted release source https://github.com/{args.source}. Automatic checks are off.")
        return
    if args.startup and (not config.get("auto") or time.time() - config.get("last", 0) < 86400):
        return
    require(config, "No trusted release source. See UPDATES.md before using --source OWNER/REPO.")
    repo = repository(config["repo"])
    if args.enable_auto or args.disable_auto:
        config["auto"] = args.enable_auto
        save(config)
        print("Daily startup checks", "enabled" if args.enable_auto else "disabled")
        return
    if args.startup:
        config["last"] = time.time()
        save(config)
    with tempfile.TemporaryDirectory() as work:
        check(Path(work).resolve(), repo, args.apply, args.startup)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile) as err:
        sys.exit("Update unavailable. Check the installed GitHub CLI, profile and published release.")
    except ValueError as err:
        sys.exit(str(err))
