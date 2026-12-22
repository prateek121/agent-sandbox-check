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
