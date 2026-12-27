"""bench/ab_model_run.sh against stubs of the service, the journal, sudo and the GPUs (tests/ab_model_run_stubs.sh, run
by tests/harness_run.py).  It changes no file outside its temporary directory, but while it runs its fake engine
makes strata-preflight.sh refuse to start strata-q3, so it does not run beside an experiment, a scheduled restore or
the service.  CI runs it (scripts/test.sh --repo-only --harnesses); on this machine it runs only with scripts/test.sh
--harnesses, and only while strata-q3 is stopped (tests/harness_run.py: gate, not_now)."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_run  # noqa: E402

TIMEOUT = 600
# every check of the harness, in order: a check that stops running, or a new one not listed here, fails the test
EXPECTED = [
    'clean run exits 0',
    'arm record: service ready for 1 s',
    'arm record: deployment code sha256 [0-9a-f]{16} ',
    'arm record: perf set sha256 [0-9a-f]{16} ',
    'arm record: profile.conf: --profile deployed --model iq3_xxs',
    "arm record: without the model's fields [0-9a-f]{16}",
    'arm record: serve_load nonce ab-0004',
    'arm record: engine env: CUDA_VISIBLE_DEVICES=0,1,2,3 STRATA_RESIDENT_HEADROOM_GIB=6 $',
    'arm record: tracked files changed: config/profile.conf',
    'arm record: metrics requests before the run: 142',
    'arm record: host units: ok',
    'arm record: load: strata generate: expert cache 6656 slots',
    'arm record: load: strata serve: layer split: 100% of the experts resident',
    'arm record: load: strata generate: session is up',
    'arm record: ^set: bench/run_profile.sh$',
    'arm record: ^conversation cache before the run: parked 2 bytes 1048576$',
    'arm record: load: FileExpertSource: mapped pinned cache complement ready: resident 1.12 GiB, pinned 1.12 GiB',
    'arm record: load: strata generate: resident RAM mode: 1.12 GiB of experts in RAM',
    'placement stops at the first request',
    'run_profile.sh got the nonce',
    'after record: run_profile exit 0  interrupted no',
    'after record: same engine as before: yes',
    'after record: idle at the end: yes',
    'after record: metrics requests during the run: 98',
    'after record: engine log lines during the run: 1',
    'after record: journal: system; lines during the run: 1',
    'after record: journal done lines during the run: 98 \\(length,cancel=False 44, stop,cancel=False 54\\)',
    'after record: kernel lines during the run: 1',
    'after record: ^concurrent read lines during the run: 2, with slots decoding: 1$',
    'after record: ^concurrent read off beside: no such line$',
    'journal: the slot leak kept, the slot wait left out',
    'kernel: the Xid kept',
    'every host name redacted, in any case, the short netbird label too',
    'redacted as <host>',
    'a results commit leaves the code hash',
    'a model switch in profile.conf leaves the code hash',
    'the switched profile.conf is recorded',
    'a code change changes the code hash',
    "the model's fields are left out of the config hash",
    'another server setting changes the model-free config hash',
    "refuses: is younger than the service's ready time",
    'refuses: became ready 120 s ago',
    'refuses: the service is not idle',
    'refuses: the service is not idle',
    'refuses: t-leftover-perf.log exists',
    'refuses: is in results/stress.jsonl',
    'refuses: the host units are not as config/host-units.conf sets them',
    'refuses: the ZFS ARC cap is 8589934592',
    'refuses: STRATA_RESIDENT_HEADROOM_GIB 8 and',
    'refuses: conversation-cache-min-free-mib 8192,',
    'refuses: cannot mark the journal',
    'refuses: usage: bench/ab_model_run.sh',
    'a 99th request is counted',
    'a request in flight at the end is recorded',
    'an interrupt exits 130',
    "the perf set's processes are gone",
    'the after record says interrupted',
    'an early interrupt exits 130',
    'an early interrupt leaves nothing running',
    'an early interrupt writes the after record',
    'a robustness run exits 0',
    'arm record: set: bench/run_robustness.sh',
    'after record: run_robustness exit 0',
    'the Tracebacks are counted in the robustness log',
    'run_robustness.sh got the tag',
    'the perf set did not run',
    'an engine started again during the run is not the same',
    'an engine that keeps the concurrent read off: no reads, and its reason',
    "no command line of the wrapper holds the preflight's text",
]


class Wrapper(unittest.TestCase):
    def test_against_stubs(self):
        harness_run.gate(self, ("gcc", "git", "setsid", "pgrep", "curl"))
        result = harness_run.run(ROOT / "tests" / "ab_model_run_stubs.sh", ROOT, TIMEOUT)
        harness_run.check(self, result, EXPECTED, TIMEOUT)


class PublishedRecord(unittest.TestCase):
    """The arm record is published and the live config holds the API key, so nothing in the record may depend on one."""

    SCRIPT = (ROOT / "bench" / "ab_model_run.sh").read_text(encoding="utf-8")

    def function(self, name: str) -> str:
        return re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", self.SCRIPT, re.M | re.S)[0]

    def run_function(self, name: str, *args: str) -> str:
        r = subprocess.run(["bash", "-c", "set -u\n" + self.function(name) + name + ' "$@"', "x", *args],
                           capture_output=True, text=True, check=True)
        return r.stdout.rstrip("\n")

    def test_no_key_of_the_config_changes_a_hash_and_every_other_field_does(self):
        base = {"args": ["--pack", "/p", "--layer-split", "1,2,3", "--batch-mtp"], "model_name": "m", "parallel": 4,
                "tokenizer": "/t", "layer_split": [1, 2, 3], "env": {"STRATA_IO_PREFETCH": "0"}}
        keys = [{"api_key": "one"}, {"api_keys": {"two": {}}}, {"telemetry_read_key": "three"},
                {"env": {"STRATA_IO_PREFETCH": "0", "STRATA_API_KEY": "four"}}, {"client_secret": "five"}]
        keys += [{"env": {"STRATA_IO_PREFETCH": "0", name: "six"}} for name in ("A_KEYS", "HUB_TOKEN", "X_SECRET")]
        other_model = dict(base, model_name="n", tokenizer="/u", layer_split=[2, 3, 4],
                           args=["--pack", "/q", "--layer-split", "2,3,4", "--batch-mtp"])
        with tempfile.TemporaryDirectory() as tmp:
            def sha(config: dict, what: str) -> str:
                path = Path(tmp) / "c.json"
                path.write_text(json.dumps(config), encoding="utf-8")
                out = self.run_function("cfg_sha", str(path), what)
                self.assertRegex(out, r"^[0-9a-f]{16}$")
                return out

            for what in ("whole", "model-free"):
                for extra in keys:
                    with self.subTest(what, extra=extra):
                        self.assertEqual(sha(dict(base, **extra), what), sha(base, what))
                self.assertNotEqual(sha(dict(base, parallel=2), what), sha(base, what))
                self.assertNotEqual(sha(dict(base, env={"STRATA_IO_PREFETCH": "1"}), what), sha(base, what))
            self.assertNotEqual(sha(other_model, "whole"), sha(base, "whole"))
            self.assertEqual(sha(other_model, "model-free"), sha(base, "model-free"))
            path = Path(tmp) / "c.json"
            self.assertEqual(self.run_function("cfg_sha", str(path), "modelfree"), "unknown")

    def test_the_record_takes_its_hashes_and_the_environment_from_these_functions(self):
        # every line that names the config: its path, and the record's line.  A new use belongs here, once it is known not
        # to put the config or a hash of its key into the record.
        self.assertEqual([x for x in self.SCRIPT.splitlines() if "CFG" in x], [
            "CFG=$STRATA/strata-iq3_xxs.json",
            '  echo "config $CFG sha256 $(cfg_sha "$CFG" whole)  without the model\'s fields $(cfg_sha "$CFG" model-free)"'])
        self.assertIn('\n  echo "engine env: $(engine_env /proc/$pid/environ)"\n', self.SCRIPT)
        # the engine's environment is read twice: the record's line and the headroom check, which prints one number of it
        self.assertEqual(self.SCRIPT.count("/environ"), 2)

    def test_the_environment_line_has_no_value_of_a_key(self):
        env = ["STRATA_IO_PREFETCH=0", "CUDA_VISIBLE_DEVICES=0,1", "STRATA_API_KEY=one", "STRATA_OWNER_ATTEST_KEY=two",
               "STRATA_HUB_TOKEN=three", "STRATA_X_SECRET=four", "HOME=/h", "OTHER_KEY=five", "STRATA_API_KEYS=six"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "environ"
            path.write_bytes("\0".join(env).encode() + b"\0")
            line = self.run_function("engine_env", str(path))
        self.assertIn("CUDA_VISIBLE_DEVICES=0,1 ", line)
        self.assertIn("STRATA_IO_PREFETCH=0", line)
        for value in ("one", "two", "three", "four", "five", "six", "/h"):
            self.assertNotIn(value, line)
        self.assertEqual(line.count("=(not-recorded)"), 5)


if __name__ == "__main__":
    unittest.main()
