---
status: accepted
date: 2026-12-20
decision-makers: thc1006
---

# Run Strata 0.2.28 with X3 again, after the whole-benchmark TMMLU+ run

## Context and Problem Statement

[Decision 0010](0010-strata-0.2.28-with-batch-mtp-drafts.md) switched the service to Strata 0.2.28 with the batch slots'
MTP drafts (X3) on 2026-12-09, and the service went back to 0.1.45 with the three fixes the same day. On TMMLU+, with
four samples per item on each, X3 (B) against 0.1.45 (A, the run `runs/final-20261019` of 2026-10-27 to 10-29, before
the fixes) was -1.59 points with a 95% interval of -3.03 to -0.14 (`results/quality-x3-tmmluplus-k4-20261209.txt`):
wholly below 0, which the rule set before that check counts as a drop. It was a second look at the same benchmark, so
the 95% is not exact over both looks.

Three runs followed, each with its plan committed before its first sample; the plans of the last two were published
(PRs #27 and #30, [engine experiments](../engine-experiments.md)). In the last two, A is the service as it ran, 0.1.45
with the fixes.

- 0.2.28 without X3 (C), four samples per item: C - A -1.40 points (-2.80 to +0.004) and B - C -0.19 (-1.49 to
  +1.11). It did not tell whether the drop is 0.2.28's or X3's (`results/quality-n2-tmmluplus-k4-20261210.txt`).
- 16 new samples per item on the 37 items whose answers vary, on A, B and C: the test rejected neither C below A nor
  B below C (`results/quality-src-tmmluplus-20261212.txt`). In an analysis written after the test, B scored 3.21
  points below A on those items, against 11.49 in the samples that showed the drop.
- Over the whole benchmark, with 48 samples per item on those 37 items (16 of them from the run before) and 8 on the
  other 231: B - A was +0.05 points, with a 95% interval of -0.501 to +0.594. By its reading the run does not tell
  whether B is lower, nor whether by more than 0.5 points, a line chosen after the earlier run's samples. In checks
  written after the reading, B's windows on the 37 items differed more than within-item shuffles give (p 0.008, or
  0.058 on the new windows alone); with the window as the unit the interval is -0.68 to +0.78
  (`results/quality-src2-tmmluplus-20261215.txt`).

Decision 0010's speed measurements stand: four users' total +14.2% from 0.2.28 against 0.1.45 with the fixes, and
+14.9% from X3 on top of 0.2.28 (`results/SCREEN-0228b-vs-b.md`, `results/CONFIRM-0228c.md`).

## Considered Options

1. 0.2.28 with X3, as decision 0010 ran it
2. Stay on 0.1.45 with the fixes

## Decision Outcome

Chosen option: 1, the maintainer's decision of 2026-12-20, because several users at once get more tokens per second
and the whole-benchmark run measured B - A on TMMLU+ at +0.05 points, with intervals whose lower ends are -0.50 (the
plan's) and -0.68 (the window as the unit).

The tree, the engine, the config and the repository's changes are decision 0010's: the tree at `e654c3151` in
`~/dev/strata`, run from its `terminal/`, and commits `42e0d34` to `d44ccef`, which this switch restores. The
deployed config gives the engine the arguments and environment of the whole-benchmark run's B arm
(`cfg-x3-qc.json`), but for the paths of the tree and the log.

### Consequences

- Good, because a batch of four users gets more tokens per second.
- Bad, because a long prompt that joins three decoders waits longer for its first token, as decision 0010 measured
  (+10.9% at 16K and +9.8% at 28K from 0.2.28, `results/SCREEN-0228b-vs-b.md`, and 1.6% and 1.4% more from X3), and
  with X3 the longest pause of those decoders while a 28K prompt is read is 24.4% longer (0.55 to 0.69 s;
  `results/CONFIRM-0228c.md`).
- Bad, because the runs do not rule out a TMMLU+ drop of up to 0.50 points by the plan's interval, 0.68 with the
  window as the unit, and they measured TMMLU+ only as the evaluation harness asks it. GPQA Diamond was checked with
  one sample per item against 0.1.45's four: 91.41% against 90.28% (`results/quality-x3-20261209.txt`).
- Bad, because 0.2.28's server still says that the batch slots do not draft (decision 0010; upstream issue #8951).

### Confirmation

`scripts/check-drift.sh` reports no drift and `scripts/check-deployment.sh` no problems, as for decision 0010. The
switch's commands and output are in `results/deploy-0228-x3-20261220.txt`: the service stopped at 19:30:15 and was
active again at 19:42:03, after a start of 663 s, with the engine binary `53a42c67…` and X3's argument and variables.

## More Information

- Rollback: [upgrade runbook](../runbooks/upgrade-strata.md#rollback); the 0.1.45 tree with the fixes is kept at
  `~/dev/strata-0.1.45-fixes`.
