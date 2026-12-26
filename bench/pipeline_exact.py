#!/usr/bin/env python3
"""Do the pipelined decode windows emit the token ids the serial loop emits?  Standard library only.

pipeline_exact.py --config CFG --port P --switch FILE --tokens DIR --out FILE --docs DIR [--summary FILE]
                  [--only NAMES] [--runs NAMES] [--by-run] [--need cpu,swaps] [--forbid cpu,swaps]
The engine behind CFG must run with STRATA_PIPELINE_DEBUG=1, STRATA_PIPELINE_SWITCH=FILE (read at every request: it
sets pw), STRATA_DECODE_TIMING=1 and STRATA_DUMP_TOKENS_DIR=DIR: a test engine only.  Two serial runs agreed for every
request with STRATA_IQ_MT_MIN=1, --adapt-every 0 and either --deterministic or --pcie-frac 0 with STRATA_SPEC_FIXED=1.
With the adaptive tier on they did not, --deterministic too (there, a layer of a verify window with more misses than the
PCIe staging holds, 16, still gives the rest to the CPU).  Every request is sent
serially, pipelined, with every third speculative window given a wrong first token, with a speculative window behind
every window, and serially again.  --runs replaces that list (serial-1 has to be in it; piped-2 is a second pipelined
run).  --by-run sends all requests once per run instead of all runs per request, so the other requests come between two
runs of one.  CPU experts and swaps are counted from the engine's lines for each request: --need fails when the
pipelined runs had none, --forbid when any run had some, both when a run has no count.  Every run has its own
cache_salt.  Token ids and text must be the same.  After a stop string the engine can have generated a few ids more than
the answer has: those are only recorded.  Exit 1 when two runs that should agree do not, a run is not what its name
says, or the engine log has an error line.
The records in results/exact-*20261227* were made with earlier forms of it (their headers say how they differ).
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RUNS = (("serial-1", "pw=0"), ("piped", "pw=2"), ("forced", "pw=2 force_miss=3"), ("eager", "pw=2 theta=0"),
        ("serial-2", "pw=0"), ("piped-2", "pw=2"))
EXACT_RUNS = ("serial-1", "piped", "forced", "eager", "serial-2")
PIPE = re.compile(r"^strata pipeline: (\d+) windows in .*?: (\d+) speculative, (\d+) on the path, (\d+) rolled back")
SWITCH = re.compile(r"^strata pipeline switch: pw=(\d) theta=([-\d.]+) .*force_miss=(\d+)")
SERIAL_WHY = re.compile(r"--pipeline-windows: a request with (.*) decodes serially")
# lookups minus hits: the experts of one request's decode that the CPU pool took (PCIe reads are in neither number)
LOOKUPS = re.compile(r"^strata serve: decode expert cache hit rate: [\d.]+% \((\d+) hits / (\d+) lookups\)")
# a total since the engine started
SWAPPED = re.compile(r"^strata serve: resident RAM: .*?, (\d+) exchanged with the VRAM tier")
COUNTS = {"cpu": "cpu_experts", "swaps": "swapped"}
BAD = re.compile(r"timed out at layer|native ERR|out of memory|CUDA error|^ERR |pipelined decode:|Traceback|"
                 r"Segmentation|terminate called")


def requests(docs: str):
    corpus = "\n\n".join(p.read_text(errors="replace") for p in sorted(Path(docs).rglob("*.md")))
    if len(corpus) < 300000:
        sys.exit("exact: too little text under --docs")

    def user(text):
        return [{"role": "user", "content": text}]

    code = "Write a Python function that returns the n-th Fibonacci number without recursion."
    zh = "用三句話說明 TCP 和 UDP 的差別。"
    story = "Write a long story about a lighthouse keeper and a visitor, with dialogue."
    primes = "List the first fifteen prime numbers and say how you know each is prime."
    out = []
    for i in range(6):
        off = 40000 + 37000 * i
        out.append(("translate-%d" % (i + 1),
                    {"messages": user("Translate the following text into Traditional Chinese.\n\n" + corpus[off:off + 5500]),
                     "max_tokens": 512}))
    out += [("code", {"messages": user(code), "max_tokens": 256}),
            ("math", {"messages": user("A train travels 180 km in 2.5 hours. What is its speed in metres per second?"),
                      "max_tokens": 256}),
            ("zh", {"messages": user(zh), "max_tokens": 256}),
            ("list", {"messages": user(primes), "max_tokens": 256}),
            ("long-count", {"messages": user("Write the integers from 1 to 600 in words, one per line."),
                            "max_tokens": 1500}),
            ("long-story", {"messages": user(story), "max_tokens": 1500}),
            ("sampled-code", {"messages": user(code), "max_tokens": 400, "temperature": 0.8, "top_p": 0.9,
                              "top_k": 40, "min_p": 0.05, "seed": 1234,
                              "presence_penalty": 0}),
            ("sampled-zh", {"messages": user(zh), "max_tokens": 300, "temperature": 1.0, "top_p": 0.95, "top_k": 20,
                            "seed": 7, "presence_penalty": 0}),
            ("sampled-story", {"messages": user(story), "max_tokens": 800, "temperature": 0.7, "seed": 99,
                               "presence_penalty": 0}),
            # thinking off and a temperature but no penalty named: the server adds presence_penalty 1.5
            ("penalty-server-default", {"messages": user(story), "max_tokens": 300, "temperature": 0.7, "seed": 11}),
            ("penalty-repetition", {"messages": user(primes), "max_tokens": 256, "repetition_penalty": 1.15}),
            ("penalty-frequency", {"messages": user(story), "max_tokens": 400, "temperature": 0.7, "seed": 5,
                                   "frequency_penalty": 0.5, "presence_penalty": 0.3}),
            ("thinking", {"messages": user("A bat and a ball cost 1.10 in total. The bat costs 1.00 more than the ball. "
                                           "What does the ball cost?"),
                          "max_tokens": 600, "reasoning_effort": "high", "reasoning_budget_tokens": 256}),
            ("tool", {"messages": user("What is the weather in Hsinchu right now? Use the tool."), "max_tokens": 300,
                      "tools": [{"type": "function", "function": {
                          "name": "get_weather", "description": "Current weather of a city",
                          "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                                         "required": ["city"]}}}]}),
            ("stop", {"messages": user("Count from 1 to 100, separated by commas."), "max_tokens": 400,
                      "stop": ["37"]}),
            ("long-prompt", {"messages": user("Summarize the text below in five sentences.\n\n" + corpus[:44000]),
                             "max_tokens": 200})]
    return out


def counts(lines, total_before):
    """(CPU experts, swaps, the swap total) of one request's log lines; None for what no line says."""
    looked = [m for m in map(LOOKUPS.search, lines) if m]
    cpu = sum(int(m.group(2)) - int(m.group(1)) for m in looked) if looked else None
    totals = [int(m.group(1)) for m in map(SWAPPED.search, lines) if m]
    total = totals[-1] if totals else None
    swaps = total - total_before if total is not None and total_before is not None else None
    return cpu, swaps, total


