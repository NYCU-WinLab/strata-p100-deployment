---
status: superseded by 0011   # rolled back on 2026-12-09 (see Confirmation); run again from 2026-12-20 by 0011
date: 2026-12-09
decision-makers: thc1006
---

# Run Strata 0.2.28 with the batch slots' MTP drafts (X3)

## Context and Problem Statement

The service ran Strata 0.1.45 with three upstream fixes ([decision 0009](0009-three-upstream-fixes-on-0.1.45.md)).
v0.2.28 has all three (`git merge-base --is-ancestor`), and it was built here from source for sm_60 in
`~/dev/strata-0.2.28` (engine sha256 `53a42c67…`; the prebuilt package needs a newer driver than the frozen R535).
Four screens of `bench/ab_engine_quiet.sh` measured it on this machine on 2026-12-08 ([engine
experiments](../engine-experiments.md)):

- 0.2.28 against 0.1.45 with the fixes (`results/SCREEN-0228b-vs-b.md`): four users' total +14.2% (32.82 against
  28.73 tok/s); a 16K prompt joining three decoders waits 10.9% longer for its first token (27.76 against 25.03 s), a
  28K prompt 9.8% longer (43.22 against 39.38 s); the decoders' longest gap falls 29.4% and 37.7%. By the first
  plan's rule (no metric worse than B's by more than 5 points plus the spread of B's two runs) 0.2.28 does not go on.
- X3 against 0.2.28 without it (N2), two runs each (`results/CONFIRM-0228c.md`): X3 is `--batch-mtp`,
  `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0`, so the four batch slots draft with the MTP layer too. Four
  users' total +14.9% (37.87 against 32.97 tok/s), decode4's summed rate +10.5%, eval4's wall rate +20.4%; decode4's
  wall rate +7.8%, under the 10% bar of that round's criteria, so X3 was not adopted by them. One user's decode rate,
  +19.6%, comes from answers of other lengths: each X3 run decoded the first two requests within 0.8% of N2's mean.
  The 28K joiner's decoders' longest gap grows by 0.135 s (0.553 to 0.688 s), under the 0.25 s floor.
- X3 answers otherwise than N2: of the 18 requests N2's two runs answer alike, X3 answers 6 differently
  (`results/CONFIRM-0228c.md`). Answers were reported, not judged; the quality check after the switch is under Consequences.

