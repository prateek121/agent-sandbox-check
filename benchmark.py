"""Compare Compose validation with preflight of the same synthetic services."""
import argparse
import json
import subprocess
import tempfile

from agent_sandbox_check import review_document


BASE = {
    "image": "example.invalid/offline:fixture", "user": "10001:10001",
    "network_mode": "none", "read_only": True, "cap_drop": ["ALL"],
}

# Each case changes one setting. Expected results are independent of the checker.
CASES = {
    "baseline": ({}, []),
    "scratch": ({"tmpfs": ["/tmp"]}, []),
    "reference-data": ({"volumes": [
        {"type": "volume", "source": "reference", "target": "/data", "read_only": True}
    ]}, []),
    "bind": ({"volumes": [
        {"type": "bind", "source": "/fixture", "target": "/data", "read_only": True}
    ]}, ["host_bind[0]"]),
    "persistent-write": ({"volumes": [
        {"type": "volume", "source": "reference", "target": "/data"}
    ]}, ["writable_mount[0]"]),
    "network": ({"network_mode": "bridge"}, ["network_enabled"]),
    "privileged": ({"privileged": True}, ["privileged"]),
    "root": ({"user": "0"}, ["nonroot_uid_unconfirmed"]),
    "rootfs": ({"read_only": False}, ["writable_root"]),
    "added-capability": ({"cap_add": ["NET_ADMIN"]}, ["capabilities"]),
    "host-pid": ({"pid": "host"}, ["pidmode_host"]),
    "host-ipc": ({"ipc": "host"}, ["ipcmode_host"]),
}


# Rendered pre_start entries are complete container settings. The other two
# phases run inside the service and can override its user and privilege settings.
LIFECYCLE_CASES = {
    "init-clean": ({"pre_start": [dict(BASE, command=["true"])]}, []),
    "init-write": ({"pre_start": [dict(BASE, command=["true"], read_only=False)]},
                   ["pre_start[0].writable_root"]),
    "init-root": ({"pre_start": [dict(BASE, command=["true"], user="0:20")]},
                  ["pre_start[0].nonroot_uid_unconfirmed"]),
    "init-privileged": ({"pre_start": [dict(BASE, command=["true"], privileged=True)]},
                        ["pre_start[0].privileged"]),
    "inherit-user": ({"post_start": [{"command": ["true"]}]}, []),
    "override-user": ({"pre_stop": [{"command": ["true"], "user": "10002:20"}]}, []),
    "start-root": ({"post_start": [{"command": ["true"], "user": "root"}]},
                   ["post_start[0].nonroot_uid_unconfirmed"]),
    "start-privileged": ({"post_start": [{"command": ["true"]},
                                         {"command": ["true"], "privileged": True}]},
                         ["post_start[1].privileged"]),
    "stop-root": ({"pre_stop": [{"command": ["true"], "user": "0"}]},
                  ["pre_stop[0].nonroot_uid_unconfirmed"]),
    "stop-privileged": ({"pre_stop": [{"command": ["true"], "privileged": True}]},
                        ["pre_stop[0].privileged"]),
}


def fixture(cases=CASES):
    return {"services": {name: dict(BASE, **changes) for name, (changes, _) in cases.items()},
            "volumes": {"reference": {}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="validate and render via Docker Compose")
    parser.add_argument("--lifecycle", action="store_true",
                        help="test lifecycle hooks separately (rendering requires Compose 5.3+)")
    args = parser.parse_args()
    cases = LIFECYCLE_CASES if args.lifecycle else CASES
    document = fixture(cases)
    if args.render:
        command = ["docker", "compose", "-p", "sandbox-benchmark", "-f", "-", "config"]
        data = json.dumps(document).encode()
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(command + ["--quiet"], cwd=directory, input=data, check=True, timeout=30)
            document = json.loads(subprocess.check_output(
                command + ["--format", "json"], cwd=directory, input=data, timeout=30))
        print("Compose validation passed for the complete fixture.")
    results = review_document(document, compose=True)
    if set(document["services"]) != set(cases) or len(results) != len(cases):
        raise SystemExit("Unexpected service set")
    missed = false_alarms = incorrect = 0
    for name, result in zip(sorted(cases), results):
        expected = cases[name][1]
        findings = result["findings"]
        missed += int(bool(expected) and not findings)
        false_alarms += int(not expected and bool(findings))
        incorrect += int(findings != expected)
    print(json.dumps({"services": len(results), "flagged": sum(bool(r["findings"]) for r in results),
                      "missed": missed, "false_alarms": false_alarms, "mismatches": incorrect}))
    return int(incorrect > 0)


if __name__ == "__main__":
    raise SystemExit(main())
