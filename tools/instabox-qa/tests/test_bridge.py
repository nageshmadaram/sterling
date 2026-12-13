import importlib.util
from pathlib import Path
import subprocess
import os
import tempfile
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

    def test_replay_request(self):
        d = {"schema":1, "id":"replay-1", "action":"snapback_replay",
             "dataset_sha256":"a"*64}
        import json
        self.assertEqual(bridge.parse_request(json.dumps(d).encode()), d)
        for value in ("../file", "a"*63, None):
            with self.assertRaises(ValueError):
                bridge.parse_request(json.dumps(dict(d, dataset_sha256=value)).encode())
        self.assertEqual(bridge.parse_request(b'{"schema":1,"id":"smoke","action":"snapback_synthetic"}')["action"], "snapback_synthetic")

    def test_shell_syntax(self):
        for script in (bridge.REMOTE, bridge.QA, bridge.SYNC_PIPE, bridge.QA_PIPE):
            subprocess.run(["bash", "-n"], input=script.encode(), check=True)

class SourceTransferTests(unittest.TestCase):
    def test_exact_update_and_dirty_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "source"
            src.mkdir()
            home = root / "remote"
            home.mkdir()
            env = dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home/"state"))
            def git(path, *args, data=None):
                return subprocess.check_output(["git", "-C", str(path), *args],
                                               input=data, stderr=subprocess.DEVNULL, env=env)
            git(src, "init", "-q")
            git(src, "config", "user.name", "QA")
            git(src, "config", "user.email", "qa@example.invalid")
            def commit(value):
                (src/"file.txt").write_text(value)
                git(src, "add", "file.txt")
                git(src, "commit", "-qm", value)
                return git(src, "rev-parse", "HEAD").decode().strip()
            def transfer(sha):
                objects = git(src, "rev-list", "--objects", "--no-walk", sha)
                pack = git(src, "pack-objects", "--stdout", "--threads=1", "--window=0", data=objects)
                return subprocess.run(["bash", "-c", bridge.REMOTE, "--", sha],
                                      input=pack, capture_output=True, env=env, timeout=30)
            a = commit("first")
            z = transfer(a)
            self.assertEqual(z.returncode, 0, z.stderr.decode())
            remote = home/"sterling"
            self.assertEqual(git(remote, "rev-parse", "HEAD").decode().strip(), a)
            b = commit("second")
            z = transfer(b)
            self.assertEqual(z.returncode, 0, z.stderr.decode())
            self.assertEqual(git(remote, "rev-parse", "HEAD").decode().strip(), b)
            self.assertEqual((remote/"file.txt").read_text(), "second")
            (remote/"file.txt").write_text("uncommitted")
            c = commit("third")
            self.assertNotEqual(transfer(c).returncode, 0)
            self.assertEqual(git(remote, "rev-parse", "HEAD").decode().strip(), b)
            self.assertEqual((remote/"file.txt").read_text(), "uncommitted")

if __name__ == "__main__":
    unittest.main()
