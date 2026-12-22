# Agent Sandbox Check

Review Docker settings before assigning an offline job to a container. Pipe the configuration directly to the checker to avoid saving a copy of the raw export.

```sh
set -o pipefail
docker container inspect my-agent | agent-sandbox-check -
```

The checker needs no Docker access. For an existing file, run `agent-sandbox-check inspect.json`. Keep inspect exports private. They can contain environment secrets. The JSON report identifies containers and mounts by zero-based index and omits paths, commands and environment values.

Try `python3 agent_sandbox_check.py example.json` in this checkout. The sample flags `host_bind[0]` and exits 1. Set `Mounts` to `[]` to try the passing case.

The offline policy expects a numeric nonzero UID, a read-only root filesystem, no privileged mode, no network, all capabilities dropped, no added capabilities and no host PID or IPC namespace. It flags all bind mounts and writable non-tmpfs mounts. A read-only socket bind can still grant access to a service.

## Review Compose before launch

Run this from a trusted Compose project using the same files and profiles as the planned deployment. [Compose renders the merged configuration](https://docs.docker.com/reference/cli/docker/compose/config/), which can include secrets. Keep the output private.

```bash
set -o pipefail
docker compose config --format json | agent-sandbox-check --compose -
```

For saved JSON use `agent-sandbox-check --compose rendered.json`. Each index refers to a service in alphabetical order by name, starting at zero. Mount indices follow the rendered `volumes` array. Use `cap_drop: [ALL]`, `network_mode: none`, `read_only: true` and an explicit nonzero numeric user. An image's default user cannot be confirmed here.

Bind, volume and tmpfs entries are supported. Configs, secrets, inherited volumes, devices and API socket access produce separate review findings. Check the actual container with inspect as well. Image volumes, lifecycle hooks and runtime overrides are outside this preflight.

## Reproduce the benchmark

Run `python3 benchmark.py --render` from the checkout with Docker Compose installed, or `python3 benchmark.py` to test the synthetic settings with Python alone. No containers start. Compose v5.6.0 validated the entire 12-service example. The checker flagged all nine expected policy violations, including the read-only bind mount, and left all three controls clean. The benchmark measures agreement with the [fixture expectations](benchmark.py).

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