X3 was not measured against 0.1.45 in one call. 0.2.28 runs from `terminal/` of its tree, which changes the paths of
the unit, the scripts and the checks ([upgrade](../runbooks/upgrade-strata.md#what-an-upgrade-to-02x-changes-here)).

## Considered Options

1. 0.2.28 with X3
2. 0.2.28 without X3
3. Stay on 0.1.45 with the fixes

## Decision Outcome

Chosen option: 1, the maintainer's decision of 2026-12-08, against the criteria, which adopted neither 0.2.28 nor X3:
more tokens for several users at once (four users' total +14.2% from 0.2.28 and +14.9% from X3 on top, measured in
different calls) is worth a longer first token for a long prompt that joins busy decoders.

- The deployed config is the one X3's runs used, but for four paths and `"drafting": "mtp"`: `exe`, `cwd`, `log` and
  `--expert-profile` name `~/dev/strata/terminal` (the expert profile is the same file, sha256 `8f59b4aa…`). The engine is the binary those
  runs used.
- `configure_strata_q3.py` writes X3's switches, `STRATA_IO_PREFETCH=0` and `"drafting": "mtp"`, and the preflight
  refuses a config without them. `"drafting": "mtp"` gives the engine the same arguments as Auto, but with Auto 0.2.28
  starts the engine again without a drafter when a card runs out of memory during the load
  (`terminal/serve/server.py`, `nodraft_retry_args`). The preflight also refuses a config that holds a key of 0.2.x
  that changes what the engine runs and that the tool does not follow (`user_args`, `mtp`, `draft_costs`,
  `pool_cores`, `gpu_roles`, `split_fallback`, `gpu_none`, `arch`, `threads`, `batch_telemetry`).
- The unit sets `STRATA_NO_PRESET=1`: 0.2.x would otherwise lay the user's saved tuning over the config at each start,
  after the preflight checked it.

### Consequences

- Good, because a batch of four users gets more tokens per second.
- Bad, because a long prompt that joins three decoders waits longer for its first token (0.2.28: +10.9% at 16K, +9.8%
  at 28K against 0.1.45; X3 adds 1.6% at 16K and 1.4% at 28K against N2), and with X3 the longest pause of those
  decoders while a 28K prompt is read is 24.4% longer than with N2 (0.553 to 0.688 s; `results/CONFIRM-0228c.md`).
- Bad, because the answers change, and the quality check after the switch rules out only a large drop. On the live
  service, one sample per item against 0.1.45's four (`~/dev/p100-q3-eval`, the template's xhigh, no thinking
  budget): GPQA Diamond 91.41% against 90.28% (+1.14 points, 95% interval -2.07 to +4.34), TMMLU+ 91.04% against
  93.19% (-2.15 points, -4.69 to +0.40). Neither meets the rule set before the run ended, a rollback when an interval
  lies wholly below 0 or a difference is below -5 points (`results/quality-x3-20261209.txt`), but a TMMLU+ drop of up
  to 4.7 points is not ruled out.
- Bad, because the runbooks for a rebuild and for the next upgrade still describe the 0.1.45 tree in places.
- Bad, because 0.2.28's server says at each start, and in `/metrics`' `engine.drafting_note`, that the batch slots do
  not draft: it reads `STRATA_PIPED_MTP` from its own environment, not from the config's `env`
  (`results/drafting-note-0228-20261209.txt`). They do: the engine kept 568 of 708 proposals in one X3 phase
  (`results/v28c-x3-1-engine-lines.txt`). Only the note is wrong ([candidates](../upstream/candidates.md), item 7).

### Confirmation

`scripts/check-drift.sh` reports no drift: the tree at `e654c3151`, the engine and config of
`config/deployed-artifacts.sha256`, and the engine's command line and environment as 0.2.28's `server.py` makes them
from the config. `scripts/check-deployment.sh` reports no problems.

The quality check's second step rolled the decision back. On TMMLU+ the maintainer asked for three more samples per
item, so both runs had the same four seeds: X3 scored 91.60% against 0.1.45's 93.19%, B - A -1.59 points with a 95%
interval of -3.03 to -0.14 (`results/quality-x3-tmmluplus-k4-20261209.txt`). That interval lies wholly below 0, which
the rule committed before the run counts as a drop, so on 2026-12-09 the service went back to 0.1.45 with the three
fixes by [Evaluating and upgrading Strata](../runbooks/upgrade-strata.md#rollback). It was a second look at the same
benchmark, so the 95% is not exact over both looks.

To find where the drop comes from, 0.2.28 without X3 ran the same TMMLU+ items with the same four seeds on 2026-12-10,
in place of the service from 00:30 to 06:48 (`results/quality-n2-tmmluplus-k4-20261210.txt`). It scored 91.79%:
against 0.1.45, -1.40 points with a 95% interval of -2.80 to +0.004; X3 against it, -0.19 points, -1.49 to +1.11.
Neither interval lies wholly below 0, so by the reading committed before the run it does not tell where the drop is.

A larger run on the 37 items whose answers varied, 16 new samples per item on each arm, followed on 2026-12-10 to
12-12 and did not tell either ([engine experiments](../engine-experiments.md#result-of-the-run)). On those items
0.2.28 with X3 scored 3.2 points below 0.1.45 with the fixes, against 11.5 in the samples that showed the drop.

A run over the whole benchmark followed on 2026-12-12 to 12-15: 32 more samples per item on those 37 items (48 with
the earlier run's 16) and 8 on the other 231. Over the 268 items, B - A was +0.05 points with a 95% interval of -0.501
to +0.594 ([engine experiments](../engine-experiments.md#result-of-this-run),
`results/quality-src2-tmmluplus-20261215.txt`). The lower end lies just below -0.5, a line chosen after the earlier
run's samples, so by the reading set before this run it does not tell whether B is lower, nor whether by more than
0.5 points. In checks written after the reading, B's windows on the 37 items differed more than within-item shuffles
give (p 0.008, or 0.058 on the new windows alone), which the interval does not count; with the window as the unit it
is -0.68 to +0.78.

## Pros and Cons of the Options

- 0.2.28 with X3: the most tokens per second for several users (four users +14.9% over 0.2.28 without X3); the
  first token of a long prompt that joins decoders comes later, and the answers differ from 0.2.28's without X3.
- 0.2.28 without X3: four users +14.2% over 0.1.45 with the fixes and a shorter longest pause of the decoders while a
  long prompt is read (0.70 to 0.49 s at 16K, 0.76 to 0.47 s at 28K; `results/SCREEN-0228b-vs-b.md`); the first token of
  a long joining prompt comes 9.8–10.9% later. The same work on the layout as option 1.
- 0.1.45 with the fixes: no work, and the shortest first token for a long joining prompt; four users get the least.

## More Information

- Rollback: [upgrade runbook](../runbooks/upgrade-strata.md#rollback); the 0.1.45 tree with the fixes is kept at
  `~/dev/strata-0.1.45-fixes`.
- X34 (X3 with `--pipeline-windows 2`) went on to a confirmation in round 4 (`results/SCREEN-0228d.md`); it needs a
  plan of its own, against X3.
- v0.2.29 skips the PLE row hints of a locked table on both paths
  (`results/pr2918-reduced-20261208.txt`); whether `--no-ple-prefetch` can go is not measured here.
