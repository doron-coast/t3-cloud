# Isolated live testing

Offline tests use the real Worker handler on loopback with synthetic data. They need no login, grant or deployment. Use a grant only for live testing from another trusted machine. A grant does not sign in to either provider, extend provider sessions, dismiss approvals or change network allowlists.

## Installed commands

Run `t3-cloud relay check` to verify an existing relay. A delegated profile shows its expiry in UTC. The installed equivalents of the source commands below are `t3-cloud relay upgrade`, `t3-cloud relay grant 7` and `t3-cloud relay accept`. Always pipe a grant directly to a trusted receiver. A check never provisions a Worker.

## One-time setup

The owner runs these commands from the installed source directory on the Mac. Fresh deployments include test support. For a pre-0.15 Worker, inspect the source first and run the upgrade during a quiet period.

```bash
cd ~/.local/share/t3-cloud/current
python3 setup.py upgrade
```

Upgrade replaces the recorded Worker's code and bindings and rotates the test signing secret. Use only with an unmodified deployment created by this project. It requires the owner's scoped Cloudflare token in an interactive terminal and the explicit word UPGRADE. It keeps the existing D1 database, endpoint and normal room secret. Repeating the upgrade revokes **all** previously issued test grants. Check the account and Worker name before proceeding.

## Delegate a testing window

Choose a trusted SSH destination with this version installed and a dedicated user account with no existing relay record. Verify its host key independently. Replace TEST_HOST with that SSH alias. This example grants seven days. Choose 1 to 90 whole days. Use the shortest useful duration.

```bash
set -o pipefail
python3 setup.py grant 7 | ssh -T TEST_HOST 'cd ~/.local/share/t3-cloud/current && python3 setup.py accept'
```

The receiver checks the Worker before saving a private ~/.t3-cloud/relay.json. It refuses to overwrite an existing file. Never print the pipe contents, send them in chat or save them in a repository. Run normal T3 Cloud commands on the test machine. Use synthetic projects and the existing allowlisted endpoint.

Each grant can sign fresh room IDs without a fixed batch size. The Worker separates storage by grant and rejects expired proofs on each request. The remote profile gets a bearer key for that grant. Each cloud session receives only its own room proof and encryption material. A compromised testing machine can use the shared Worker and D1 quotas, and access that machine's test data and provider sessions. There is no per-grant spending limit. Normal rooms have a separate signing secret.

After expiry, stop the test processes. Remove only the dedicated testing profile's grant record after confirming it has a grant field and no owner secret. A new grant starts an independent namespace and cannot resume old rooms. Removing a file does not revoke copies. Rotate the test secret to revoke early. Expiry blocks access but does not immediately erase D1 rows. The Worker removes expired rows on subsequent writes. T3 history, local snapshots and vendor sessions have independent lifetimes.
