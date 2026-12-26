#!/usr/bin/env python3
"""Tests of --pipeline-windows against an engine on 127.0.0.1.  Standard library only.

pipeline_check.py TEST --config CFG --port P --out FILE [options]
  repro      A decodes alone, B (long) joins so that A moves to a slot and B is read beside it, A ends before B's read
             does, then C (long) runs alone.  V1: B answers 1 token; V2: B's client leaves during the read; V3: as V1
             but C is an ordinary chat request (control).  Stops at the first failed round.
  nonstream  non-streaming requests of several shapes (upstream Strata #7269)
  soak       random concurrent requests for --seconds
  long       a ~25K-token prompt and a long reply, alone and then with a second request beside it
CFG is the engine's server config: the key, the engine's path (the process must stay the same one) and its log, which
is read for error lines.  Every request has its own cache_salt, so nothing is reused between requests.  The least free
VRAM of the four cards is recorded.  Exit 1 when a request failed, the engine changed or the log has an error line.
The requests keep every slot busy for minutes: run it against a test engine, not while others use the service.
results/pw-20261225* and results/pw-20261226* were made with an earlier copy of it (another --docs, fixed).
"""
import argparse, http.client, json, random, re, socket, subprocess, sys, threading, time, uuid
from pathlib import Path

CORPUS = ""   # the text the long prompts are cut from: the *.md files of --docs
BAD = re.compile(r"timed out at layer|verify: (timed out|launch:|pipelined window|an earlier window|window size|a window is already|experts are lent)"
                 r"|mtp prefill|engine stopped|native ERR|^ERR |out of memory|CUDA error|Traceback")

A = None
KEY = ""
OUT = None
FAILS = []
LOCK = threading.Lock()


def emit(rec):
    rec["at"] = time.strftime("%T")
    with LOCK:
        OUT.write(json.dumps(rec, ensure_ascii=False) + "\n")
        OUT.flush()
        print(json.dumps(rec, ensure_ascii=False), flush=True)


def post(path, body, timeout):
    c = http.client.HTTPConnection("127.0.0.1", A.port, timeout=timeout)
    c.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    return c


def count(text):
    c = post("/v1/messages/count_tokens", {"model": "strata", "messages": [{"role": "user", "content": text}]}, 60)
    d = json.loads(c.getresponse().read())
    c.close()
    return d["input_tokens"]


def prompt(tokens, ask="Summarize the text above in two sentences."):
    """A fresh user message of about `tokens` tokens, cut from the engine's docs at a random place."""
    head = "[run %s]\n" % uuid.uuid4().hex
    if tokens < 60:
        return head + ask
    chars = tokens * 4
    start = random.randrange(0, max(1, len(CORPUS) - chars * 2))
    for _ in range(3):
        text = head + CORPUS[start:start + chars] + "\n\n" + ask
        n = count(text)
        if abs(n - tokens) <= tokens * 0.08:
            break
        chars = max(100, int(chars * tokens / max(1, n)))
    return text


