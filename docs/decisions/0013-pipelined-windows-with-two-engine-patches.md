---
status: accepted
date: 2026-12-26
decision-makers: thc1006
---

# Run two pipelined windows for a request that is alone, with two engine patches

## Context and Problem Statement

With `--pipeline-windows 2` a request that is alone runs two verify windows per card at once, unless it has a penalty.
In the screen of 2026-12-08 it decoded 10.7% faster than without (arm X34, `results/SCREEN-0228d.md`) and was not
adopted then.

On 2026-12-25, on the engine of decision 0012 with `STRATA_PW_WITH_BATCH=1`, the engine stopped in the first round of a
test where a request decodes alone after a prompt has borrowed experts: `verify: timed out at layer 0`
(`results/pw-20261225-old-engine.txt`). With upstream's fix (pull request #9342, also in 0.2.42) the tests passed
(`results/pw-20261225-upstream-fix.jsonl`), and one user decoded at a median 58.75 tok/s against the service's 53.50 (6
requests, `results/pw-20261225-upstream-fix-screen.jsonl`). The first card fell to 48 MiB free, under the 700 MiB the
robustness runs require (`bench/ab_model_summary.py`).

The VRAM goes to captured batch window graphs: one for each layout of slots and draft rows on each card, captured when
first used and then kept, up to 64, a number fixed in the engine. On the service the first card went from 1414 to
878 MiB free as new layouts appeared; the steps that captured no graph took nothing, 25K-token prompts among them
(`results/vram-probe-20261225.jsonl`).

## Considered Options

1. Stay without pipelined windows
2. Upstream's fix for the crash
3. Two patches of this repository: decode serially while experts are lent, and keep fewer batch graphs

## Decision Outcome

Chosen option: "Two patches of this repository", because with them one user decodes faster and the first card keeps
more than 700 MiB free.

[`patches/strata-0.2.28`](../../patches/README.md) 0002 makes the engine ask for the residency of the experts before a
pipelined window: it decodes serially while experts are lent, and captures no further graphs. 0003 adds
`STRATA_BATCH_GRAPH_LIMIT`, set to 8 here, and frees all graphs of a layout it drops.
`tools/configure_strata_q3.py --profile deployed` writes `--pipeline-windows 2`, `STRATA_PW_WITH_BATCH=1` and the limit.

The pass conditions were written on 2026-12-25, before the run (`results/pw-20261226-criteria.txt`; its first line
names that day, for which the run was planned). The run was on 2026-12-26, and all held:

| Condition | Result | File |
|---|---|---|
| No failed request, one engine process, no error line | 80 requests (8 cancelled by the test), none failed, one start, 0 error lines | `results/pw-20261226.jsonl`, `-engine.txt` |
| At least 700 MiB free on every card | lowest 814, 1322, 836 and 814 MiB | `results/pw-20261226-engine.txt` |
| One user's decode at least 5% faster | median 60.25 against 53.80 tok/s (+12.0%), faster on each of 6 requests | `results/pw-20261226-screen.jsonl` |
| Four users' tokens per wall second at most 5% lower | 106.48 against 102.15 (+4.2%, two rounds each); the four engine rates summed -1.1% | `results/pw-20261226-screen.jsonl` |

### Consequences

- Good, because a request that is alone, the usual case here, decoded faster in the test. The requests timed there had
  temperature 0.
- Good, because with expert placement fixed, every missed expert computed on the GPU and `STRATA_IQ_MT_MIN=1`
  (`--adapt-every 0`, `--deterministic`) the pipelined path gave the serial path's answers. Two serial runs of each of
  22 requests were identical. 57 runs on the pipelined path, of the 19 requests without a penalty, returned the same
  text, finish reason and token count: 10,007 verified windows, and 5,537 speculative windows rolled back. Sampled
  requests were among them, one with `min_p` and a seed (`results/exact-20261227*`, arm fixed). Their token ids were the
  same too, except that two runs of the request with a stop string generated 3 more after the first 137 before the stop
  ended them. The condition written before the run asked for identical ids, so by it the arm failed.
- Good, because on the path through the CPU's experts, which the first exact comparison left out, the two paths gave the
  same answer ids too. The pipelined loop has its own code for it (`pump0` in `engine/src/program/generate.cpp`). With
  `STRATA_IQ_MT_MIN=1`, `STRATA_SPEC_FIXED=1`, expert placement fixed and every missed expert computed on the CPU
  (`--adapt-every 0`, `--pcie-frac 0`), two serial runs of each of 13 requests without a penalty were identical, and 39
  runs on the pipelined path returned the same text, finish reason, token count and answer ids: 7,666 verified windows,
  and 4,351 speculative windows rolled back (`results/exact-paths-20261227*`, arm cpu).