def order(reqs, runs, by_run):
    """What is sent, in order: (request number, request, run).  by_run: one pass over all requests for each run."""
    if by_run:
        return [(n, q, r) for r in runs for n, q in enumerate(reqs)]
    return [(n, q, r) for n, q in enumerate(reqs) for r in runs]


def canonical(reply: dict) -> dict:
    choice = reply["choices"][0]
    msg = choice.get("message") or {}
    usage = reply.get("usage") or {}
    return {"content": msg.get("content"), "reasoning": msg.get("reasoning_content") or msg.get("reasoning"),
            "tools": [(c.get("function") or {}) for c in (msg.get("tool_calls") or [])],
            "finish": choice.get("finish_reason"),
            "completion_tokens": usage.get("completion_tokens"), "prompt_tokens": usage.get("prompt_tokens"),
            "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)}


SAME = ("content", "reasoning", "tools", "finish", "ids", "completion_tokens")


def difference(a: dict, b: dict):
    """None when the two runs are the same; else where they first differ."""
    a, b = (dict(r, ids=r["ids"][:r["completion_tokens"]]) for r in (a, b))   # the ids of the answer
    if all(a[k] == b[k] for k in SAME):
        return None
    x, y = a["ids"], b["ids"]
    at = next((i for i, (c, d) in enumerate(zip(x, y)) if c != d), min(len(x), len(y)))
    tx, ty = (a["reasoning"] or "") + (a["content"] or ""), (b["reasoning"] or "") + (b["content"] or "")
    ct = next((i for i, (c, d) in enumerate(zip(tx, ty)) if c != d), min(len(tx), len(ty)))
    return {"fields": [k for k in SAME if a[k] != b[k]], "first_token": at, "tokens": [len(x), len(y)],
            "ids_there": [x[at:at + 3], y[at:at + 3]], "text_there": [tx[max(0, ct - 30):ct + 30], ty[max(0, ct - 30):ct + 30]]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--switch", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--docs", required=True)
    ap.add_argument("--tokens", required=True, help="the engine's STRATA_DUMP_TOKENS_DIR")
    ap.add_argument("--only", default="", help="comma-separated request names")
    ap.add_argument("--runs", default="", help="comma-separated run names")
    ap.add_argument("--summary", help="write the summary here too")
    ap.add_argument("--by-run", action="store_true", help="every request once per run, then the next run")
    ap.add_argument("--need", default="", help="cpu and/or swaps: the pipelined runs must have had them")
    ap.add_argument("--forbid", default="", help="cpu and/or swaps: no run may have had them")
    a = ap.parse_args()
    need, forbid = ([x for x in v.split(",") if x] for v in (a.need, a.forbid))
    if set(need + forbid) - set(COUNTS):
        ap.error("--need and --forbid take cpu and swaps")
    cfg = json.loads(Path(a.config).read_text())
    keys = cfg.get("api_key")
    keys = keys if isinstance(keys, list) else str(keys or "").split(",")
    key = next((k.strip() for k in keys if str(k).strip()), "")
    log = Path(cfg["log"])
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    runs = [r for r in RUNS if r[0] in (a.runs.split(",") if a.runs else EXACT_RUNS)]
    dumps = Path(a.tokens)
    reqs = [r for r in requests(a.docs) if not a.only or r[0] in a.only.split(",")]
    records, problems = {}, []
    Path(a.switch).write_text("pw=0\n")
    for text in ("Name three rivers in Taiwan.", "Write a haiku about snow."):   # warm-up, not compared
        opener.open(urllib.request.Request(
            "http://127.0.0.1:%d/v1/chat/completions" % a.port,
            data=json.dumps({"model": "strata", "max_tokens": 64, "temperature": 0, "reasoning_effort": "none",
                             "messages": [{"role": "user", "content": text}]}).encode(),
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}), timeout=900).read()
    time.sleep(0.7)
    total = counts(log.read_text(errors="replace").splitlines() if log.exists() else [], None)[2]
    with open(a.out, "a") as out:
        for n, (name, body), (run, switch) in order(reqs, runs, a.by_run):
            body = {"model": "strata", "stream": False, "temperature": 0, "reasoning_effort": "none", **body}
            Path(a.switch).write_text(switch + "\n")
            mark = log.stat().st_size if log.exists() else 0
            sent = dict(body, cache_salt="exact-%d-%s-%d" % (n, run, int(time.time())))
            for f in dumps.glob("*.txt"):
                f.unlink()
            started = time.monotonic()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port,
                                         data=json.dumps(sent).encode(),
                                         headers={"Authorization": "Bearer " + key,
                                                  "Content-Type": "application/json"})
            try:
                with opener.open(req, timeout=900) as r:
                    got = canonical(json.load(r))
            except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                detail = e.read()[:300].decode(errors="replace") if isinstance(e, urllib.error.HTTPError) else ""
                print("REQUEST FAILED %s %s: %s %s" % (name, run, e, detail), flush=True)
                problems.append("%s %s: request failed: %s" % (name, run, e))
                if not isinstance(e, urllib.error.HTTPError):
                    return 1   # the server or the engine is gone: nothing more to compare
                continue
            time.sleep(0.7)
            lines = []
            if log.exists():
                with log.open("rb") as f:
                    f.seek(mark)
                    lines = f.read().decode(errors="replace").splitlines()
            files = sorted(dumps.glob("*.txt"), key=lambda f: f.stat().st_mtime_ns)
            got["ids"] = [int(t) for f in files for t in f.read_text().strip().split(",") if t]
            got["dump_files"] = len(files)
            pipe = [list(map(int, m.groups())) for m in map(PIPE.search, lines) if m]
            cpu, swapped, total = counts(lines, total)
            got.update(cpu_experts=cpu, swapped=swapped)
            got.update(request=name, run=run, secs=round(time.monotonic() - started, 1), pipe=pipe,
                       switch=[m.groups() for m in map(SWITCH.search, lines) if m],
                       serial_why=[m.group(1) for m in map(SERIAL_WHY.search, lines) if m],
                       bad=[x[:200] for x in lines if BAD.search(x)][:4])
            records[name, run] = got
            out.write(json.dumps(got, ensure_ascii=False) + "\n")
            out.flush()
            base = records.get((name, runs[0][0]))
            d = difference(base, got) if base is not None else "no baseline"
            print("%-22s %-9s %6.1fs tokens %4s ids %4d cpu %5s swaps %5s windows %s %s" % (
                name, run, got["secs"], got["completion_tokens"], len(got["ids"]), got["cpu_experts"], got["swapped"],
                pipe[-1] if pipe else "-", "same" if d is None else "DIFFERS %s" % json.dumps(d, ensure_ascii=False)),
                flush=True)
    return verdict(reqs, runs, records, problems, log, a.summary, need, forbid)


