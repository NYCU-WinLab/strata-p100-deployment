#!/usr/bin/env python3
"""Checks around an engine switch, sent to the running service.

  outputs OUT.json   nine fixed requests at temperature 0 (four one at a time, four at once, one long prompt); keeps
                     each answer with its usage and timings.  Exit 1 if an answer lacks what EXPECTED names for it
  compare A B        which answers differ between two such files, and each request's prefill and decode speeds; exit 1
                     if an answer of B lacks what EXPECTED names.  The engine does not repeat its answers from one run
                     to the next, so a difference alone says nothing
  salt               cache_salt (patches/strata-0.2.28): one new prompt four times, with salt A, A, B and none, alone
                     and while three other requests run; only the second may reuse the prompt.  Exit 1 if it is not so

It reads the API key from ~/.config/strata/local-api-key and talks to 127.0.0.1:8080 alone.  The requests take the
service's batch slots for a few minutes.
"""
from __future__ import annotations

import json
from pathlib import Path
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8080"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # no proxy: the key stays on this machine

SOLO = {
    "solo-code": "Write a Python function that returns the n-th Fibonacci number without recursion.",
    "solo-math": "A train travels 180 km in 2.5 hours. What is its speed in metres per second?",
    "solo-zh": "用三句話說明 TCP 和 UDP 的差別。",
    "solo-list": "List the first fifteen prime numbers and say how you know each is prime.",
}
TOGETHER = {
    "four-sql": "Write a SQL query that finds the second highest salary in a table named employees.",
    "four-history": "Summarize how the printing press changed Europe, in five sentences.",
    "four-zh": "請解釋什麼是虛擬記憶體，以及分頁是怎麼運作的。",
    "four-count": "Count from 1 to 60, separated by commas.",
}


def records(n: int = 200) -> str:
    """A prompt of more than 2048 tokens that every run builds the same way."""
    return "\n".join(f"Record {i:03d}: part A{(i * 37) % 997:03d} is on shelf {i % 13 + 1}, quantity {(i * 53) % 211}."
                     for i in range(1, n + 1))


LONG = records() + "\nWhich shelf holds record 137, and what is its quantity?"

# What an answer (its reasoning and its text) holds when the engine computes right: an engine that answers 200 with
# wrong tokens fails here.  Every answer of the two records of 2026-12-24 before the switch holds its own.  An answer
# stops at 256 tokens, and its reasoning is not equally long every time: a string has to come early in it
EXPECTED = {
    "solo-code": ["def ", "Fibonacci"], "solo-math": ["180", "72"], "solo-zh": ["TCP", "UDP"], "solo-list": ["prime", "13"],
    "four-sql": ["SELECT", "employees"], "four-history": ["printing", "Europe"], "four-zh": ["虛擬記憶體", "分頁"],
    "four-count": ["28, 29, 30"], "long": ["shelf 8", "87"],
}


def lacking(answers: dict) -> list[str]:
    """The requests whose answer is absent or lacks a string of EXPECTED."""
    return [name for name, words in EXPECTED.items()
            if name not in answers
            or any(w not in answers[name]["reasoning"] + answers[name]["content"] for w in words)]


def request(path: str, body: dict | None = None):
    key = (Path.home() / ".config/strata/local-api-key").read_text().split("\n")[0]
    req = urllib.request.Request(URL + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    return OPENER.open(req, timeout=900)


def get(path: str) -> dict:
    with request(path) as r:
        return json.load(r)


def chat(model: str, prompt: str, max_tokens: int, **extra) -> dict:
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": max_tokens, **extra}
    start = time.monotonic()
    with request("/v1/chat/completions", body) as r:
        answer = json.load(r)
    choice = answer["choices"][0]
    return {"content": choice["message"].get("content") or "",
            "reasoning": choice["message"].get("reasoning_content") or "",
            "finish": choice.get("finish_reason"), "usage": answer.get("usage"), "timings": answer.get("timings"),
            "wall_s": round(time.monotonic() - start, 2)}


def outputs(path: str) -> int:
    model = get("/v1/models")["data"][0]["id"]
    out = {name: chat(model, prompt, 256) for name, prompt in SOLO.items()}
    threads = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, chat(model, p, 256)))
               for n, p in TOGETHER.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    out["long"] = chat(model, LONG, 256)
    Path(path).write_text(json.dumps({"model": model, "answers": out}, ensure_ascii=False, indent=1) + "\n")
    bad = lacking(out)
    print(f"{path}: {len(out)} of 9 answers; lacking what they must hold: {', '.join(bad) or 'none'}")
    return 1 if bad else 0


