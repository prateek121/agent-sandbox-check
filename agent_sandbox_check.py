"""Review Docker inspect or rendered Compose JSON against an offline agent policy."""
import argparse
import json
import sys
from pathlib import Path


def _numeric_nonroot(user):
    uid = user.partition(":")[0]
    return uid.isascii() and uid.isdecimal() and bool(uid.strip("0"))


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
    if not _numeric_nonroot(user):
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


def _review_container(service):
    """Apply the policy to a rendered service or an expanded init container."""
    if not isinstance(service, dict):
        raise ValueError
    for key in ("privileged", "read_only", "use_api_socket"):
        if key in service and not isinstance(service[key], bool):
            raise ValueError
    for key in ("network_mode", "pid", "ipc", "user"):
        if key in service and not isinstance(service[key], str):
            raise ValueError
    if "network_mode" in service and "networks" in service:
        raise ValueError

    volumes = service.get("volumes", [])
    if not isinstance(volumes, list):
        raise ValueError
    mounts = []
    for volume in volumes:
        if not isinstance(volume, dict) or volume.get("type") not in ("bind", "volume", "tmpfs"):
            raise ValueError
        read_only = volume.get("read_only", False)
        if not isinstance(read_only, bool):
            raise ValueError
        mounts.append({"Type": volume["type"], "RW": not read_only})

    findings = review({
        "Config": {"User": service.get("user", "")},
        "HostConfig": {
            "Privileged": service.get("privileged", False),
            "ReadonlyRootfs": service.get("read_only", False),
            "NetworkMode": service.get("network_mode", "default"),
            "CapAdd": service.get("cap_add"),
            "CapDrop": service.get("cap_drop"),
            "PidMode": service.get("pid", ""),
            "IpcMode": service.get("ipc", ""),
        },
        "Mounts": mounts,
    })
    # These may introduce mounts or host access outside the declared volumes.
    for field in ("configs", "secrets", "volumes_from", "use_api_socket", "devices"):
        if service.get(field):
            findings.append("review_" + field)
    return findings


_PHASES = ("pre_start", "post_start", "pre_stop")


def _review_hook(hook):
    """Check overrides inside the main container. The service covers inherited settings."""
    command = hook["command"]
    if isinstance(command, list):
        if not command or not all(isinstance(arg, str) for arg in command) or not command[0].strip():
            raise ValueError
    elif not isinstance(command, str) or not command.strip():
        raise ValueError
    if not isinstance(hook.get("privileged", False), bool):
        raise ValueError
    if "user" in hook and not isinstance(hook["user"], str):
        raise ValueError
    findings = []
    if hook.get("privileged"):
        findings.append("privileged")
    if "user" in hook and not _numeric_nonroot(hook["user"]):
        findings.append("nonroot_uid_unconfirmed")
    return findings


def _review_service(service):
    findings = _review_container(service)
    for phase in _PHASES:
        steps = service.get(phase, [])
        if not isinstance(steps, list):
            raise ValueError
        for index, step in enumerate(steps):
            if not isinstance(step, dict) or any(key in step for key in _PHASES):
                raise ValueError
            # Compose resolves pre_start inheritance when it renders the model.
            codes = _review_container(step) if phase == "pre_start" else _review_hook(step)
            findings.extend(f"{phase}[{index}].{code}" for code in codes)
    return findings


def review_document(document, *, compose=False):
    """Return indexed findings without copying identifiers or environment values."""
    if compose:
        if not isinstance(document, dict):
            raise ValueError
        services = document.get("services")
        if not isinstance(services, dict) or not services:
            raise ValueError
        return [{"index": i, "findings": _review_service(services[name])}
                for i, name in enumerate(sorted(services))]
    if not isinstance(document, list) or not document:
        raise ValueError
    return [{"index": i, "findings": review(c)} for i, c in enumerate(document)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Docker inspect JSON file or - for standard input")
    parser.add_argument("--compose", action="store_true",
                        help="review docker compose config --format json instead")
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        results = review_document(json.loads(data), compose=args.compose)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        if args.compose:
            parser.error("Expected supported docker compose config --format json output")
        parser.error("Expected a nonempty Docker container inspect JSON array")
    print(json.dumps(results, indent=2))
    return int(any(row["findings"] for row in results))


if __name__ == "__main__":
    sys.exit(main())
