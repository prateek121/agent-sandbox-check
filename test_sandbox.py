import json
import subprocess
import sys
import unittest
from pathlib import Path

from agent_sandbox_check import review


class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.container = json.loads(Path("example.json").read_text())[0]

    def test_bind(self):
        self.assertEqual(review(self.container), ["host_bind[0]"])

    def test_private_scratch(self):
        self.container["Mounts"] = [{"Type": "tmpfs", "RW": True}]
        self.assertEqual(review(self.container), [])

    def test_unsafe_settings(self):
        self.container["HostConfig"].update(Privileged=True, NetworkMode="bridge", CapAdd=["SYS_ADMIN"])
        self.container["Config"]["User"] = "0:1000"
        self.assertEqual(review(self.container), ["privileged", "network_enabled", "nonroot_uid_unconfirmed",
                                                  "capabilities", "host_bind[0]"])

    def test_missing_configuration(self):
        with self.assertRaises(KeyError):
            review({})

    def test_stdin_matches_file_without_exposing_environment(self):
        command = [sys.executable, "agent_sandbox_check.py"]
        baseline = subprocess.run(command + ["example.json"], capture_output=True)
        self.container["Config"]["Env"] = ["TOKEN=synthetic-marker"]
        for status in (1, 0):
            result = subprocess.run(command + ["-"], capture_output=True,
                                    input=json.dumps([self.container]).encode())
            self.assertEqual(result.returncode, status)
            self.assertEqual(result.stderr, b"")
            self.assertNotIn(b"synthetic-marker", result.stdout)
            if status == 1:
                self.assertEqual(baseline.returncode, 1)
                self.assertEqual(result.stdout, baseline.stdout)
            else:
                self.assertEqual(json.loads(result.stdout), [{"index": 0, "findings": []}])
            self.container["Mounts"] = []

    def test_invalid_stdin(self):
        for data in (b"", b"[]", b'["synthetic-marker"', b"\xff"):
            result = subprocess.run([sys.executable, "agent_sandbox_check.py", "-"],
                                    capture_output=True, input=data)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"synthetic-marker", result.stderr)
