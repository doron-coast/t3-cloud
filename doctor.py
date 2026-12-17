"""Offline diagnostics for the default live profile. No login checks or mutations."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def node_info(binary):
    if binary:
        try:
            raw = subprocess.check_output(
                [binary, "-p", "JSON.stringify([process.versions.node,process.execPath])"],
                env={"PATH": os.environ.get("PATH", "")},
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
            )
            version, executable = json.loads(raw)
            if isinstance(executable, str) and os.path.isabs(executable):
                return tuple(map(int, version.split("."))), executable
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            pass
    return (), None


def main():
    failed = []

    def check(label, passed, hint):
        print(("OK    " if passed else "FAIL  ") + label + ("" if passed else " — " + hint))
        if not passed:
            failed.append(label)

    # Preserve the stable installer symlink in the command arguments.
    root = Path(__file__).absolute().parent
    home = Path.home() / ".t3-cloud"
    settings = home / "t3-live-default/userdata/settings.json"
    print("Local setup for the default live profile. No network or sign-in checks.")
    check("Python 3.11+", sys.version_info >= (3, 11), "Use Python 3.11 or newer.")
    version, node = node_info(shutil.which("node"))
    check("Node.js 22.13+", version >= (22, 13), "Install a supported Node.js and check PATH.")
    for cli in ("git", "claude", "codex"):
        check(cli, shutil.which(cli), "Install the CLI and check PATH.")
    if shutil.which("t3"):
        print("OK    t3 on PATH")
    else:
        check("t3 absent, npx fallback for launch only. Install t3 for project and workflow commands", shutil.which("npx"),
              "Install T3 or npm with npx.")
    print("INFO  Relay record " + ("present, contents unchecked." if
          (home / "relay.json").is_file() else "absent. First live setup needs a relay."))

    if not settings.exists():
        print("INFO  No default profile yet. Live setup creates it.")
    else:
        try:
            if not settings.is_file():
                raise ValueError()
            profile = json.loads(settings.read_text(encoding="utf8"))
            providers = profile["providerInstances"]
            check("Built-in providers disabled",
                  all(providers[k]["enabled"] is False for k in ("codex", "claudeAgent")),
                  "Review the isolated profile before starting.")
            for cli, script, flags in (("codex", "bridge.mjs", ["--codex"]),
                                       ("claude", "claude.mjs", [])):
                item = providers[cli + "-cloud"]
                config = item["config"]
                check(cli + " cloud provider", item["driver"] == "acpRegistry"
                      and item["enabled"] is True and config["source"] == "local",
                      "Review the provider settings.")
                path = shutil.which(cli)
                if node and path:
                    check(cli + " adapter paths", config["commandPath"] == node
                          and config["commandArgs"] == [str(root / script), *flags, path],
                          "Stop T3 and review t3-cloud rebind before restarting.")
            if profile.get("workflowsEnabled") is not True:
                print("INFO  Enable Workflows in T3 settings for native workflows.")
            else:
                print("OK    Workflows enabled")
        except (KeyError, TypeError, OSError, ValueError, RecursionError):
            check("Default profile", False, "Review missing, unreadable or invalid settings.")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