def speed(timings: dict | None, kind: str) -> str:
    v = (timings or {}).get(f"{kind}_per_second")
    return f"{v:.1f}" if isinstance(v, (int, float)) else "-"


def compare(a_path: str, b_path: str) -> int:
    a = json.loads(Path(a_path).read_text())["answers"]
    b = json.loads(Path(b_path).read_text())["answers"]
    same = 0
    print(f"{'request':14} {'answer':22} {'tokens A/B':11} {'prefill tok/s A/B':19} decode tok/s A/B")
    for name in (*SOLO, *TOGETHER, "long"):
        x, y = a[name], b[name]
        tx, ty = (r["reasoning"] + "\x00" + r["content"] + "\x00" + str(r["finish"]) for r in (x, y))
        if tx == ty:
            same += 1
            verdict = "same"
        else:
            at = next((i for i, (p, q) in enumerate(zip(tx, ty)) if p != q), min(len(tx), len(ty)))
            verdict = f"differs at char {at}"
        tokens = f"{x['usage']['completion_tokens']}/{y['usage']['completion_tokens']}"
        pre = f"{speed(x['timings'], 'prompt')}/{speed(y['timings'], 'prompt')}"
        dec = f"{speed(x['timings'], 'predicted')}/{speed(y['timings'], 'predicted')}"
        print(f"{name:14} {verdict:22} {tokens:11} {pre:19} {dec}")
    bad = lacking(b)
    print(f"{same} of 9 answers are the same; answers of B lacking what they must hold: {', '.join(bad) or 'none'}")
    return 1 if bad else 0


def busy(model: str, stop: threading.Event, n: int) -> None:
    body = {"model": model, "temperature": 0, "max_tokens": 4000, "stream": True, "messages": [
        {"role": "user", "content": f"Write the numbers from {n}001 to {n}999 as English words, one per line."}]}
    with request("/v1/chat/completions", body) as r:
        for _line in r:
            if stop.is_set():
                return                                      # closing the connection ends the request


def salt_round(model: str, label: str, others: int) -> bool:
    nonce = secrets.token_hex(8)
    prompt = f"Session {nonce}.\n" + LONG          # a new first line: nothing read before this round can be reused
    cached, total, running = [], [], []
    for salt in ("a", "a", "b", None):
        running.append(get("/metrics")["live"].get("running"))
        r = chat(model, prompt, 16, **({} if salt is None else {"cache_salt": f"{salt}-{nonce}"}))
        total.append(r["usage"]["prompt_tokens"])
        cached.append(r["usage"]["prompt_tokens_details"]["cached_tokens"])
    ok = cached[1] > total[1] / 2 and max(cached[0], cached[2], cached[3]) < 64 and min(total) >= 2048
    ok = ok and min(r or 0 for r in running) >= others          # else the round did not test what it is for
    print(f"{label}: prompt tokens {total}; cached with salt A, A, B, none: {cached}; requests running before each: "
          f"{running} -> {'as required' if ok else 'NOT as required'}")
    return ok


def salt() -> int:
    model = get("/v1/models")["data"][0]["id"]
    print(f"/metrics engine.cache_salt: {get('/metrics')['engine'].get('cache_salt')}")
    try:
        chat(model, "Say hello.", 4, cache_salt=5)
        refused = False
        print("cache_salt: 5 -> answered (a server with the patch answers 400)")
    except urllib.error.HTTPError as e:
        refused = e.code == 400
        print(f"cache_salt: 5 -> {e.code}")
    alone = salt_round(model, "alone", 0)
    stop = threading.Event()
    others = [threading.Thread(target=busy, args=(model, stop, n), daemon=True) for n in (1, 2, 3)]
    for t in others:
        t.start()
    deadline = time.monotonic() + 120
    while (get("/metrics")["live"].get("running") or 0) < 3 and time.monotonic() < deadline:
        time.sleep(1)
    try:
        with_others = salt_round(model, "with three others", 3)
    finally:
        stop.set()
        for t in others:
            t.join(timeout=60)
    return 0 if refused and alone and with_others else 1


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "outputs":
        return outputs(argv[1])
    if len(argv) == 3 and argv[0] == "compare":
        return compare(argv[1], argv[2])
    if argv == ["salt"]:
        return salt()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