class Req:
    """One chat request on its own thread.  `cancel()` closes the client's socket."""

    def __init__(self, who, text, max_tokens, stream=True, temperature=0.0, checkpoint=True, test="", timeout=900):
        self.who, self.test, self.timeout, self.stream = who, test, timeout, stream
        self.body = {"model": "strata", "messages": [{"role": "user", "content": text}], "max_tokens": max_tokens,
                     "temperature": temperature, "stream": stream, "reasoning_budget_tokens": 0,
                     "cache_salt": uuid.uuid4().hex}
        if stream:
            self.body["stream_options"] = {"include_usage": True}
        if not checkpoint:
            self.body["strata_checkpoint"] = False
        self.first = threading.Event()
        self.done = threading.Event()
        self.cancelled = False
        self.conn = self.sock = None
        self.ok, self.error, self.tokens, self.prompt_tokens, self.ttft, self.secs = False, "", None, None, None, None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def cancel(self):
        self.cancelled = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    def usage(self, u):
        if u:
            self.tokens, self.prompt_tokens = u.get("completion_tokens"), u.get("prompt_tokens")

    def run(self):
        t0 = time.monotonic()
        try:
            self.conn = post("/v1/chat/completions", self.body, self.timeout)
            self.sock = self.conn.sock   # getresponse() drops conn.sock; cancel() needs it
            r = self.conn.getresponse()
            if r.status != 200:
                self.error = "HTTP %d %s" % (r.status, r.read()[:300].decode(errors="replace"))
            elif not self.stream:
                d = json.loads(r.read())
                if d.get("error") or not d.get("choices"):
                    self.error = json.dumps(d, ensure_ascii=False)[:300]
                else:
                    self.usage(d.get("usage"))
                    self.ok = True
            else:
                ended = False
                for raw in r:
                    line = raw.decode(errors="replace").strip()
                    if line == "data: [DONE]":
                        ended = True
                    elif line.startswith("data: "):
                        ev = json.loads(line[6:])
                        if ev.get("error"):
                            self.error = json.dumps(ev["error"], ensure_ascii=False)[:300]
                        self.usage(ev.get("usage"))
                        for ch in ev.get("choices") or []:
                            d = ch.get("delta") or {}
                            if (d.get("content") or d.get("reasoning_content")) and not self.first.is_set():
                                self.ttft = round(time.monotonic() - t0, 2)
                                self.first.set()
                self.ok = ended and not self.error
                if not ended and not self.error:
                    self.error = "stream ended without [DONE]"
        except Exception as x:   # a closed socket, a reset, a timeout: the record says which
            self.error = "%s: %s" % (type(x).__name__, str(x)[:200])
        finally:
            self.secs = round(time.monotonic() - t0, 2)
            self.first.set()
            self.done.set()

    def finish(self):
        self.done.wait(self.timeout + 30)
        rec = {"test": self.test, "who": self.who, "ok": self.ok, "cancelled": self.cancelled, "secs": self.secs,
               "ttft": self.ttft, "prompt": self.prompt_tokens, "out": self.tokens, "stream": self.stream}
        if self.error and not self.cancelled:
            rec["error"] = self.error
        emit(rec)
        if not self.ok and not self.cancelled:
            with LOCK:
                FAILS.append("%s %s: %s" % (self.test, self.who, self.error))
        return self


class Log:
    """The engine's log since a mark."""

    def __init__(self):
        self.path = Path(json.loads(Path(A.config).read_text())["log"])
        self.at = self.path.stat().st_size

    def lines(self):
        with self.path.open("rb") as f:
            f.seek(self.at)
            return f.read().decode(errors="replace").splitlines()

    def summary(self):
        ls = self.lines()
        bad = [x[:220] for x in ls if BAD.search(x)]
        return {"lent": sum("have experts out of VRAM" in x for x in ls),
                "back": sum("100% VRAM resident again" in x for x in ls),
                "concurrent_reads": sum("on a thread of its own" in x for x in ls),
                "pipeline_requests": sum(x.startswith("strata pipeline: ") for x in ls),
                "bad_lines": bad[:6]}


def engine_pid():
    exe = json.loads(Path(A.config).read_text())["exe"]
    r = subprocess.run(["pgrep", "-f", "^" + re.escape(exe) + " --serve"], capture_output=True, text=True)
    return r.stdout.split()


class Vram(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.least = [10 ** 9] * 4
        self.stop = threading.Event()

    def run(self):
        while not self.stop.is_set():
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True)
            v = [int(x) for x in r.stdout.split()]
            if len(v) == 4:
                self.least = [min(a, b) for a, b in zip(self.least, v)]
            self.stop.wait(0.5)


def reset():
    Req("reset", prompt(0, "Reply with the single word ok."), 4, test="reset").start().finish()


def repro():
    for rnd in range(A.rounds):
        for v in ("V1", "V2", "V3"):
            name = "repro-%s-%d" % (v, rnd)
            reset()
            log = Log()
            before = engine_pid()
            a = Req("A", prompt(0, "Write the integers from 1 to 400, separated by spaces."), 120, test=name)
            b = Req("B", prompt(12000), 1 if v != "V2" else 16, stream=True, checkpoint=False, test=name)
            a.start()
            a.first.wait(120)
            time.sleep(0.3)
            b.start()
            a.done.wait(600)
            reading = not b.first.is_set()   # the case under test: A ends while B is still being read
            if v == "V2":
                time.sleep(1.0)
                if not b.first.is_set():
                    b.cancel()
            a.finish()
            b.finish()
            time.sleep(1.0)
            c = Req("C", prompt(3000), 64, checkpoint=(v == "V3"), test=name, timeout=180).start().finish()
            s = log.summary()
            s.update(test=name, same_engine=engine_pid() == before, B_reading_when_A_ended=reading)
            emit(s)
            if not (c.ok and s["same_engine"] and not s["bad_lines"]):
                FAILS.append("%s: C ok=%s same_engine=%s bad=%s" % (name, c.ok, s["same_engine"], s["bad_lines"][:2]))
                return


