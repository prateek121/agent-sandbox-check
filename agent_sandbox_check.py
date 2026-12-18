"""Review a Docker container inspect export against an offline agent policy."""
import argparse
import json
import sys
from pathlib import Path


def review(container):
    host = container["HostConfig"]
    user = container["Config"]["User"]
    mounts = container["Mounts"]
    if not isinstance(user, str) or not isinstance(mounts, list):
        raise ValueError
    for key in ("CapAdd", "CapDrop"):
        caps = host[key]
        if caps is not None and (not isinstance(caps, list) or not all(isinstance(c, str) for c in caps)):
            raise ValueError
    findings = []
    if host["Privileged"] is not False:
        findings.append("privileged")
    if host["ReadonlyRootfs"] is not True:
        findings.append("writable_root")
    if host["NetworkMode"] != "none":
        findings.append("network_enabled")
    uid = user.split(":")[0]
    if not uid.isascii() or not uid.isdecimal() or not uid.strip("0"):
        findings.append("nonroot_uid_unconfirmed")
    if host["CapAdd"] or "ALL" not in (host["CapDrop"] or []):
        findings.append("capabilities")
    for key in ("PidMode", "IpcMode"):
        if host[key] == "host":
            findings.append(key.lower() + "_host")
    for index, mount in enumerate(mounts):
        if not isinstance(mount["Type"], str) or not mount["Type"]:
            raise ValueError
        if mount["Type"] == "bind":
            findings.append(f"host_bind[{index}]")
        elif mount["Type"] != "tmpfs" and mount["RW"] is not False:
            findings.append(f"writable_mount[{index}]")
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inspect", help="Docker inspect JSON file or - for standard input")
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read() if args.inspect == "-" else Path(args.inspect).read_bytes()
        containers = json.loads(data)
        if not isinstance(containers, list) or not containers:
            raise ValueError
        results = [{"index": i, "findings": review(c)} for i, c in enumerate(containers)]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        parser.error("Expected a nonempty Docker container inspect JSON array")
    print(json.dumps(results, indent=2))
    return int(any(row["findings"] for row in results))


if __name__ == "__main__":
    sys.exit(main())
