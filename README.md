# Agent Sandbox Check

[![GitHub Marketplace v1.1.0](https://img.shields.io/badge/GitHub%20Marketplace-v1.1.0-0969da?logo=github&logoColor=white)](https://github.com/marketplace/actions/agent-sandbox-check)

[Install](#install-and-test) · [Copy a step](#github-actions) · [Full workflow](#full-workflow) · [Marketplace](https://github.com/marketplace/actions/agent-sandbox-check) · [Local MCP](#local-mcp-server) · [Release files](https://github.com/prateek121/agent-sandbox-check/releases/tag/v1.1.0)

Review Docker settings before assigning an offline job to a container.

## Install and test

Install from [PyPI](https://pypi.org/project/agent-sandbox-check/) in a Python 3.9+ virtual environment.

```sh
python3 -m pip install agent-sandbox-check
agent-sandbox-check --help
```

Try a synthetic Compose service in your shell after installation. This runs offline without Docker or a checkout.

```sh
agent-sandbox-check --compose - <<'JSON'
{"services":{"demo":{
  "image":"example.invalid/demo:1", "user":"10001", "network_mode":"none",
  "read_only":true, "cap_drop":["ALL"], "privileged":true
}}}
JSON
```

Expect one `privileged` finding and exit 1. Change `"privileged":true` to `"privileged":false` and rerun for an empty findings list and exit 0.

From a checkout, run `python3 agent_sandbox_check.py example.json` to test a Docker inspect export. The sample flags `host_bind[0]` and exits 1. Set `Mounts` to `[]` to try the passing case.

Exit codes are 0 for clean, 1 for review findings and 2 for invalid input or command errors. Run `python3 -m unittest discover -v` in the checkout.

## Review a container

Pipe the configuration directly to the checker to avoid saving a copy of the raw export.

```sh
set -o pipefail
docker container inspect my-agent | agent-sandbox-check -
```

The checker needs no Docker access. For an existing file, run `agent-sandbox-check inspect.json`. Keep inspect exports private. They can contain environment secrets. The JSON report identifies containers and mounts by zero-based index and omits paths, commands and environment values.

The offline policy expects a numeric nonzero UID, a read-only root filesystem, no privileged mode, no network, all capabilities dropped, no added capabilities and no host PID or IPC namespace. It flags all bind mounts and writable non-tmpfs mounts. A read-only socket bind can still grant access to a service.

## Review Compose before launch

Run this from a trusted Compose project using the same files and profiles as the planned deployment. [Compose renders the merged configuration](https://docs.docker.com/reference/cli/docker/compose/config/), which can include secrets. Keep the output private.

```bash
set -o pipefail
docker compose config --format json | agent-sandbox-check --compose -
```

For saved JSON use `agent-sandbox-check --compose rendered.json`. Each index refers to a service in alphabetical order by name, starting at zero. Mount indices follow the rendered `volumes` array. Use `cap_drop: [ALL]`, `network_mode: none`, `read_only: true` and an explicit nonzero numeric user. An image's default user cannot be confirmed here.

Bind, volume and tmpfs entries are supported. Configs, secrets, inherited volumes, devices and API socket access produce separate review findings. Check the actual container with inspect as well. Image volumes and runtime overrides are outside this preflight.

### Lifecycle settings

The source checkout adds [Compose lifecycle checks](https://docs.docker.com/compose/how-tos/lifecycle/) beyond v1.1.0. Use `python3 agent_sandbox_check.py --compose rendered.json` from this checkout to try them. A previously passing configuration can now return exit 1 when a step requests additional access.

- `pre_start` runs in a separate init container. Use [Docker Compose 5.3 or newer](https://docs.docker.com/reference/compose-file/services/#pre_start) to expand inherited settings before review. Each rendered step receives the same container policy as the service.
- `post_start` and `pre_stop` run inside the service. The checker reviews explicit user and privilege overrides. A user override needs a numeric, nonzero UID. With no override, the service user check covers the hook.

For example, `post_start[1].privileged` identifies the second post-start hook. Review why that hook needs additional access and whether it can run with the service permissions. The checker never executes commands or reports their contents. It cannot determine what a command does or whether a hook actually ran.

**Check the rendered step against your intended permissions.** A service can mount a named volume read-only while its init step mounts the same target read-write. In that case, `pre_start[0].writable_mount[0]` points to the first mount on the first step. Check whether the init task needs to write there.

Compose JSON also loses information about [YAML merge directives](https://docs.docker.com/reference/compose-file/merge/). In a synthetic test on Compose 5.6.0, 5.6.1 and 5.8.1, putting `user: !reset null` inside a `pre_start` step produced the same JSON as omitting the step's user. Both retained the service UID. If you rely on `!reset` or `!override`, compare the rendered user, capabilities and mounts with the source configuration privately. A passing review cannot confirm that a directive took effect.

## Reproduce the benchmark

Run `python3 benchmark.py --render` from the checkout with Docker Compose installed, or `python3 benchmark.py` to test the synthetic settings with Python alone. No containers start. Compose v5.6.0 validated the entire 12-service example. The checker flagged all nine expected policy violations, including the read-only bind mount, and left all three controls clean. The benchmark measures agreement with the [fixture expectations](benchmark.py).

Run `python3 benchmark.py --lifecycle --render` to validate and review ten synthetic lifecycle cases. Omit `--render` to use Python alone. Docker Compose v5.6.0 accepted all ten configurations. Seven need review under this tool's offline policy. The other three cover an init container, an inherited user and a nonzero UID override. These counts describe the fixtures only.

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

## Local MCP server

[Download the MCP bundle](https://github.com/prateek121/agent-sandbox-check/releases/download/v1.1.0/agent-sandbox-check.mcpb) for a client supporting MCPB 0.4 and the uv runtime. The first launch downloads dependencies. Alternatively, install the stdio command in a Python 3.10+ virtual environment.

```bash
python3 -m pip install 'agent-sandbox-check[mcp]'
```

Copy [the sample configuration](mcp.example.json) into your client. Set `command` to the absolute path of `agent-sandbox-check-mcp` and replace the sample paths with trusted absolute paths. The example fixtures are in the repository. Ask the client to call `review_agent_sandbox` with no arguments.

> Which container indices need review and which policy checks failed?

The bundle accepts an inspect export. For rendered Compose JSON add <code>--compose</code> before the path in the stdio configuration. The report includes at most 50 flagged entries with indices and finding codes. It omits commands, host paths and environment values.

The server rereads the configured files locally on each call. It provides no shell, arbitrary path input or network listener. Your client may send tool results to its model. Keep the files in a trusted directory. Treat tool errors as incomplete reviews. Run `python smoke_mcp.py` from the checkout with the installed environment active to test discovery, a real call and an invalid input.

## GitHub Actions

### Add one step

Paste this under `steps:` on an Ubuntu runner after a trusted step writes a Docker inspect export. Replace `inspect.json` with its path. Keep raw exports out of Git and logs.

```yaml
- uses: prateek121/agent-sandbox-check@6ec9e0e50ec557b0c5a18f77cf66847ec8fbc7b5 # v1.1.0
  with:
    inspect: inspect.json
```

The step fails on findings or invalid input. For a trusted rendered Compose export, set `inspect: rendered.json` and `compose: "true"`.

### Full workflow

Save as `.github/workflows/agent-sandbox-check.yml` on your default branch. Choose **Actions → Agent Sandbox Check → Run workflow**. This demo uses synthetic Compose JSON and needs no checkout, Docker daemon or secrets.

```yaml
name: Agent Sandbox Check
on: workflow_dispatch
permissions: {}
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - name: Write a sample Compose service
        run: |
          cat > rendered.json <<'JSON'
          {"services":{"worker":{
            "image":"example.invalid/demo:1",
            "user":"10001:10001",
            "network_mode":"none",
            "read_only":true,
            "cap_drop":["ALL"]
          }}}
          JSON
      - uses: prateek121/agent-sandbox-check@6ec9e0e50ec557b0c5a18f77cf66847ec8fbc7b5 # v1.1.0
        with:
          inspect: rendered.json
          compose: "true"
```

Expect an empty findings list. Change `"read_only":true` to `"read_only":false` in the sample to see the step fail with `writable_root`.

This checks the supplied configuration only. It cannot validate export provenance, live isolation, image contents, kernel controls or resource limits. Use a trusted runner to collect evidence before workloads start.

## Share a workflow

[Report a use case or integration problem](https://github.com/prateek121/agent-sandbox-check/issues/new?template=workflow.yml). Include only public links or synthetic examples. No usage telemetry is collected by this tool.

[MIT licensed](LICENSE).