def nonstream():
    log = Log()
    before = engine_pid()
    ask = "List five ways a paged key-value cache saves VRAM during decode, one line each."
    Req("7269", ask, 40, stream=False, temperature=0.6, test="nonstream").start().finish()
    for size in (0, 300, 3000):
        for temp in (0.0, 0.6):
            for mt in (40, 300):
                Req("p%d-t%s-m%d" % (size, temp, mt), prompt(size), mt, stream=False, temperature=temp,
                    test="nonstream").start().finish()
    s = log.summary()
    s.update(test="nonstream", same_engine=engine_pid() == before)
    emit(s)
    if not s["same_engine"] or s["bad_lines"]:
        FAILS.append("nonstream: %s" % s["bad_lines"][:2])


def soak():
    log = Log()
    before = engine_pid()
    end = time.monotonic() + A.seconds
    stats = {"sent": 0, "ok": 0, "cancelled": 0, "failed": 0}

    def worker(i):
        rnd = random.Random(A.seed + i)
        while time.monotonic() < end and not FAILS:
            time.sleep(rnd.expovariate(1 / 6.0))
            size = rnd.choice((0, 0, 200, 1000, 3000, 8000, 12000))
            stream = rnd.random() < 0.75
            q = Req("w%d" % i, prompt(size), rnd.choice((1, 16, 100, 300)), stream=stream,
                    temperature=rnd.choice((0.0, 0.6)), checkpoint=rnd.random() < 0.5, test="soak")
            q.start()
            if stream and rnd.random() < 0.12:
                if not q.done.wait(rnd.uniform(0.3, 4.0)):
                    q.cancel()
            q.finish()
            with LOCK:
                stats["sent"] += 1
                stats["cancelled" if q.cancelled else "ok" if q.ok else "failed"] += 1
            if engine_pid() != before:
                with LOCK:
                    FAILS.append("soak: the engine process changed")

    ts = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(A.seconds + 1200)
    s = log.summary()
    s.update(test="soak", same_engine=engine_pid() == before, **stats)
    emit(s)
    if not s["same_engine"] or s["bad_lines"]:
        FAILS.append("soak: %s" % s["bad_lines"][:2])


def long():
    log = Log()
    before = engine_pid()
    Req("alone", prompt(25000, "Retell the text above in detail."), 600, checkpoint=False, test="long").start().finish()
    a = Req("first", prompt(25000, "Retell the text above in detail."), 400, checkpoint=False, test="long").start()
    a.first.wait(600)
    b = Req("beside", prompt(8000), 64, test="long").start()
    b.finish()
    a.finish()
    s = log.summary()
    s.update(test="long", same_engine=engine_pid() == before)
    emit(s)
    if not s["same_engine"] or s["bad_lines"]:
        FAILS.append("long: %s" % s["bad_lines"][:2])


def main():
    global A, KEY, OUT, CORPUS
    ap = argparse.ArgumentParser()
    ap.add_argument("test", choices=("repro", "nonstream", "soak", "long"))
    ap.add_argument("--config", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261225)
    ap.add_argument("--docs", default=str(Path.home() / "dev/strata/docs"))
    A = ap.parse_args()
    CORPUS = "\n\n".join(p.read_text(errors="replace") for p in sorted(Path(A.docs).glob("*.md")))
    if len(CORPUS) < 400000:
        sys.exit("pipeline_check: --docs holds too little text for the long prompts")
    v = json.loads(Path(A.config).read_text()).get("api_key")
    keys = v if isinstance(v, list) else str(v or "").split(",")
    KEY = next((k.strip() for k in keys if str(k).strip()), "")
    random.seed(A.seed)
    OUT = open(A.out, "a")
    vram = Vram()
    vram.start()
    {"repro": repro, "nonstream": nonstream, "soak": soak, "long": long}[A.test]()
    vram.stop.set()
    emit({"test": A.test, "least_free_mib": vram.least, "failures": FAILS[:10], "result": "FAIL" if FAILS else "PASS"})
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
