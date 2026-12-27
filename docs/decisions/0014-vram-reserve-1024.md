---
status: accepted
date: 2026-12-27
decision-makers: thc1006
---

# Lower the VRAM reserve from 1536 to 1024 MiB per card

## Context and Problem Statement

The engine puts a card's experts into its cache until all its profiled pairs are there or only the VRAM reserve
(`--vram-reserve-mib`) is left. At 1536 MiB, with the pipelined windows of
[decision 0013](0013-pipelined-windows-with-two-engine-patches.md), the caches of the third and fourth cards held 5962
of their 6656 and 4874 of their 5120 profiled pairs, and 96% of the experts were on the cards
(`results/reserve-20261227-engine.txt`). Under load those two cards kept at least 814 MiB free
(`results/pw-20261226-engine.txt`, a test engine). Should part of that memory hold experts?

## Considered Options

1. Keep 1536 MiB
2. 1024 MiB, the lowest that the preflight accepts

## Decision Outcome

Chosen option: "1024 MiB", because the maintainer wants the cards' free memory to hold experts. It takes 512 MiB from
what the third and fourth cards keep free.

The service was restarted with 1024 MiB on 2026-12-27 and tested while idle. A script outside this repository ran the
steps (`results/reserve-20261227-switch.txt`): ten requests one at a time before and after the restart (five texts of
3000 characters from the engine's docs, each twice, temperature 0, at most 200 tokens, each with its own
`cache_salt`), and after it the four tests of
`bench/pipeline_check.py`, with a soak of 6 minutes.

| | 1536 MiB | 1024 MiB | Files in `results/` |
|---|---|---|---|
| Experts on the cards | 96% | 98% | `reserve-20261227-engine.txt` |
| Profiled pairs on the third and fourth card | 5962 and 4874 | 6217 and 5109 | the same |
| Lowest free MiB per card, `repro` on the service | 830, 1340, 836, 814 (1 round) | 820, 1332, 370, 340 (3 rounds) | `switch-pw-20261227-repro.jsonl`, `reserve-20261227-load.jsonl` |
| Lowest free MiB per card, all four tests | 814, 1322, 836, 814 (test engine: 2 rounds of `repro`, an earlier copy of the script, other texts) | 810, 1320, 326, 306 (service) | `pw-20261226-engine.txt`, `reserve-20261227-load.jsonl` |
| One user's decode, median of the 10 requests | 56.15 tok/s | 56.80 tok/s | `reserve-20261227-speed-*.json` |
| Expert cache hit rate, mean of the 10 requests | 99.87% | 99.96% | the same |

At 1024 MiB the four tests sent 92 requests, cancelled 10 of them themselves, and none of the others failed. The engine
started once, and its log had no error line and no line that says VRAM ran short.

### Consequences

- Good, because the cards hold 490 more profiled pairs, 255 on the third card and 235 on the fourth.
- Neutral, because one user's decode speed showed no difference beyond the spread of the ten requests: 50.9 to 60.2
  tok/s before, on an engine started at 18:03, and 47.8 to 59.3 tok/s after, on a fresh one.
- Bad, because the third and fourth cards fell to 326 and 306 MiB free. The robustness runs require 700 MiB on every
  card (`bench/ab_model_summary.py`, criterion 1), and upstream #2065 reports a hang at 395-538 MiB free (a Windows
  case; whether Linux behaves the same is not verified).
- Bad, because the watchdog does not look for a hung engine: `scripts/strata-health.sh` checks that `/v1/models` answers
  and that the engine process exists.
- Bad, because the tests ran for 15 minutes. How far the free memory falls in longer use is not measured.

### Confirmation

`scripts/check-drift.sh` (the config), and the engine log's line with `1024 MiB reserved`. When memory runs short, the
engine can carry on with less on the card and write a line such as `no VRAM for`, `short of GPU memory` or
`allocation failed`. `bench/pipeline_check.py` does not search for these lines, so search the log after a test.

## More Information

This replaces the part of [decision 0004](0004-iq3-s.md) that kept the reserve at 1536 MiB. To go back, remove
`--reserve-mib 1024` from `config/profile.conf` and follow the rollback in
[Changing the configuration](../runbooks/change-config.md#rollback). Re-evaluate when the engine log shows that VRAM ran
short, or the engine stops answering.
