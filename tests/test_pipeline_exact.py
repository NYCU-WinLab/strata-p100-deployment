"""bench/pipeline_exact.py: what its verdict passes and fails, on made-up records."""
import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import pipeline_exact as E  # noqa: E402

REQUESTS = [("a", {}), ("penalty-p", {}), ("n", {"stop": ["x"]})]
RUNS = [r for r in E.RUNS if r[0] in E.EXACT_RUNS]


def records():
    out = {}
    for name, _ in REQUESTS:
        for run, switch in RUNS:
            piped = "pw=2" in switch
            out[name, run] = {"content": "hello", "reasoning": None, "tools": [], "finish": "stop",
                              "completion_tokens": 2, "cached": 0, "ids": [5, 6], "bad": [],
                              "serial_why": [], "pipe": [[3, 2, 1, 1]] if piped and name != "penalty-p" else [],
                              "switch": [("2" if piped else "0", "0.000" if "theta=0" in switch else "0.200",
                                          "3" if "force_miss=3" in switch else "0")]}
    return out


class VerdictTests(unittest.TestCase):
    def verdict(self, change=lambda r: None, starts=1, runs=RUNS, requests=REQUESTS, need=(), forbid=()):
        r = records()
        change(r)
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "engine.log"
            log.write_text("engine started: x\n" * starts)
            with contextlib.redirect_stdout(io.StringIO()):
                return E.verdict(requests, runs, r, [], log, None, need, forbid)

    def counted(self, field, runs, request=None):
        def change(r):
            for (name, run), rec in r.items():
                rec.update(cpu_experts=0, swapped=0)
                if run in runs and request in (None, name):
                    rec[field] = 2

        return change

    def test_need(self):
        for k, field in E.COUNTS.items():
            with self.subTest(k):
                self.assertEqual(self.verdict(self.counted(field, ("piped",)), need=[k]), 0)
                self.assertEqual(self.verdict(self.counted(field, ("serial-1", "serial-2")), need=[k]), 1)
                self.assertEqual(self.verdict(self.counted(field, ("piped",), "penalty-p"), need=[k]), 1)

    def test_forbid(self):
        for k, field in E.COUNTS.items():
            other = next(x for x in E.COUNTS if x != k)
            with self.subTest(k):
                self.assertEqual(self.verdict(self.counted(field, ("serial-2",)), forbid=[k]), 1)
                self.assertEqual(self.verdict(self.counted(field, ("serial-2",)), forbid=[other]), 0)

    def test_a_run_without_a_count_fails(self):
        for how in ("need", "forbid"):
            for value in ("absent", None):
                def change(r, value=value):
                    self.counted("cpu_experts", ("piped",) if how == "need" else ())(r)
                    if value is None:
                        r["a", "forced"]["cpu_experts"] = None
                    else:
                        del r["a", "forced"]["cpu_experts"]

                with self.subTest(how=how, value=value):
                    self.assertEqual(self.verdict(change, **{how: ["cpu"]}), 1)

    def test_a_count_that_was_not_read_is_not_shown_as_zero(self):
        r = records()
        with tempfile.TemporaryDirectory() as d:
            log, summary = Path(d) / "engine.log", Path(d) / "summary.json"
            log.write_text("engine started: x\n")
            with contextlib.redirect_stdout(io.StringIO()):
                E.verdict(REQUESTS, RUNS, r, [], log, summary)
            self.assertEqual(json.loads(summary.read_text())["reached_in_pipelined_runs"], {"cpu": None, "swaps": None})

    def test_an_unknown_count_fails(self):
        self.assertEqual(self.verdict(self.counted("cpu_experts", ()), forbid=["cpus"]), 1)

    def test_the_counts_of_a_request_are_read(self):
        lines = ["strata serve: decode expert cache hit rate: 99.9% (6339 hits / 6346 lookups); 331 more read by the "
                 "GPU over PCIe or from another GPU (5.0% of all 6677 routed)",
                 "strata serve: resident RAM: 6.31 GiB of experts in RAM, 608 exchanged with the VRAM tier, 0 blob "
                 "reads from the file"]
        self.assertEqual(E.counts(lines, 481), (7, 127, 608))
        self.assertEqual(E.counts(lines, None), (7, None, 608))
        self.assertEqual(E.counts(["strata pipeline: 1 windows"], 481), (None, None, None))

    def test_by_run_passes_over_all_requests_once_per_run(self):
        reqs, runs = ["a", "b"], ["x", "y"]
        self.assertEqual([(q, r) for _, q, r in E.order(reqs, runs, False)], [("a", "x"), ("a", "y"), ("b", "x"), ("b", "y")])
        self.assertEqual([(q, r) for _, q, r in E.order(reqs, runs, True)], [("a", "x"), ("b", "x"), ("a", "y"), ("b", "y")])
        self.assertEqual([n for n, _, _ in E.order(reqs, runs, True)], [0, 1, 0, 1])

    def test_same_answers_pass(self):
        self.assertEqual(self.verdict(), 0)

    def test_each_difference_fails(self):
        def of(name, run, field, value):
            return lambda r: r[name, run].__setitem__(field, value)

        def no_rollback(r):
            for rec in r.values():
                if rec["pipe"]:
                    rec["pipe"] = [[3, 2, 2, 0]]

        cases = {"another token": of("a", "piped", "ids", [5, 7]),
                 "a token missing": of("a", "eager", "ids", [5]),
                 "an id past the answer": of("a", "eager", "ids", [5, 6, 7]),
                 "another text": of("a", "eager", "content", "hellO"),
                 "a stop request's text": of("n", "forced", "content", "hellO"),
                 "serial runs differ": of("a", "serial-2", "content", "x"),
                 "no pipelined window": of("a", "piped", "pipe", []),
                 "a window in a serial run": of("a", "serial-1", "pipe", [[1, 0, 0, 0]]),
                 "a window with a penalty": of("penalty-p", "piped", "pipe", [[1, 0, 0, 0]]),
                 "a reused prompt": of("a", "piped", "cached", 5),
                 "an error line": of("a", "piped", "bad", ["CUDA error"]),
                 "the switch did not apply": of("a", "piped", "switch", [("0", "0.200", "0")]),
                 "no forced misses": of("a", "forced", "switch", [("2", "0.200", "0")]),
                 "not eager": of("a", "eager", "switch", [("2", "0.200", "0")]),
                 "a missing run": lambda r: r.pop(("a", "forced")),
                 "nothing rolled back": no_rollback}
        for label, change in cases.items():
            with self.subTest(label):
                self.assertEqual(self.verdict(change), 1)

    def test_ids_past_the_answer_of_a_stop_request_are_not_compared(self):
        def longer(r):
            r["n", "piped"]["ids"] = [5, 6, 7]

        self.assertEqual(self.verdict(longer), 0)

    def test_the_same_ids_missing_from_every_run_fail(self):
        for name, ids in (("a", [5]), ("n", [])):
            with self.subTest(name):
                def short(r, name=name, ids=ids):
                    for run, _ in RUNS:
                        r[name, run]["ids"] = ids

                self.assertEqual(self.verdict(short), 1)

    def test_nothing_compared_fails(self):
        for only in ("piped-2", "serial-1"):
            with self.subTest(only):
                runs = [r for r in E.RUNS if r[0] == only]

                def keep(r, only=only):
                    for key in [k for k in r if k[1] != only]:
                        del r[key]
                    if only == "piped-2":
                        for name, _ in REQUESTS:
                            r[name, only] = records()[name, "piped"]

                self.assertEqual(self.verdict(keep, runs=runs), 1)

    def test_only_penalty_requests_fail(self):
        kept = [x for x in REQUESTS if x[0] == "penalty-p"]

        def keep(r):
            for key in [k for k in r if k[0] != "penalty-p"]:
                del r[key]

        two = [r for r in E.RUNS if r[0] in ("serial-1", "piped")]   # no forced run: only the missing window fails
        self.assertEqual(self.verdict(keep, runs=two, requests=kept), 1)

    def test_an_answer_of_no_tokens_fails(self):
        def empty(r):
            for run, _ in RUNS:
                r["a", run].update(completion_tokens=0, ids=[])

        self.assertEqual(self.verdict(empty), 1)

    def test_a_restarted_engine_fails(self):
        self.assertEqual(self.verdict(starts=2), 1)


