"""bench/make_engine_configs.py on a temporary tree: the copy's mode, the engine directory, the slot count, refusals."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import make_engine_configs as M  # noqa: E402


class Configs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.tree = d / "tree"
        for engine in ("engine-cuda12", "engine-cuda12-o"):
            (self.tree / engine).mkdir(parents=True)
            (self.tree / engine / "strata").write_text("")
        self.deployed = d / "deployed.json"
        self.deployed.write_text(json.dumps({"exe": "/x/strata", "cwd": "/x", "log": "/x/log", "parallel": 4,
                                             "api_key": "secret-1", "env": {"A": "1"}, "args": ["--batch-groups", "auto"]}))
        self.old = M.DEPLOYED
        M.DEPLOYED = self.deployed

    def tearDown(self):
        M.DEPLOYED = self.old
        self.tmp.cleanup()

    def run_main(self, *specs):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            M.main([str(self.tree), *specs])
        return buf.getvalue()

    def test_a_copy_is_owner_only_and_names_no_key(self):
        out = self.run_main("cfg-a:B=2")
        p = self.tree / "cfg-a.json"
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        c = json.loads(p.read_text())
        self.assertEqual((c["exe"], c["env"], c["api_key"], c["parallel"]),
                         (str(self.tree / "engine-cuda12/strata"), {"A": "1", "B": "2"}, "secret-1", 4))
        self.assertNotIn("secret-1", out)

    def test_a_second_build_and_a_slot_count(self):
        self.run_main("cfg-o@engine-cuda12-o+parallel=8:")
        c = json.loads((self.tree / "cfg-o.json").read_text())
        self.assertEqual((c["exe"], c["parallel"]), (str(self.tree / "engine-cuda12-o/strata"), 8))

    def test_an_existing_file_becomes_owner_only(self):
        p = self.tree / "cfg-a.json"
        p.write_text("{}")
        os.chmod(p, 0o644)
        self.run_main("cfg-a:")
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)

    def test_refusals(self):
        for spec in ("../out:", "cfg-a+parallel=9:", "cfg-a+model=x:", "cfg-a@engine-cuda12-none:", "cfg-a@other:"):
            with self.subTest(spec=spec), self.assertRaises(SystemExit):
                self.run_main(spec)
        self.assertFalse((self.tree.parent / "out.json").exists())

    def test_a_link_in_the_tree_is_not_followed(self):
        target = self.tree.parent / "elsewhere.json"
        target.write_text("{}")
        (self.tree / "cfg-l.json").symlink_to(target)
        with self.assertRaises(OSError):
            self.run_main("cfg-l:")
        self.assertEqual(target.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
