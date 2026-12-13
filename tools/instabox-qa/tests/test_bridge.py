import importlib.util
from pathlib import Path
import subprocess
import unittest

P = Path(__file__).resolve().parents[1] / "scripts/bridge.py"
spec = importlib.util.spec_from_file_location("bridge", P)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)

class RequestTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(bridge.parse_request(b'{"schema":1,"id":"release-1","action":"sync_qa"}')["id"], "release-1")

    def test_reject_shell(self):
        for raw in [
            b'{"schema":1,"id":"a","action":"shell"}',
            b'{"schema":1,"id":"../a","action":"sync_qa"}',
            b'{"schema":1,"id":"a","action":"sync_qa","command":"ls"}',
            b'{"schema":1,"schema":1,"id":"a","action":"sync_qa"}',
            b'{"schema":true,"id":"a","action":"sync_qa"}',
            b'{"schema":1,"id":"a; ls","action":"sync_qa"}',
            b'[]', b'x'*4097]:
            with self.subTest(raw=raw[:100]), self.assertRaises(ValueError):
                bridge.parse_request(raw)

    def test_shell_syntax(self):
        for script in (bridge.REMOTE, bridge.QA, bridge.SYNC_PIPE, bridge.QA_PIPE):
            subprocess.run(["bash", "-n"], input=script.encode(), check=True)

if __name__ == "__main__":
    unittest.main()