class MainTests(unittest.TestCase):
    """main() against a stand-in engine that takes 7 experts on the CPU and swaps 5 in every request."""

    def run_main(self, *options, only="code", missed=7):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "tokens").mkdir()
            log, switch = d / "engine.log", d / "switch"
            log.write_text("engine started: x\n")
            total = [100]

            class Engine(BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_POST(self):
                    self.rfile.read(int(self.headers["Content-Length"]))
                    sw = dict(x.split("=") for x in switch.read_text().split())
                    total[0] += 5
                    lines = ["strata pipeline switch: pw=%s theta=0.200 hit=-1.000 lazy=0 run=0 force_miss=%s"
                             % (sw["pw"], sw.get("force_miss", "0"))]
                    if sw["pw"] == "2":
                        lines.append("strata pipeline: 3 windows in 9 ms (3.00 ms/window): 2 speculative, 1 on the "
                                     "path, 1 rolled back")
                    lines.append("strata serve: decode expert cache hit rate: 93.0%% (100 hits / %d lookups)"
                                 % (100 + missed))
                    lines.append("strata serve: resident RAM: 6.31 GiB of experts in RAM, %d exchanged with the VRAM "
                                 "tier, 0 blob reads from the file" % total[0])
                    with log.open("a") as f:
                        f.write("\n".join(lines) + "\n")
                    (d / "tokens" / "1.txt").write_text("5,6")
                    body = json.dumps({"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}],
                                       "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            server = ThreadingHTTPServer(("127.0.0.1", 0), Engine)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                (d / "cfg.json").write_text(json.dumps({"api_key": "k", "log": str(log)}))
                argv = ["pipeline_exact.py", "--config", str(d / "cfg.json"), "--port", str(server.server_address[1]),
                        "--switch", str(switch), "--out", str(d / "out.jsonl"), "--tokens", str(d / "tokens"),
                        "--docs", str(Path(__file__).resolve().parents[1] / "docs"), "--only", only, "--runs",
                        "serial-1,piped", *options]
                with mock.patch.object(sys, "argv", argv), mock.patch.object(E.time, "sleep"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    status = E.main()
                return status, [json.loads(x) for x in (d / "out.jsonl").read_text().splitlines()]
            finally:
                server.shutdown()
                server.server_close()

    def test_each_run_gets_its_own_counts(self):
        status, records_ = self.run_main("--need", "cpu,swaps")
        self.assertEqual(status, 0)
        self.assertEqual([(r["run"], r["cpu_experts"], r["swapped"]) for r in records_],
                         [("serial-1", 7, 5), ("piped", 7, 5)])

    def test_need_reaches_the_verdict(self):
        self.assertEqual(self.run_main("--need", "cpu", missed=0)[0], 1)

    def test_by_run_reaches_the_loop(self):
        for options, want in (((), ["code serial-1", "code piped", "math serial-1", "math piped"]),
                              (("--by-run",), ["code serial-1", "math serial-1", "code piped", "math piped"])):
            with self.subTest(options):
                records_ = self.run_main(*options, only="code,math")[1]
                self.assertEqual(["%s %s" % (r["request"], r["run"]) for r in records_], want)

    def test_forbid_reaches_the_verdict(self):
        for k in E.COUNTS:
            with self.subTest(k):
                self.assertEqual(self.run_main("--forbid", k)[0], 1)


if __name__ == "__main__":
    unittest.main()
