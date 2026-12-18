import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


@unittest.skipUnless(shutil.which("jq"), "optional jq example")
class InspectFieldsTests(unittest.TestCase):
    def test_filtered_evidence(self):
        bind = json.loads(Path("example.json").read_text())[0]
        bind["Config"].update(Env=["MARK_ENV"], Cmd=["MARK_CMD"])
        bind["HostConfig"]["Binds"] = ["MARK_BIND"]
        bind["Mounts"][0]["Source"] = "MARK_SOURCE"
        clean = dict(bind, Mounts=[])
        cases = [([bind, clean], 1), ([clean], 0), ([], 2)]
        for key in clean["HostConfig"]:
            incomplete = copy.deepcopy(clean)
            del incomplete["HostConfig"][key]
            cases.append(([incomplete], 0 if key == "Binds" else 2))

        def check(data):
            result = subprocess.run([sys.executable, "agent_sandbox_check.py", "-"],
                                    input=data, capture_output=True)
            return result.returncode, result.stdout

        for index, (containers, expected) in enumerate(cases):
            with self.subTest(case=index):
                raw = json.dumps(containers).encode()
                filtered = subprocess.check_output(["jq", "-f", "inspect-fields.jq"], input=raw)
                self.assertNotIn(b"MARK_", filtered)
                baseline = check(raw)
                self.assertEqual(baseline[0], expected)
                self.assertEqual(check(filtered), baseline)

    def test_invalid_array_shapes(self):
        for raw in (b"{}", b'[{"Config":{},"HostConfig":{},"Mounts":{}}]'):
            result = subprocess.run(["jq", "-f", "inspect-fields.jq"], input=raw,
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
