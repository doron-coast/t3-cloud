"""Uploaded with a project. Only Git snapshots and logical names travel with it."""

import json
import re
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def git(folder, *args, env=None):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.quotePath=true", *args],
        cwd=folder,
        env=env,
        stderr=subprocess.DEVNULL,
        timeout=25,
    )


def check_paths(paths):
    for raw in paths.rstrip(b"\0").split(b"\0"):
        parts = raw.decode().lower().split("/")
        name = parts[-1]
        if (
            ".git" in parts
            or ".." in parts
            or any(ord(c) < 32 or ord(c) == 127 for c in raw.decode())
            or name in (".npmrc", ".netrc", "id_rsa", "id_ed25519", "credentials.json")
            or name.endswith((".key", ".pem", ".p12", ".pfx"))
            or (name == ".env" or name.startswith(".env.") and name != ".env.example")
        ):
            raise ValueError(
                "Unsafe path or possible credential file in snapshot or changes"
            )


def main(action):
    project = json.loads((ROOT / "project.json").read_text())
    repos = project["repos"]
    if (
        not isinstance(repos, dict)
        or not repos
        or not re.fullmatch(r"t3/[a-f0-9-]{36}", project["branch"])
    ):
        raise ValueError("Invalid project metadata")
    for name, commit in repos.items():
        if (
            not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name)
            or name == "ready"
            or not re.fullmatch(r"[0-9a-f]{40}", commit)
        ):
            raise ValueError("Invalid repository metadata")
    if (ROOT / "repos").is_symlink():
        raise ValueError("Unexpected repository root")
    ready = ROOT / "repos" / "ready"
    changes = {}
    if action == "setup":
        ready.parent.mkdir(exist_ok=True)
        ready.unlink(missing_ok=True)
    for name, snapshot in project["repos"].items():
        folder = ready.parent / name
        if folder.is_symlink() or folder.resolve().parent != ROOT / "repos":
            raise ValueError("Unsafe checkout directory")
        if action == "setup" and not folder.exists():
            bundle = ROOT / (name + ".bundle")
            if (
                bundle.is_symlink()
                or not bundle.is_file()
                or git(ROOT, "bundle", "list-heads", str(bundle)).splitlines()
                != [(snapshot + " refs/heads/snapshot").encode()]
            ):
                raise ValueError("Unexpected bundle references")
            git(
                ROOT,
                "clone",
                "--template=",
                "-q",
                "-b",
                "snapshot",
                str(ROOT / (name + ".bundle")),
                str(folder),
            )
            git(folder, "switch", "-qc", project["branch"])
        if (
            folder.is_symlink()
            or not (folder / ".git").is_dir()
            or git(folder, "rev-parse", "origin/snapshot").decode().strip() != snapshot
        ):
            raise ValueError("Missing or incorrect checkout")
        if action == "capture":
            with tempfile.TemporaryDirectory() as tmp:
                env = dict(os.environ, GIT_INDEX_FILE=tmp + "/index")

                def index(*args, folder=folder, env=env):
                    return git(folder, *args, env=env)

                index("read-tree", "HEAD")
                index("add", "-A", "--", ".")
                check_paths(
                    index(
                        "diff",
                        "--cached",
                        "--name-only",
                        "-z",
                        "--no-renames",
                        snapshot,
                    )
                )
                changes[name] = index(
                    "diff",
                    "--cached",
                    "--binary",
                    "--no-renames",
                    "--no-ext-diff",
                    "--no-textconv",
                    snapshot,
                    "--",
                ).decode()
    if action == "setup":
        ready.touch()
    elif action == "capture":
        output = json.dumps(changes)
        if len(output) > 200000:
            raise ValueError("Changes exceed relay limit")
        print(output)


if __name__ == "__main__":
    # Keep cloud setup independent of inherited Git filters and rewrites.
    for key in list(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0"
    )
    main(sys.argv[1])
