#!/usr/bin/env python3
"""Draws the README's two figures from the records of measured runs, as SVG with real text, in a light and a dark
version, 480 units wide so that the text can be read on a phone.

    python3 docs/images/readme_figures.py            # writes docs/images/*.svg
    python3 docs/images/readme_figures.py --check    # exits 1 when a committed figure differs from what it would write

Both figures show the runs in RUNS and say so; they do not read the config the service runs now.  After a measured
change of the deployed configuration, set RUNS to the new runs (each needs the arm and after records, perf log,
monitor, serve_load and four_user files that bench/ab_model_run.sh writes, and its lines in results/stress.jsonl), set RELEASE and ENGINE to the
release their engine was built from and its sha256, run this script, and update the README's text around the figures
(tests/test_readme_figures.py compares its numbers with facts()).

deployment*.svg: where the service's parts ran in the first run.  From its arm record (results/<run>-arm.txt): the
engine's arguments (--batch, --conversation-cache-mib, --layer-split, --ple-io), its sha256, and its lines at the
load: the memory guard's RAM size, the layer ranges, expert caches and PCIe rates of the four cards, the share of the
experts on the cards and the experts kept in RAM, page-locked.  The run lasts from the arm record's start to the
`done` line of its perf log (results/<run>-perf.log).  From its monitor (results/<run>-monitor.csv), the most
memory in use on each card and the most RAM locked (the machine's Mlocked, which the PLE table, locked with
--ple-io ram, makes up).

speed*.svg: the time to the first token of one request at a time, by prompt length: every request of the runs'
`replicate` tests (results/stress.jsonl; 3 per prompt and run).

facts() also gives the README's table of 1, 2 and 4 clients at once, from serve_load
(results/<run>-serve_load.json, 3 rounds per client count and run): the median time to the first token, the tokens all
clients received in a round over the round's time for the median round, and the median over the requests of each
request's tokens over its time after its first token.  From the runs' `admit` test (results/<tag>-four_user.jsonl: a
16K-token prompt arrives while three requests are generating), the speed of those three in the 10 s before it arrives
and until its first token, and the time to that token; from their `burst` test with four 16K-token prompts sent at
once, the times to the first and the last first token.

Every number is rounded half up from its shortest decimal form (11.45 is 11.5).  The script stops with exit status 2,
and draws nothing, when a number is missing, not finite or not positive; when the runs differ in day, profile, config,
server, load tool, engine, engine start, arguments, environment or model; when their engine is not ENGINE; when a run's
after record does not show it clean (exit 0, not interrupted, the same engine, no error line, every request counted
done); when the monitor does not cover the first run or has a gap; when a card's memory in use exceeds the card or the
RAM's three rows together exceed the RAM; or when a text line would not fit its place, or would touch another, at a
wide font's width.
Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "images"
RUNS = ("perf-20261227-1", "perf-20261227-2")
RELEASE = "0.2.28"                      # the release the runs' engine was built from, with patches/strata-0.2.28
ENGINE = "58f8e9de3fa7d509"             # that binary's sha256 (16 characters), as config/deployed-artifacts.sha256 pins it
STRESS = RESULTS / "stress.jsonl"
CLOCK = datetime.timezone(datetime.timedelta(hours=8))   # the records' clock times are Taiwan time (UTC+8)
SLACK = 5                                                 # seconds between the records' clocks and the monitor's
GAP = 10                                                  # the longest the monitor may go without a sample, seconds

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
EM = 0.62    # the widest average glyph width of the fonts above, in em (DejaVu Sans, a fallback, is about 0.6)
BOLD = 1.1   # how much wider a bold line is
# Data colours with 4.5:1 or more on their background: light, Okabe-Ito blue and a darkened vermilion; dark,
# Okabe-Ito sky blue and orange.  Text and lines are GitHub's own light and dark colours
THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "line": "#d1d9e0", "box": "#f6f8fa", "edge": "#59636e",
              "blue": "#0072B2", "orange": "#B34700", "fill": "#cfe3f1", "ram": "#f3e3d9", "bg": "#ffffff", "on": "#ffffff"},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d", "box": "#151b23", "edge": "#9198a1",
             "blue": "#56B4E9", "orange": "#E69F00", "fill": "#1d3a52", "ram": "#3d2d1c", "bg": "#0d1117", "on": "#0d1117"},
}


class Missing(Exception):
    pass


def need(m, what: str):
    if m is None or m is False:
        raise Missing(what)
    return m


def num(v, what: str) -> float:
    """A finite positive number, or Missing."""
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            raise Missing(what) from None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
        raise Missing(what)
    return float(v)


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def read_arm(tag: str) -> dict:
    p = RESULTS / f"{tag}-arm.txt"
    t = read_text(p)

    def line(rx: str, what: str):
        return need(re.search(rx, t, re.M), f"{p.name}: {what}")

    gpus = {}
    m = line(r"strata generate: expert cache (\d+) slots, ([\d.]+) GiB of VRAM", "CUDA0's cache")
    gpus[0] = {"gib": num(m[2], "CUDA0's cache")}
    m = line(r"layer split: CUDA0 runs layers (\d+)-(\d+)", "CUDA0's layers")
    gpus[0]["layers"] = (int(m[1]), int(m[2]))
    card = r"layer split: CUDA(\d) runs layers (\d+)-(\d+), expert cache (\d+) slots \(([\d.]+) GiB\)"
    for m in re.finditer(card, t):
        gpus[int(m[1])] = {"layers": (int(m[2]), int(m[3])), "gib": num(m[5], f"CUDA{m[1]}'s cache")}
    need(sorted(gpus) == [0, 1, 2, 3], f"{p.name}: the four cards' lines")
    need(all(gpus[i]["layers"][0] == (gpus[i - 1]["layers"][1] + 1 if i else 0) for i in range(4)),
         f"{p.name}: layers that follow on")
    pcie = [num(x, "a PCIe probe") for x in re.findall(r"PCIe probe:? ([\d.]+) GB/s", t)]
    need(len(pcie) == 4, f"{p.name}: four PCIe probes")
    resident = int(line(r"layer split: (\d+)% of the experts resident", "the share resident")[1])
    need(0 < resident <= 100, f"{p.name}: the share resident")
    args = line(r"^engine args: (.+)$", "the engine's arguments")[1].split()

    def arg(flag: str) -> str:
        need(flag in args and args.index(flag) + 1 < len(args), f"{p.name}: {flag} and its value")
        return args[args.index(flag) + 1]

    split = [int(x) for x in need(re.fullmatch(r"\d+,\d+,\d+", arg("--layer-split")), "--layer-split")[0].split(",")]
    need(split == [gpus[i]["layers"][0] for i in (1, 2, 3)], f"{p.name}: --layer-split as the cards ran it")
    need(arg("--ple-io") == "ram", f"{p.name}: --ple-io ram, which locks the PLE table")
    return {"gpus": gpus, "pcie": (min(pcie), max(pcie)), "resident": resident,
            "ram": num(line(r"memory guard: limit ([\d.]+) GiB \(source: meminfo\)", "the RAM size")[1], "RAM"),
            "experts_ram": num(line(r"resident RAM mode: ([\d.]+) GiB of experts in RAM \(page-locked\)",
                                    "experts in RAM, page-locked")[1], "experts in RAM"),
            "version": line(r"^version line: .*\(engine ([\d.]+)\)", "the engine version")[1],
            "day": line(rf"^tag {re.escape(tag)} .* at (\d{{4}}-\d{{2}}-\d{{2}}) ", "its date")[1],
            "start": line(rf"^tag {re.escape(tag)} .* at (\d{{4}}-\d{{2}}-\d{{2}} \d{{2}}:\d{{2}}:\d{{2}})$",
                          "its start")[1],
            "config": line(r"^config \S+ sha256 ([0-9a-f]{16})\b", "the config's sha256")[1],
            "exe": line(r"^engine pid \d+ exe \S+ sha256 ([0-9a-f]{16})\b", "the engine's sha256")[1],
            "profile": line(r"^profile\.conf: (.+)$", "the profile")[1],
            "server": line(r"^server\.py sha256 ([0-9a-f]{16})\b", "server.py's sha256")[1],
            "load_tool": line(r"^server\.py sha256 \S+  serve_load\.py sha256 ([0-9a-f]{16})$", "serve_load.py's sha256")[1],
            "ticks": line(r"^engine start ticks (\d+)\b", "the engine's start")[1],
            "args": line(r"^engine args: (.+)$", "the engine's arguments")[1],
            "env": line(r"^engine env: (.+)$", "the engine's environment")[1],
            "quant": line(r'^health: .*"model": "[^"]*-(iq\d_[a-z]+)"', "the model")[1].upper(),
            "slots": int(num(arg("--batch"), "--batch")),
            "cache_gib": num(arg("--conversation-cache-mib"), "--conversation-cache-mib") / 1024}


def read_after(tag: str) -> None:
    """Missing unless the run's after record shows it clean."""
    p = RESULTS / f"{tag}-after.txt"
    t = read_text(p)
    for rx, what in ((rf"^tag {re.escape(tag)} .* exit 0  interrupted no$", "exit 0, not interrupted"),
                     (r"^same engine as before: yes$", "the same engine"),
                     (r"^engine log lines during the run: 0$", "no error line of the engine"),
                     (r"^journal: \w+; lines during the run: 0$", "no error line in the journal"),
                     (r"^kernel lines during the run: 0$", "no error line of the kernel"),
                     (r"^perf log Traceback lines: 0$", "no Traceback in the perf log")):
        need(re.search(rx, t, re.M), f"{p.name}: {what}")
    counted = re.search(r"^metrics requests during the run: (\d+)$", t, re.M)
    done = re.search(r"^journal done lines during the run: (\d+) ", t, re.M)
    need(counted and done and counted[1] == done[1], f"{p.name}: every counted request done")


