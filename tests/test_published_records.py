"""The arm records that the bench/ drivers write are published, and the config they run on holds the API key: no driver may
put a key, or a hash that depends on one, into a record.  bench/ab_model_run.sh has its own tests of this in
test_ab_model_run.py; here are the other drivers, and a check that no further script writes such a line."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "bench"
OLD = ("ab_versions.sh", "ab_v045.sh", "ab_v045b.sh")

CONFIG = {"args": ["--batch", "4"], "parallel": 4, "env": {"STRATA_IO_PREFETCH": "0"}}
KEYS = ({"api_key": "one"}, {"api_keys": {"two": {}}}, {"telemetry_read_key": "three"},
        {"env": {"STRATA_IO_PREFETCH": "0", "STRATA_API_KEY": "four"}}, {"client_secret": "five"},
        *({"env": {"STRATA_IO_PREFETCH": "0", name: "six"}} for name in ("A_KEYS", "HUB_TOKEN", "X_SECRET")))


def text(name: str) -> str:
    return (BENCH / name).read_text(encoding="utf-8")


def function(name: str, fn: str) -> str:
    return re.search(rf"^{fn}\(\) \{{\n.*?^\}}\n", text(name), re.M | re.S)[0]


def line(name: str, start: str) -> str:
    """The one line of the script that starts so, as it is."""
    found = [x for x in text(name).splitlines() if x.lstrip().startswith(start)]
    if len(found) != 1:
        raise AssertionError(f"{name}: {len(found)} lines start with {start!r}")
    return found[0]


def bash(script: str, *args: str) -> str:
    r = subprocess.run(["bash", "-c", "set -u\n" + script, "x", *args], capture_output=True, text=True, check=True)
    return r.stdout.rstrip("\n")


class ConfigLine(unittest.TestCase):
    def record(self, name: str, config: dict) -> str:
        """The config line as the script writes it, for this config."""
        path = Path(self.tmp) / "c.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        if name == "ab_engine.sh":
            return bash(function(name, "cfg_json") + "CFG=$1\n" + line(name, 'echo "config $CFG '), str(path))
        return bash(function(name, "cfg_sha") + line(name, 'echo "config $3 '), "tag", "arm", str(path))

    def test_no_key_changes_the_line_and_another_field_does(self):
        with tempfile.TemporaryDirectory() as self.tmp:
            for name in ("ab_engine.sh", *OLD):
                with self.subTest(name):
                    plain = self.record(name, CONFIG)
                    form = (r"^config \S+ sha256 without api_key [0-9a-f]{16}$" if name == "ab_engine.sh" else
                            r"^config \S+ sha256 [0-9a-f]{16} \(without its keys\)$")
                    self.assertRegex(plain, form)
                    for extra in KEYS:
                        self.assertEqual(self.record(name, dict(CONFIG, **extra)), plain, extra)
                    self.assertNotEqual(self.record(name, dict(CONFIG, parallel=2)), plain)
                    self.assertNotEqual(self.record(name, dict(CONFIG, env={"STRATA_IO_PREFETCH": "1"})), plain)


class EnvironmentLine(unittest.TestCase):
    def test_ab_engine_records_no_value_of_a_key(self):
        env = ["STRATA_IO_PREFETCH=0", "CUDA_VISIBLE_DEVICES=0,1", "STRATA_KEY=one", "STRATA_API_KEY=two",
               "STRATA_HUB_TOKEN=three", "STRATA_X_SECRET=four", "STRATA_API_KEYS=five", "HOME=/h"]
        source = line("ab_engine.sh", 'echo "engine env: ')
        self.assertEqual(source.count("/proc/$pid/environ"), 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "environ"
            path.write_bytes("\0".join(env).encode() + b"\0")
            out = bash(source.replace("/proc/$pid/environ", '"$1"'), str(path))
        self.assertTrue(out.startswith("engine env: CUDA_VISIBLE_DEVICES=0,1 "), out)
        self.assertIn(" STRATA_IO_PREFETCH=0 ", out)
        for value in ("one", "two", "three", "four", "five", "/h"):
            self.assertNotIn(value, out)
        self.assertEqual(out.count("=(not-recorded) "), 5)


class NoOtherWriter(unittest.TestCase):
    def test_these_are_the_scripts_that_write_a_config_hash_or_the_environment(self):
        def writers(start: str) -> list[str]:
            return sorted(p.name for p in BENCH.glob("*.sh")
                          if any(x.lstrip().startswith(start) for x in p.read_text(encoding="utf-8").splitlines()))

        # a new one of these belongs in this file's tests, once it leaves the keys out
        self.assertEqual(writers('echo "config '), sorted(["ab_engine.sh", "ab_model_run.sh", *OLD]))
        self.assertEqual(writers('echo "engine env'), ["ab_engine.sh", "ab_model_run.sh"])
        # and none hashes a config file as it is, which is where the key is
        raw = r"\b(sha256sum|sha1sum|md5sum|sha)\b[^|)\n]*(\$\{?(CFG|3)\b|strata-iq3_xxs\.json)"
        for p in BENCH.glob("*.sh"):
            self.assertNotRegex(p.read_text(encoding="utf-8"), raw, p.name)


class RunbookGuard(unittest.TestCase):
    def test_the_live_config_is_copied_into_the_repository_only_without_keys(self):
        runbook = (ROOT / "docs/runbooks/change-config.md").read_text(encoding="utf-8")
        found = [x.strip() for x in runbook.splitlines() if "do not copy" in x]
        self.assertEqual(len(found), 1)
        live = "~/dev/strata/terminal/strata-iq3_xxs.json &&"
        self.assertTrue(found[0].endswith(live), found[0])
        with tempfile.TemporaryDirectory() as tmp:
            def guard(config: dict) -> subprocess.CompletedProcess:
                path = Path(tmp) / "c.json"
                path.write_text(json.dumps(config), encoding="utf-8")
                return subprocess.run(["bash", "-c", found[0].replace(live, '"$1"'), "x", str(path)],
                                      capture_output=True, text=True)

            for allowed in (CONFIG, dict(CONFIG, api_key=""), dict(CONFIG, api_key=None)):
                self.assertEqual(guard(allowed).returncode, 0, allowed)
            for extra in (*KEYS, {"api_key": "VALUE-NOT-TO-PRINT"}):
                with self.subTest(extra=extra):
                    r = guard(dict(CONFIG, **extra))
                    self.assertEqual(r.returncode, 1, r.stderr)
                    self.assertIn("set: do not copy", r.stderr)
                    self.assertNotIn("VALUE-NOT-TO-PRINT", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