- Bad, because the path through the adaptive swaps, where the pipelined loop also has its own code (`pl_adapt`), has no
  exact comparison. With the tier on, `STRATA_IQ_MT_MIN=1` and `--deterministic`, a missed expert goes to the GPU only
  up to the 16 a layer and verify window that the PCIe staging holds (8 a group with two; read from `engine/src/core`
  after the run, not traced). The CPU takes the rest. It did in 36 of the 65 runs, 1 to 28 experts a run. Two serial
  runs of 4 of the 13 requests differed, and two requests whose serial runs agreed had a pipelined run that differed, so
  by the conditions written before the run the arm failed. Compared in pairs within each request afterwards, the 32
  pairs in which neither run used the CPU gave the same answer, 18 of them a serial and a pipelined run (12 pipelined
  runs, all with swaps, 2,461 verified windows), and each of the 41 pairs that differed had a run that used it. That is
  a correlation found after the run, not a trace (`results/exact-paths-20261227*`, arm swap). The two serial runs of a
  request had all the other requests between them. Upstream issue
  [#9547](https://github.com/Niko1221/Strata/issues/9547) reports the same limit and the same sign.
- Good, because the graphs are bounded: in the run of 2026-12-26 they were captured 160 times and dropped 128 times, and
  in the probe's steps after the soak the free memory did not change (`results/pw-20261226-probe.jsonl`).
- Bad, because the engine carries two more patches. 0.2.42 has upstream's fix for the crash, so an upgrade has to merge
  0002 or drop it, and then measure the VRAM again.
- Bad, because a card with every expert in VRAM can have 16 layouts while experts are lent, so it captures some again
  afterwards. The cost of that is not measured.
- Neutral, because an answer can differ from the one without pipelined windows (5 of the 6 decode requests did at
  temperature 0, while two runs without them on two days gave the same six answers:
  `results/pw-20261225-upstream-fix-screen.jsonl`, `results/pw-20261226-screen.jsonl`), and it can differ without them
  too. Two runs of the nine-answer check before the service had the windows agreed on 4
  (`results/switch-salt-20261224-old-*.json`). On one engine with the deployed arithmetic and placement, over 6
  requests, two runs with the windows switched off, with a pipelined run between them, matched for 3, two pipelined runs
  for 2, and a serial and a pipelined run for 2 to 4, depending on which two are paired (`results/exact-20261227*`, arm
  prod).
- Bad, because a request with repetition, frequency or presence penalties decodes serially, and the server adds
  `presence_penalty` 1.5 to a request with thinking off that neither asks for temperature 0 nor sets the field
  (`terminal/serve/server_parts/http_api.py`, `MODEL_CARD_SAMPLING`). How many requests here are of that kind has not
  been counted.
- Bad, because if the new path ends the engine again and again, nothing stops it: the server starts it again, ready
  about 9 minutes later, and gives up only after 3 exits within 600 s (`terminal/serve/server.py`, `CRASH_LOOP_MAX`).
- Bad, because the engine with these patches had run in one test window, with a 6-minute soak, when it was switched to.
- Bad, because the serial path of 0002 has not run: no request decoding alone, the path 0002 changes, found experts
  still lent (the engine names the reason when one does, and no such line appeared; `results/pw-20261226-engine.txt`).
  What the run exercised is the other half: the residency is read anew before the window, so a loan that has ended no
  longer counts.
- The binary is not a full build: the two C++ objects that depend on the patches were compiled and linked with the
  objects of the engine of decision 0012 (`results/build-0228-pw-20261225.txt`).

### Confirmation

`scripts/check-drift.sh` (the tree at `25f6d3d2f`, the engine's sha256, the config), `scripts/check-deployment.sh`,
`bench/switch_check.py outputs` and `salt`, and the engine log's line `--pipeline-windows 2 stays on for the solo path
beside 4 batch slots`. `bench/pipeline_check.py` repeats the requests of the run against a test engine, and
`bench/pipeline_exact.py` compares the token ids of the two decode paths there; an upgrade that keeps the windows runs
it again. The engine prints a line per pipelined request only with `STRATA_DECODE_TIMING=1`, which the test engine had
and the service has not (the variable guards only printing), so on the service the decode speed is what shows that the
windows run. An engine that exited and was started again adds an `engine started:` line to that log, and `the engine had
stopped` to the service's journal (`journalctl -u strata-q3`).

At the switch on 2026-12-27 the start took 538 s and the checks passed (`results/deploy-0228-pw-20261227.txt`). Of the
nine answers, four were the same as before the switch, as many as two runs without pipelined windows had in common
(`results/switch-salt-20261224-old-*.json`, `results/switch-pw-20261227-*`). Three of the four were requests sent alone:
they decoded at 65.4 against 52.7, 74.1 against 56.5 and 72.4 against 60.2 tok/s. `bench/pipeline_check.py repro` passed
on the service, with 814 MiB free at the lowest (`results/switch-pw-20261227-repro.jsonl`).

## More Information

The tree without these two patches is kept at `~/dev/strata-0.2.28-nopw`
([rollback](../runbooks/upgrade-strata.md#the-window-for-a-02x-tree)).