def run_span(tag: str, start: str) -> tuple[float, float]:
    """The run from its arm record's start to its perf log's `done` line, as Unix times."""
    p = RESULTS / f"{tag}-perf.log"
    done = need(re.findall(r"^\[(\d{2}:\d{2}:\d{2})\] done$", read_text(p), re.M) or None,
                f"{p.name}: its done line")[-1]
    t0 = datetime.datetime.strptime(start, "%Y-%m-%d %H:%M:%S").replace(tzinfo=CLOCK)
    t1 = datetime.datetime.strptime(f"{start[:10]} {done}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=CLOCK)
    need(t0 < t1, f"{p.name}: a done line after the start")
    return t0.timestamp(), t1.timestamp()


def read_monitor(tag: str, span: tuple[float, float]) -> dict:
    p = RESULTS / f"{tag}-monitor.csv"
    try:
        with p.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except csv.Error as e:
        raise Missing(f"{p.name}: {e}") from None
    need(len(rows) > 1, f"{p.name}: rows")
    cols = ["t", "vram_total_mib", "mlocked_gib"] + [f"g{i}_mem_mib" for i in range(4)]
    v = {k: [num(r.get(k), f"{p.name}: {k} on line {n + 2}") for n, r in enumerate(rows)] for k in cols}
    need(len(set(v["vram_total_mib"])) == 1, f"{p.name}: one VRAM size")
    need(v["t"][0] <= span[0] + SLACK and span[1] - SLACK <= v["t"][-1], f"{p.name}: a monitor that covers the run")
    need(max(b - a for a, b in zip(v["t"], v["t"][1:])) <= GAP, f"{p.name}: a monitor without gaps")
    return {"locked": max(v["mlocked_gib"]), "vram_gib": v["vram_total_mib"][0] / 1024,
            "used": [max(v[f"g{i}_mem_mib"]) / 1024 for i in range(4)], "minutes": (v["t"][-1] - v["t"][0]) / 60}


def read_speed() -> dict:
    ttft = {}
    for line in read_text(STRESS).splitlines():
        if not any(f'"tag": "{tag}"' in line for tag in RUNS):
            continue
        d = json.loads(line)
        tag = d.get("tag")
        if tag not in RUNS:
            continue
        if d.get("scenario") != "replicate":
            continue
        for name, p in d["result"].items():
            for r in p["runs"]:
                need(r.get("status") == 200 and r.get("cached") == 0 and r.get("error") is None
                     and r.get("finish") in ("length", "stop"), f"stress.jsonl: {name} served in full")
                n = int(num(r.get("prompt_tokens"), f"{name}: prompt tokens"))
                ttft.setdefault(name, {}).setdefault(tag, []).append((n, num(r.get("ttft_s"), f"{name}: TTFT")))
    need(len(ttft) == 4 and all(sorted(v) == sorted(RUNS) and all(len(x) == 3 for x in v.values())
                                for v in ttft.values()), "stress.jsonl: 4 prompts, 3 requests per prompt and run")
    load = {}
    for tag in RUNS:
        rows = json.loads(read_text(RESULTS / f"{tag}-serve_load.json"))
        need([s.get("clients") for s in rows] == [1, 2, 4], f"{tag}-serve_load.json: 1, 2 and 4 clients")
        for s in rows:
            need(s.get("errors") == 0, f"{tag}-serve_load.json: errors")
            load.setdefault(s["clients"], []).append(
                tuple(num(s.get(k), f"{tag}: {k}") for k in ("first_p50", "total_tps", "per_req_tps")))
    return {"ttft": {k: [p for x in v.values() for p in x] for k, v in ttft.items()}, "load": load}


def read_admit() -> dict:
    """The speed of the three generating requests before and while a 16K-token prompt was read, and its first token."""
    before, during, first = [], [], []
    for tag in RUNS:
        name = f"{tag}-four_user.jsonl"
        found = [d for d in map(json.loads, read_text(RESULTS / name).splitlines()) if d.get("scenario") == "admit"]
        need(len(found) == 1, f"{name}: one admit test")
        d = found[0]
        new, dec = d["newcomer"], d["decoders_result"]
        need(len(dec) == 3 and all(r.get("error") is None and r.get("finish") in ("length", "stop") and r.get("cached") == 0
                                   for r in dec + [new]), f"{name}: admit served, nothing from the prompt cache")
        need(len(d["decoder_stream_rate_10s_before"]) == 3 == len(d["decoder_stream_rate_during_admission"]),
             f"{name}: three rates before and during")
        need(15000 <= new.get("prompt_tokens", 0) <= 17000, f"{name}: a 16K prompt joins")
        before += [num(x, f"{name}: a rate before") for x in d["decoder_stream_rate_10s_before"]]
        during += [num(x, f"{name}: a rate during") for x in d["decoder_stream_rate_during_admission"]]
        first.append(num(new.get("ttft_s"), f"{name}: the joiner's first token"))
    return {"before": before, "during": during, "first": first}


def read_burst() -> dict:
    """The first and the last first token of four 16K-token prompts sent at once, in every run."""
    first, last = [], []
    for tag in RUNS:
        name = f"{tag}-four_user.jsonl"
        found = [d for d in map(json.loads, read_text(RESULTS / name).splitlines())
                 if d.get("scenario") == "burst" and d.get("target_tokens") == 16384]
        need(len(found) == 1, f"{name}: one burst of 16K prompts")
        req = found[0]["requests"]
        need(len(req) == 4 and all(r.get("error") is None and r.get("finish") in ("length", "stop") and r.get("cached") == 0
                                   and 15000 <= r.get("prompt_tokens", 0) <= 17000 for r in req),
             f"{name}: four 16K prompts served, nothing from the prompt cache")
        times = [num(r.get("ttft_s"), f"{name}: a burst's first token") for r in req]
        first.append(min(times))
        last.append(max(times))
    return {"first": first, "last": last}


def fmt(x: float, digits: int = 1) -> str:
    """x rounded half up to `digits` decimals, from its shortest decimal form (11.45 is 11.5, as written)."""
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP))


