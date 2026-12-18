"""Build a deterministic source-only ZIP from a fixed file list."""

import argparse
import hashlib
from pathlib import Path
import zipfile

FILES = """
.github/workflows/release.yml
GIT.md
NATIVE.md
UPDATES.md
WORKFLOWS.md
RELAY.md
SECURITY.md
room-proof.mjs
test/grants.test.mjs
update.py
test/update.py
workflows/cloud-team.mjs
.github/workflows/tests.yml
.gitignore
CONTRIBUTING.md
HISTORY.md
LICENSE
PROJECTS.md
README.md
bridge.mjs
desktop.py
desktop-entry.mjs
routing.template
provider-auth.mjs
check-relay.mjs
claude.mjs
cloud_project.py
codex-project.mjs
codex_transfer.py
coordinate.py
fixture-capture.mjs
fixtures/bootstrap.sh
fixtures/client.bundle
fixtures/instructions.bundle
fixtures/service.bundle
hook.mjs
install.py
doctor.py
rebind.py
t3-cloud
test/install.py
test/doctor.py
test/rebind.py
launch.py
package.json
permission-trace.mjs
permissions.mjs
project.mjs
projects.py
relay.mjs
release.py
schema.sql
setup.py
simulator.mjs
start.sh
team.mjs
test.mjs
test/archive.py
test/claude
test/codex
test/coordination.py
test/deploy.py
test/dispatch.py
test/events.py
test/fixture.py
test/guard.py
test/launch.py
test/permissions.test.mjs
test/project.test.mjs
test/relay.mjs
test/relay.test.mjs
test/steer.test.mjs
test/tickets.test.mjs
test/ui.py
test/workspace.py
test/workspace_ui.py
test/workflow.py
test/desktop_test.py
workflows/cloud-pair.mjs
workflows/cloud-delivery.mjs
worker.mjs
""".split()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    with zipfile.ZipFile(args.destination, "x") as archive:
        for name in FILES:
            path = root / name
            if not path.is_file() or path.resolve() != path:
                raise ValueError("Missing source or symlink: " + name)
            item = zipfile.ZipInfo("t3-cloud/" + name)
            item.create_system = 3
            mode = (
                0o100755
                if name
                in (
                    "test/claude",
                    "test/codex",
                    "simulator.mjs",
                    "bridge.mjs",
                    "start.sh",
                    "t3-cloud",
                    "fixtures/bootstrap.sh",
                )
                else 0o100644
            )
            item.external_attr = mode << 16
            archive.writestr(
                item, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED
            )
    print(hashlib.sha256(args.destination.read_bytes()).hexdigest(), args.destination)


if __name__ == "__main__":
    main()
