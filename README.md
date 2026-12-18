# Agent Sandbox Check

Review Docker settings before assigning an offline job to a container. Pipe the configuration directly to the checker to avoid saving a copy of the raw export.

```sh
set -o pipefail
docker container inspect my-agent | agent-sandbox-check -
```

The checker needs no Docker access. For an existing file, run `agent-sandbox-check inspect.json`. Keep inspect exports private. They can contain environment secrets. The JSON report identifies containers and mounts by zero-based index and omits paths, commands and environment values.

Try `python3 agent_sandbox_check.py example.json` in this checkout. The sample flags `host_bind[0]` and exits 1. Set `Mounts` to `[]` to try the passing case.

The offline policy expects a numeric nonzero UID, a read-only root filesystem, no privileged mode, no network, all capabilities dropped, no added capabilities and no host PID or IPC namespace. It flags all bind mounts and writable non-tmpfs mounts. A read-only socket bind can still grant access to a service.

## Saving a smaller export

If a later step needs a file, run this Bash example from the checker checkout with jq installed.

```bash
set -eo pipefail
umask 077
evidence=$(mktemp)
trap 'rm -f "$evidence"' EXIT
docker container inspect my-agent | jq -f inspect-fields.jq > "$evidence"
agent-sandbox-check "$evidence"
```

The filter keeps only fields used by the policy. It drops environment variables, commands and mount paths. It preserves missing keys because filling in a missing `CapAdd` with `null` can make incomplete evidence pass. Keep the file private. Retained fields such as `Config.User` can still identify a user.

## GitHub Actions

After a trusted step produces a local inspect export, add this step on an Ubuntu runner.

```yaml
- uses: prateek121/agent-sandbox-check@v1.0.1
  with:
    inspect: inspect.json
```

This checks the supplied configuration only. It cannot validate export provenance, live isolation, image contents, kernel controls or resource limits. Use a trusted runner to collect evidence before workloads start.

## Install and test

In a Python 3.9+ virtual environment with Git available, run the following command.

```sh
python3 -m pip install "git+https://github.com/prateek121/agent-sandbox-check.git@v1.0.1"
```

Exit codes are 0 for clean, 1 for review findings and 2 for invalid input or command errors. Run `python3 -m unittest discover -v` in the checkout. MIT licensed.
