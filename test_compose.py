import json
import subprocess
import sys
import unittest

from agent_sandbox_check import review_document
from benchmark import BASE


class ComposeTests(unittest.TestCase):
    def check_service(self, **updates):
        return review_document({"services": {"worker": dict(BASE, **updates)}},
                               compose=True)[0]["findings"]

    def cli(self, document):
        return subprocess.run([sys.executable, "agent_sandbox_check.py", "--compose", "-"],
                              input=json.dumps(document).encode(), capture_output=True, timeout=10)

    def test_indices_and_privacy(self):
        clean = dict(BASE, environment={"TOKEN": "private-env"}, command=["private-command"])
        risk = dict(BASE, volumes=[{"type": "tmpfs", "target": "/tmp"},
                                  {"type": "bind", "source": "/private-host", "target": "/data"}])
        result = self.cli({"services": {"private-z": clean, "private-a": risk}})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout),
                         [{"index": 0, "findings": ["host_bind[1]"]}, {"index": 1, "findings": []}])
        self.assertNotIn(b"private", result.stdout + result.stderr)
        self.assertEqual(self.cli({"services": {"worker": clean}}).returncode, 0)

    def test_image_defaults_require_review(self):
        result = self.cli({"services": {"worker": {"image": "example.invalid/worker"}}})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)[0]["findings"],
                         ["writable_root", "network_enabled", "nonroot_uid_unconfirmed", "capabilities"])

    def test_indirect_access_is_visible(self):
        self.assertEqual(self.check_service(configs=[{"source": "config"}], secrets=[{"source": "key"}],
                                            volumes_from=["data"], devices=[{}], use_api_socket=True),
                         ["review_configs", "review_secrets", "review_volumes_from",
                          "review_use_api_socket", "review_devices"])

    def test_lifecycle_privilege_and_uid_overrides(self):
        for phase in ("post_start", "pre_stop"):
            with self.subTest(phase=phase):
                steps = [{"command": ["true"]},
                         {"command": ["true"], "user": "10001:20", "privileged": False}]
                self.assertEqual(self.check_service(**{phase: steps}), [])
                steps.append({"command": ["true"], "user": "0:20", "privileged": True})
                steps.append({"command": ["true"], "user": "named"})
                self.assertEqual(self.check_service(**{phase: steps}), [
                    phase + "[2].privileged", phase + "[2].nonroot_uid_unconfirmed",
                    phase + "[3].nonroot_uid_unconfirmed"])

    def test_rendered_init_containers_follow_service_policy(self):
        init = dict(BASE, read_only=False, volumes=[
            {"type": "bind", "target": "/input", "read_only": True}])
        self.assertEqual(self.check_service(pre_start=[dict(BASE), init],
                                            pre_stop=[{"command": ["true"], "user": "root"}]),
                         ["pre_start[1].writable_root", "pre_start[1].host_bind[0]",
                          "pre_stop[0].nonroot_uid_unconfirmed"])

    def test_init_mount_permissions_are_independent_of_service_mount(self):
        volume = {"type": "volume", "source": "private-data", "target": "/private"}
        readonly = dict(volume, read_only=True)
        # Compose can omit read_only on a read-write mount.
        for mount in (volume, dict(volume, read_only=False), readonly):
            with self.subTest(mount=mount):
                step = dict(BASE, command=["true"], volumes=[mount])
                service = dict(BASE, volumes=[readonly], pre_start=[step])
                result = self.cli({"services": {"private-worker": service}})
                expected = [] if mount == readonly else ["pre_start[0].writable_mount[0]"]
                self.assertEqual(result.returncode, int(bool(expected)))
                self.assertEqual(json.loads(result.stdout), [{"index": 0, "findings": expected}])
                self.assertNotIn(b"private", result.stdout + result.stderr)

    def test_commands_and_hook_users_stay_private(self):
        hook = {"command": ["private-command"], "user": "private-user",
                "environment": {"TOKEN": "private-value"}}
        doc = {"services": {"private-service": dict(BASE, post_start=[hook])}}
        result = self.cli(doc)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout), [
            {"index": 0, "findings": ["post_start[0].nonroot_uid_unconfirmed"]}])
        self.assertNotIn(b"private", result.stdout + result.stderr)

    def test_invalid_lifecycle_inputs_fail_without_partial_results(self):
        for update in ({"pre_start": {}}, {"pre_start": [None]},
                       {"pre_start": [dict(BASE, pre_start=[dict(BASE)])]},
                       {"pre_start": [dict(BASE, privileged="false")]},
                       {"post_start": "private"}, {"pre_stop": [{}]},
                       {"post_start": [{"command": ["true"], "user": 0}]},
                       {"pre_stop": [{"command": ["true"], "privileged": "false"}]},
                       {"post_start": [{"command": ["private", 1]}]}):
            with self.subTest(update=update):
                result = self.cli({"services": {"a": BASE, "private": dict(BASE, **update)}})
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"private", result.stderr)

    def test_reject_unsupported_inputs_privately(self):
        cases = [[], {}, {"services": {}}, {"services": {"private": None}}]
        for updates in ({"volumes": ["private:/data"]}, {"volumes": [{"type": "private"}]},
                        {"volumes": [{"type": "volume", "read_only": "true"}]},
                        {"cap_drop": "ALL"}, {"privileged": "false"}, {"ipc": []},
                        {"networks": {"default": None}}):
            cases.append({"services": {"private": dict(BASE, **updates)}})
        for doc in cases:
            with self.subTest(doc=doc):
                result = self.cli(doc)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"private", result.stderr)

    def test_benchmark(self):
        data = subprocess.check_output([sys.executable, "benchmark.py"], timeout=10)
        self.assertEqual(json.loads(data), {"services": 12, "flagged": 9, "missed": 0,
                                           "false_alarms": 0, "mismatches": 0})

    def test_lifecycle_benchmark(self):
        data = subprocess.check_output([sys.executable, "benchmark.py", "--lifecycle"], timeout=10)
        self.assertEqual(json.loads(data), {"services": 10, "flagged": 7, "missed": 0,
                                           "false_alarms": 0, "mismatches": 0})