def rng(values, digits: int = 1) -> str:
    """lo–hi, each rounded half up, or one number when both ends round alike."""
    lo, hi = fmt(min(values), digits), fmt(max(values), digits)
    return lo if lo == hi else f"{lo}–{hi}"


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def width(s: str, size: int, bold: bool = False) -> float:
    return len(s) * size * EM * (BOLD if bold else 1)


class Svg:
    def __init__(self, w: int, h: int, theme: dict, title: str, desc: str):
        self.c, self.w, self.boxes = theme, w, []
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
                      f'role="img" aria-labelledby="t d" font-family="{esc(FONT)}">',
                      f'<title id="t">{esc(title)}</title>', f'<desc id="d">{esc(desc)}</desc>']
        self.rect(0, 0, w, h, theme["bg"], rx=0)

    def rect(self, x, y, w, h, fill, stroke="none", rx=6, dash=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}" '
                          f'stroke="{stroke}"{d}/>')

    def line(self, x1, y1, x2, y2, stroke, width=1.0, arrow=False, dash=""):
        a = ' marker-end="url(#arrow)"' if arrow else ""
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}" '
                          f'stroke-width="{width:g}"{d}{a}/>')

    def text(self, x, y, s, size=14, fill=None, anchor="start", weight="normal", room=None):
        """`room`: the width the line may take (to the canvas's edge when not given).  A line wider than its room, or
        whose box meets another line's, stops the script."""
        wd = width(s, size, weight == "bold")
        lo = x - (wd if anchor == "end" else wd / 2 if anchor == "middle" else 0)
        box = (lo, y - size, lo + wd, y + size * 0.25)
        need(lo >= 0 and box[2] <= self.w and (room is None or wd <= room), f"room for the text {s!r}")
        for o, other in self.boxes:
            need(box[2] <= o[0] or o[2] <= box[0] or box[3] <= o[1] or o[3] <= box[1],
                 f"room for the text {s!r} beside {other!r}")
        self.boxes.append((box, s))
        w = ' font-weight="600"' if weight == "bold" else ""
        self.parts.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill or self.c["text"]}" '
                          f'text-anchor="{anchor}"{w}>{esc(s)}</text>')

    def arrow_marker(self):
        self.parts.append(f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                          f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" '
                          f'fill="{self.c["edge"]}"/></marker></defs>')

    def done(self) -> str:
        return "\n".join(self.parts + ["</svg>"]) + "\n"


