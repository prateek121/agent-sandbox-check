import json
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