def verdict(reqs, runs, records, problems, log, summary_path=None, need=(), forbid=()) -> int:
    undecided, compared, differ, rolled, pairs, windowed = [], 0, [], 0, {}, 0
    for name, body in reqs:
        penalty = name.startswith("penalty")
        have = {run: records.get((name, run)) for run, _ in runs}
        if any(v is None for v in have.values()):
            problems.append("%s: runs missing" % name)
            continue
        base = have[runs[0][0]]
        for run, switch in runs:
            g = have[run]
            piped = "pw=2" in switch
            if g["cached"]:
                problems.append("%s %s: reused %s cached tokens" % (name, run, g["cached"]))
            tokens = g["completion_tokens"] or 0   # only a stop string may leave ids past the answer's
            if not tokens or len(g["ids"]) < tokens or ("stop" not in body and len(g["ids"]) > tokens):
                problems.append("%s %s: %d token ids for %s tokens" % (name, run, len(g["ids"]), g["completion_tokens"]))
            want = dict(kv.split("=") for kv in switch.split())
            pw, theta, force_miss = g["switch"][-1] if g["switch"] else (None, "nan", None)
            if (pw != want["pw"] or force_miss != want.get("force_miss", "0")
                    or ("theta" in want and float(theta) != float(want["theta"]))):
                problems.append("%s %s: the switch line says %s" % (name, run, g["switch"]))
            windows = sum(p[0] for p in g["pipe"])
            windowed += windows if piped else 0
            if piped and not penalty and windows < 1:
                problems.append("%s %s: no pipelined window ran (%s)" % (name, run, g["serial_why"]))
            if (not piped or penalty) and windows:
                problems.append("%s %s: a serial run had %d pipelined windows" % (name, run, windows))
            if "force_miss" in switch:
                rolled += sum(p[3] for p in g["pipe"])
            problems += ["%s %s: %s" % (name, run, x) for x in g["bad"]]
        for x, y in (("serial-1", "serial-2"), ("piped", "piped-2"), ("serial-1", "piped")):
            if x in have and y in have:
                pairs.setdefault("%s vs %s" % (x, y), {})[name] = difference(have[x], have[y]) is None
        if "serial-2" in have and difference(base, have["serial-2"]) is not None:
            undecided.append(name)
            continue
        for run, switch in runs:
            if "pw=2" in switch:
                compared += 1
                d = difference(base, have[run])
                if d is not None:
                    differ.append({"request": name, "run": run, **d})
    starts = log.read_text(errors="replace").count("engine started:") if log.exists() else 0
    if starts != 1:
        problems.append("engine starts in the log: %d" % starts)
    if runs[0][0] != "serial-1":
        problems.append("no serial-1 run to compare with")
    if not compared or not windowed:
        problems.append("no pipelined window was compared")
    if any("force_miss" in s for _, s in runs) and rolled < 1:
        problems.append("the forced runs rolled back nothing")
    on_path = [records[n, r] for n, _ in reqs for r, s in runs
               if "pw=2" in s and not n.startswith("penalty") and (n, r) in records]
    reached = {}
    for k, f in COUNTS.items():
        piped_counts = [g.get(f) for g in on_path]
        serial_counts = [records[x].get(f) for x in records if "pw=0" in dict(RUNS)[x[1]]]
        reached[k] = None if None in piped_counts + serial_counts else {
            "pipelined_runs": "%d of %d" % (sum(x > 0 for x in piped_counts), len(on_path)),
            "pipelined_total": sum(piped_counts), "serial_total": sum(serial_counts)}
    for k in sorted(set(need) | set(forbid)):
        if k not in COUNTS:
            problems.append("no such count: %s" % k)
        elif any(g.get(COUNTS[k]) is None for g in records.values()):
            problems.append("a run has no count of %s" % k)
        elif k in need and not sum(g[COUNTS[k]] for g in on_path) > 0:
            problems.append("the pipelined runs had no %s" % k)
        elif k in forbid and any(g[COUNTS[k]] > 0 for g in records.values()):
            problems.append("a run had %s" % k)
    summary = {"requests": len(reqs), "reached_in_pipelined_runs": reached, "undecided_serial_runs_differ": undecided, "piped_runs_compared": compared,
               "piped_runs_that_differ": differ, "rolled_back_in_forced_runs": rolled, "problems": problems,
               "same_answer": {k: "%d of %d" % (sum(v.values()), len(v)) for k, v in pairs.items()},
               "result": "PASS" if not (differ or problems or undecided) else "FAIL"}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if summary_path:
        Path(summary_path).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    return 0 if summary["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