def gib(x: float) -> str:
    return f"{fmt(x)} GiB"


def ram_rows(arm: dict, mon: dict) -> list[tuple[float, str, bool]]:
    """Host RAM's rows: size, label, and whether the size is a limit rather than a measurement."""
    return [(mon["locked"], "per-layer embedding table, locked", False),
            (arm["experts_ram"], "experts, page-locked", False),
            (arm["cache_gib"], "parked conversations, at most", True)]


W = 480   # both figures' width: at a phone's README width (about 340 px) a 16-unit line is about 11 px


def deployment(theme: dict, arm: dict, mon: dict) -> str:
    c = theme
    g = arm["gpus"]
    off = 100 - arm["resident"]
    desc = (f"Where the service ran in run {RUNS[0]} on {arm['day']}. Clients send requests to server.py, which runs "
            f"{arm['slots']} requests at a time on one Strata {RELEASE} engine. The engine splits the model's "
            f"{g[3]['layers'][1] + 1} layers over four Tesla P100 cards, and a token passes them in turn: "
            + "; ".join(f"GPU {i} runs layers {g[i]['layers'][0]} to {g[i]['layers'][1]} with {gib(g[i]['gib'])} "
                        f"of expert cache and had {gib(mon['used'][i])} in use at most" for i in range(4))
            + f". Each card has {fmt(mon['vram_gib'], 0)} GiB; the memory in use is the most seen in the "
            f"{fmt(mon['minutes'], 0)} minutes of the run. {arm['resident']}% of the experts are on the cards. "
            f"Host RAM, {gib(arm['ram'])}, holds the per-layer embedding table, {gib(mon['locked'])} locked; "
            f"{gib(arm['experts_ram'])} of experts, page-locked: "
            + (f"the {off}% no card holds, and " if off else "")
            + "copies of the experts in the card slots that reading a prompt borrows; and the parked conversations, "
            f"{gib(arm['cache_gib'])} at most. Each card reads RAM over PCIe at {rng(arm['pcie'])} GB/s.")
    s = Svg(W, 608, c, f"Where the service ran: run {RUNS[0]}, {arm['day']}", desc)
    s.arrow_marker()
    # the request path
    s.rect(8, 8, W - 16, 36, c["box"], c["line"])
    s.text(W / 2, 32, f"Clients → server.py: {arm['slots']} requests at a time", 16, anchor="middle", room=W - 32)
    s.line(W / 2, 44, W / 2, 62, c["edge"], 1.5, True)
    # the engine and its four cards, in the order a token passes them
    s.rect(8, 62, W - 16, 326, "none", c["edge"], 8)
    s.text(20, 88, f"Strata {RELEASE}", 18, weight="bold", room=200)
    s.text(W - 20, 88, f"{arm['resident']}% of experts on GPUs", 16, c["muted"], "end", room=240)
    bw = W - 40
    for i in range(4):
        y = 102 + i * 66
        lo, hi = g[i]["layers"]
        s.text(20, y + 14, f"GPU {i}: layers {lo}–{hi}", 16, weight="bold", room=230)
        s.text(W - 20, y + 14, f"peak {fmt(mon['used'][i])} of {fmt(mon['vram_gib'], 0)} GiB", 16, c["muted"], "end",
               room=200)
        used = bw * mon["used"][i] / mon["vram_gib"]
        cache = bw * g[i]["gib"] / mon["vram_gib"]
        s.rect(20, y + 22, bw, 26, c["bg"], c["edge"], 3)
        s.rect(20, y + 22, used, 26, c["fill"], "none", 3)
        s.rect(20, y + 22, cache, 26, c["blue"], "none", 3)
        s.line(20 + used, y + 22, 20 + used, y + 48, c["edge"], 1.5)
        s.text(30, y + 40, f"expert cache {gib(g[i]['gib'])}", 16, c["on"], room=cache - 16)
        if i < 3:
            s.line(W / 2, y + 50, W / 2, y + 64, c["edge"], 1.5, True)
    kx = 20
    for swatch, stroke, label in ((c["blue"], "none", "expert cache"), (c["fill"], c["edge"], "other memory, peak"),
                                  (c["bg"], c["edge"], "not in use")):
        s.rect(kx, 362, 14, 14, swatch, stroke, 2)
        s.text(kx + 20, 374, label, 14, c["muted"])
        kx += 20 + width(label, 14) + 18
    # host RAM
    s.line(W / 2, 388, W / 2, 408, c["edge"], 1.5, dash="4 3")
    s.rect(8, 408, W - 16, 192, c["box"], c["line"])
    s.text(20, 434, f"Host RAM, {gib(arm['ram'])}", 18, weight="bold", room=W - 40)
    s.text(20, 456, f"each card reads it over PCIe at {rng(arm['pcie'])} GB/s", 14, c["muted"], room=W - 40)
    for k, (v, label, limit) in enumerate(ram_rows(arm, mon)):
        y = 466 + k * 43
        s.text(20, y + 16, f"{gib(v)} {label}", 16, room=W - 40)
        s.rect(20, y + 24, bw, 10, c["bg"], c["line"], 3)
        if limit:
            s.rect(20, y + 24, bw * v / arm["ram"], 10, "none", c["orange"], 3, "4 3")
        else:
            s.rect(20, y + 24, bw * v / arm["ram"], 10, c["ram"], c["orange"], 3)
    return s.done()


