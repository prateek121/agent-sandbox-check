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


def fixture():
    return {"services": {name: dict(BASE, **changes) for name, (changes, _) in CASES.items()},
            "volumes": {"reference": {}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="validate and render via Docker Compose")
    args = parser.parse_args()
    document = fixture()
    if args.render:
        command = ["docker", "compose", "-p", "sandbox-benchmark", "-f", "-", "config"]
        data = json.dumps(document).encode()
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(command + ["--quiet"], cwd=directory, input=data, check=True, timeout=30)
            document = json.loads(subprocess.check_output(
                command + ["--format", "json"], cwd=directory, input=data, timeout=30))
        print("Compose validation passed for the complete fixture.")
    results = review_document(document, compose=True)
    if set(document["services"]) != set(CASES) or len(results) != len(CASES):
        raise SystemExit("Unexpected service set")
    missed = false_alarms = incorrect = 0
    for name, result in zip(sorted(CASES), results):
        expected = CASES[name][1]
        findings = result["findings"]
        missed += int(bool(expected) and not findings)
        false_alarms += int(not expected and bool(findings))
        incorrect += int(findings != expected)
    print(json.dumps({"services": len(results), "flagged": sum(bool(r["findings"]) for r in results),
                      "missed": missed, "false_alarms": false_alarms, "mismatches": incorrect}))
    return int(incorrect > 0)


if __name__ == "__main__":
    raise SystemExit(main())