def groups(sp: dict) -> list[list[tuple[int, float]]]:
    """The first-token times: the two short prompts together, then each long one, shortest first."""
    by_len = sorted(sp["ttft"].values(), key=lambda v: min(p[0] for p in v))
    short = [p for v in by_len[:2] for p in v]
    need(max(p[0] for p in short) < 1000 <= min(p[0] for p in by_len[2]), "two short prompts and two long ones")
    return [short, by_len[2], by_len[3]]


def tokens(v) -> str:
    lo, hi = min(p[0] for p in v), max(p[0] for p in v)
    return f"{lo}–{hi} tokens" if hi < 1000 else (f"{fmt(hi / 1000)}K" if hi < 10000 else f"{fmt(hi / 1000, 0)}K")


def prompt(v) -> str:
    return f"{tokens(v).removesuffix(' tokens')}-token prompt"


def speed(theme: dict, sp: dict, arm: dict) -> str:
    c = theme
    g = groups(sp)
    pts = [p for v in g for p in v]
    title = f"Time to the first token, {arm['quant']} on Strata {RELEASE}, {arm['day']} (runs {', '.join(RUNS)})"
    desc = (f"{title}. One request at a time. A bar is the median of the requests of a prompt length, and its label "
            "the range of all of them: "
            + "; ".join(f"{prompt(v)}s, {rng([p[1] for p in v])} s" for v in g) + ".")
    s = Svg(W, 294, c, title, desc)
    s.text(12, 26, "Seconds to the first token", 18, weight="bold", room=W - 24)
    s.text(12, 48, "one request at a time, by prompt length", 16, c["muted"], room=W - 24)
    L, R, T, step = 12, W - 20, 68, 48
    top = max(p[1] for p in pts)
    tick = next(t for e in range(1, 9) for t in (10 ** e, 2 * 10 ** e, 5 * 10 ** e) if top / t < 6)   # at most 6 ticks
    xmax = tick * (int(top // tick) + 1)
    bottom = T + step * len(g)
    for v in range(0, xmax + 1, tick):
        x = L + (R - L) * v / xmax
        s.line(x, bottom, x, bottom + 5, c["edge"])
        label = f"{v} s"   # centred under its tick, unless that would pass the canvas's side
        s.text(x, bottom + 20, label, 14, c["muted"],
               "start" if v == 0 else "end" if x + width(label, 14) / 2 > W else "middle")
    s.line(L, bottom, R, bottom, c["edge"])
    for k, v in enumerate(g):
        y = T + k * step
        s.text(L, y + 20, prompt(v), 16, room=250)
        s.text(R, y + 20, f"{rng([p[1] for p in v])} s", 16, weight="bold", anchor="end", room=160)
        s.rect(L, y + 28, (R - L) * statistics.median(p[1] for p in v) / xmax, 14, c["blue"], "none", 2)
    s.text(12, 260, "Bar: median request. Numbers: fastest to slowest.", 14, c["muted"], room=W - 24)
    s.text(12, 282, f"{arm['quant']}, Strata {RELEASE}, {arm['day']}; {len(RUNS)} runs", 14, c["muted"], room=W - 24)
    return s.done()


def read_all() -> tuple[dict, dict, dict]:
    arms = [read_arm(tag) for tag in RUNS]
    for key, what in (("day", "day"), ("profile", "profile"), ("config", "config"), ("server", "server.py"),
                      ("load_tool", "serve_load.py"), ("exe", "engine"), ("version", "engine version"),
                      ("ticks", "engine start"), ("args", "engine arguments"), ("env", "engine environment"),
                      ("quant", "model")):
        need(len({a[key] for a in arms}) == 1, f"one {what} in every run")
    for tag in RUNS:
        read_after(tag)
    need(arms[0]["exe"] == ENGINE, f"the engine {ENGINE} that {RELEASE} is named for")
    mon = read_monitor(RUNS[0], run_span(RUNS[0], arms[0]["start"]))
    for i in range(4):
        need(arms[0]["gpus"][i]["gib"] <= mon["used"][i], f"GPU {i}: an expert cache within the memory in use")
        need(mon["used"][i] <= mon["vram_gib"], f"GPU {i}: memory in use within the card")
    need(mon["locked"] + arms[0]["experts_ram"] + arms[0]["cache_gib"] <= arms[0]["ram"], "the RAM's rows within it")
    return arms[0], mon, {**read_speed(), "admit": read_admit(), "burst": read_burst()}


def facts() -> dict[str, str]:
    """What the README says about the runs, as the figures say it."""
    arm, mon, sp = read_all()
    short, mid, long_ = groups(sp)
    admit, burst = sp["admit"], sp["burst"]
    out = {"layers": f"{arm['gpus'][3]['layers'][1] + 1} layers", "resident": f"{arm['resident']}% of the experts",
           "version": f"Strata {RELEASE}", "day": arm["day"],
           **{key: f"{prompt(v)}s {rng([p[1] for p in v])} s" for key, v in (("short", short), ("mid", mid), ("long", long_))},
           "burst": f"the first answer started {rng(burst['first'], 0)} s later and the last {rng(burst['last'], 0)} s later",
           "run 1": f"`{RUNS[0]}`", "run 2": f"`{RUNS[1]}`", "arm": f"`results/{RUNS[0]}-arm.txt`",
           "monitor": f"`results/{RUNS[0]}-monitor.csv`",
           "admit": f"from {rng(admit['before'], 0)} to {rng(admit['during'])} tokens per second each, and the new "
                    f"answer started {rng(admit['first'], 0)} s later"}
    for n, v in sorted(sp["load"].items()):
        first, total, per = zip(*v)
        out[f"{n} clients"] = f"| {n} | {rng(first)} | {rng(total)} | {rng(per)} |"
    return out


def figures() -> dict[str, str]:
    arm, mon, sp = read_all()
    out = {}
    for name, th in THEMES.items():
        suffix = "" if name == "light" else "-dark"
        out[f"deployment{suffix}.svg"] = deployment(th, arm, mon)
        out[f"speed{suffix}.svg"] = speed(th, sp, arm)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed figures instead of writing")
    a = ap.parse_args()
    try:
        figs = figures()
    except (Missing, OSError, KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError) as e:
        print(f"readme_figures: cannot read {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if a.check:
        bad = [n for n, t in figs.items() if not (OUT / n).is_file() or read_text(OUT / n) != t]
        for n in bad:
            print(f"readme_figures: docs/images/{n} is not what the script draws", file=sys.stderr)
        return 1 if bad else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for n, t in figs.items():
        (OUT / n).write_text(t, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
