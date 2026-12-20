# Engine experiments: plan and criteria

Written 2026-10-19 at 04:50, while the first screen (GROUP_SORT) was running and before any of its candidate runs had
been read. The criteria below were fixed then and are not changed after results are seen; a change would be recorded
here with its reason and time.

## What is tested, in order

All arms run on Strata 0.1.45 (commit `477ac13c`, built locally for sm_60) with the deployed configuration, in a
transient unit with the deployed unit's limits (`bench/ab_engine.sh`), and are measured with `bench/engine_screen.py`
(greedy requests: 1.2K / 4K / 16K prompts, one user decoding, four users, a 16K prompt joining three decoders, a
two-turn conversation). Each run's arm record shows its switch was set; switches that act only on some requests must
also show in the engine's lines during the screen (`engaged` in the arms file), else the run is not usable.

| Arm | Change against C0 | Arms file | Targets |
|---|---|---|---|
| C0 | none: 0.1.45 with `STRATA_MMQ_GROUP_SORT=0`, `STRATA_MMQ_RESIDENT_SORT_NE=0` | all | the baseline, run first and last |
| C1 | `STRATA_MMQ_GROUP_SORT=1` (exact by design) | `bench/arms-group-sort.json` | prompt read rate |
| C2 | `--prefill-pipe 768` with the `--prefill 2048` cap | `bench/arms-sched.json` | prompt read rate |
| C3 | `STRATA_PIPED_CONCURRENT=1` | `bench/arms-sched.json` | the decoders' stall while a 16K prompt joins |
| M0 | pull request #2985's tree, `--batch-groups auto` left out (given explicitly, it turns the drafts off), `STRATA_BATCH_SELF_COMMIT=0` | `bench/arms-pmtp.json` | the baseline of M1 |
| M1 | M0 with `--batch-mtp` and `STRATA_PIPED_MTP=1` (M2, `=2`, only if M1 passes) | `bench/arms-pmtp.json` | the four users' rate |

## Criteria (fixed before the results)

A screen (C0, candidates, C0) decides only whether a candidate goes on to a confirmation:
- **Goes on** when its change on a target metric is larger than the spread between the two C0 runs and at least 5% in
  its favour, and no other metric moves against it by more than 5% beyond that spread.
- **Answers:** C1 must answer every request as C0 does (it is exact by design; a difference is a finding and stops
  it). For the others, the number of requests answered differently from C0 is reported, counted only where the two C0
  runs agree with each other.
- A run that is not usable (the summary says why) is measured again; it is not judged.

A confirmation is four fresh runs in the order A, B, B, A, with the same screen, and the switch is adopted when:
- **Speed switches (C1, C2, M1):** the mean of the two B runs is at least 10% better than the mean of the two A runs on
  the target metric, each B run better than each A run, and no other metric worse by more than 5%.
- **Scheduling switch (C3):** the decoders' longest gap while a 16K prompt joins is shorter in both B runs than in both
  A runs, and the makespan of the four requests is at most 5% longer.
- Every run is usable. Winners are then combined and the combination is confirmed the same way.

## Changes to the plan

- 2026-10-19 05:05, after reading the first two runs (c0-1, c1-1) and before c0-2: to save a separate 80-minute run
  (a confirmation's four runs, about 19 minutes each in `results/ab_engine-group-sort-20261019.log`),
  the confirmation of C1 is embedded in the next screen, in the order C0, C1, C2, C3, C1, C0 (tags c0-3, c1-2, c2-1,
  c3-1, c1-3, c0-4). It stays symmetric (C0 first and last, C1 at the second and fifth places), so a drift over the
  run affects both arms alike, and every step is a fresh engine start. The target metric, not defined precisely
  above, is defined here before those runs: for C1 and C2, the engine's prompt read rate at each of the three prompt
  sizes (1.2K, 4K, 16K), compared size by size. C1 is exact by design, so it is adopted when, at every size, both C1
  runs read faster than both C0 runs, the mean gain over the three sizes is at least 5%, its answers equal C0's, and no
  other metric is worse by more than 5%. (The maintainer's guide was "throughput about 10% or more"; 5% is used for an
  exact switch that changes no answer and costs nothing else, and the result is reported against both.) C2 changes
  the prompts' rounding, so it keeps the 10% rule.
- 2026-10-19 08:00, after screen 2: the maintainer decided to adopt the switches that work well, C1 and C3. The two
  together are confirmed against C0 in the order K0, K1, K1, K0 (`bench/arms-combo.json`), and the confirmed
  combination is then deployed.
- 2026-10-19 08:27, before the combination's runs: K1 (C1 and C3) is confirmed against K0 (C0) when every run
  is usable and, in each K1 run against each K0 run:
  - every prompt size is read faster, with a mean gain over the three sizes of at least 5% (C1's rule);
  - the decoders' longest gap while a 16K prompt joins is shorter, and the four requests' makespan at most 5% longer
    (C3's rule);
  - the requests that run alone (the prefill, decode and turns phases) get K0's answers, as both switches left them
    in screen 2. A difference stops the deployment until it is understood.

  The other metrics are reported against K0, among them the joining prompt's TTFT and the four users' rate, which C3
  alone made 11.0% and 5.2% worse. The runs use the phases prefill, decode, four, decode4, eval4, admit, admit28 and
  turns, and screen version 2026-10-19c. Its eval4 asks harder questions, so that the thinking runs to the
  1536-token cap; the first questions ended after 98 to 874 tokens (m0-1 and m1-1 in `results/engine-screen.jsonl`).
- 2026-10-19 10:17, the maintainer: results of a script with a defect are not used. The combination's first run
  (k0-1, k1-1, k1-2; `results/ab_engine-combo-20261019.log`) is therefore set aside. In it the driver failed to read
  K1's `must_not`, which K1 does not have, and took the missing field for no check; it would have taken a missing
  `must` or `env` the same way. K1's `env` and `must` checks did run and pass. k0-2 was interrupted while its engine
  loaded, which showed a second defect: the restore waited 60 s for a reply that could not exist, printing a traceback
  at each poll. Both are fixed and tested (`tests/ab_engine_stubs.sh`, cases 26 and 27), and the confirmation runs
  again as k0-3, k1-3, k1-4, k0-4, with the same arms, screen and criteria.
- 2026-10-20 10:45: the driver read each step's journal lines, the test unit's and the kernel's, with
  `journalctl --after-cursor` and a filter, from a cursor at the journal's last entry. With a filter, systemd 249's
  journalctl skips the first matching line after such a cursor (`results/journalctl-after-cursor-20261020.txt`), so a
  step lost the first of those lines whenever the entry its cursor pointed at was not one of them. Which lines were
  lost cannot be read again without sudo: the system journal holds them. The driver is fixed and tested
  (`tests/ab_engine_stubs.sh`, cases 28 and 29). By the maintainer's rule the results below are not used for a new
  decision, and the two deployed switches (K1) are confirmed again with the fixed driver, on the model that decision
  0004 keeps; that plan is written here before its runs.
- Recorded on 2026-10-29: three commits changed passages written before their runs. The only criterion that changed is
  the reading for the confirmations, which `136470d` made stricter before they ran, as its paragraph ("Written after
  the screen's results, before the confirmations run") says. `f5f147b` (2026-10-20 22:17, after the IQ3_S screen ended
  at 20:57) first recorded the amendment of 17:25, inserting it before the last two items of the 12:10 amendment; no
  commit holds the 17:25 amendment from before the rerun began. `136470d` (22:45) put those two items back above it
  and reworded two sentences of the 17:25 amendment. `7541739` (2026-10-27) added sources to the 05:05 entry, to R's
  paragraph, to the 12:10 amendment's gap item and to the 17:25 amendment's 8 vCPUs, said that the K1 runs' gaps were
  IQ3_XXS's, and removed from the 17:25 amendment the times of a `scripts/test.sh` run and the length of two unit test
  runs, which no file in `results/` holds. The words as they were before the runs are in `8065650` (the 05:05 entry),
  `ca9e84f` (the IQ3_S plan) and `905ce09` (its 12:10 amendment).

## Results

### Screen 1: GROUP_SORT, 04:25-05:23

Three runs, c0-1, c1-1 and c0-2 in that order, each on a fresh engine; all were usable. The two C0 runs differed by
0.23% or less on every metric. Source: `results/SCREEN-group-sort.md`.

| Metric (0.1.45, deployed configuration) | C0 (c0-1, c0-2) | Spread of C0 | C1 (c1-1) | Change |
|---|---:|---:|---:|---:|
| 1.2K prompt: engine read tok/s | 205.40 | 0.1% | 240.70 | +17.2% |
| 4K prompt: engine read tok/s | 390.55 | 0.2% | 431.30 | +10.4% |
| 16K prompt: engine read tok/s | 695.05 | 0.0% | 755.20 | +8.7% |
| 16K prompt alone: TTFT s | 23.09 | 0.0% | 21.26 | -7.9% |
| 1 user: engine decode tok/s | 39.50 | 0.0% | 39.90 | +1.0% |
| 4 users: total tok/s (prompts' reading included) | 30.66 | 0.2% | 33.80 | +10.2% |
| 16K joining 3 decoders: the joiner's TTFT s | 22.51 | 0.1% | 20.56 | -8.6% |
| ... the decoders' longest gap s | 22.69 | 0.1% | 20.76 | -8.5% |
| ... the four requests' makespan s | 61.99 | 0.0% | 60.04 | -3.1% |

C1 answered all 32 requests exactly as C0 did. At start the engine printed "prompt MMQ sorts the full expert groups
(STRATA_MMQ_GROUP_SORT=1): 48 of 48 layers" (`results/c1-1-arm.txt`). C1 went on to its confirmation.

On 0.1.45 the admission stall remains: a 16K prompt joining three decoders got its first token after 22.5 s, and the
decoders waited 22.7 s. On 0.1.43.1 the deployment record measured the joiner's first token at 23.2 s, with the three
decoders stalled for those 23 s (its section 3.2; `results/SUMMARY.md`).

### Screen 2: C1 again, C2, C3, 05:36-07:30

Six runs in this order: c0-3, c1-2, c2-1, c3-1, c1-3, c0-4. All were usable. Source: `results/SCREEN-sched.md`.

| Metric (0.1.45, deployed configuration) | C0 (c0-3, c0-4) | C1 (c1-2, c1-3) | C2 (c2-1) | C3 (c3-1) |
|---|---:|---:|---:|---:|
| 1.2K prompt: engine read tok/s | 205.00 | +18.0% | +9.2% | +0.4% |
| 4K prompt: engine read tok/s | 390.75 | +10.6% | +10.8% | +0.2% |
| 16K prompt: engine read tok/s | 694.70 | +8.9% | +0.2% | +0.4% |
| 1 user: engine decode tok/s | 39.50 | +0.8% | -1.8% | 0.0% |
| 4 users: total tok/s (prompts' reading included) | 30.63 | +10.2% | +16.0% | -5.2% |
| 16K joining 3 decoders: the joiner's TTFT s | 22.51 | -8.9% | -0.1% | +11.0% |
| ... the decoders' longest gap s | 22.69 | -8.8% | -0.1% | -97.8% (0.49 s) |
| ... the four requests' makespan s | 61.88 | -3.2% | -0.7% | -4.5% |

Each switch showed in the engine's lines (`results/<tag>-engine-lines.txt`). C2 read the 1.2K and 4K prompts in 768-
and 1024-token chunks and kept the usual chunks for 16K. C3 read each joining 16K prompt "on a thread of its own"
while the slots decoded 514 and 516 rows.

C1 is confirmed. At every prompt size both C1 runs read faster than both C0 runs (each run's median is in
`results/SCREEN-sched.md`), with a mean gain of 12.5% over the three sizes, above the 5% of its criterion and the
maintainer's 10%. No other metric got worse, and C1 answered as C0 did on the 30 requests that both C0 runs answered
alike (the other two are described below).

By the screen's rule C2 would go on to a confirmation, where its mean gain over the three sizes, 6.7% here, would
have to reach 10%. It answered 18 of the 30 requests otherwise than C0. The maintainer adopted C1 and C3, not C2.

C3 removes the admission stall. While a 16K prompt is read, the decoders' longest gap falls from 22.69 s to 0.49 s. The joining prompt's first
token comes 11.0% later, and four users sent together get 5.2% fewer tokens per second in all. Both costs are above the 5% a screen
allows; the maintainer chose to adopt C3 with them.

C3 answered 11 of the 30 requests otherwise than C0: 7 of the 8 four-user requests and all 4 admission decoders
compared, in the two tests where it read prompts while other requests decoded. The requests that ran alone and the
joining prompts got C0's answers. Upstream's documentation names a cause for this case: while a prompt is read
beside decoding slots, the experts it borrowed from them run on the CPU in the slots' windows, which rounds
differently, and `--no-prefill-borrow` avoids it (0.1.45's `docs/BATCHING.md`, "Exactness"). That was not tested
here.

The two requests left out of these comparisons are two decoders in round 0 of the admission test. Their answers
had 1,226 and 1,260 tokens in c0-3, c1-2 and c2-1, and 1,228 and 1,180 tokens in c1-3 and c0-4, with the same text
within each group (c3-1 gave a third pair). C0 and C1 each gave both pairs, so GROUP_SORT is not the cause. The
screen sent the three decoders at the same instant, and the order of their first tokens varied: in c1-3 and c0-4
the third decoder was first, in the other seven runs of screens 1 and 2 the first or the second
(`decoders_first_token_vs_join_s` in `results/engine-screen.jsonl`). From screen 3 on, requests the screen used to
send at once go out 0.3 s apart, and every answer's text is kept, to see where two answers part.

The remote evaluation ran beside both screens, pinned to CPU 7. The driver records it from screen 2 on: during each
run's screen it used 0 to 2 CPU-seconds (the `beside` lines of `results/<tag>-arm.txt` and
`results/<tag>-after.txt`).

### Screen 3: pull request #2985 (pipelined MTP), 07:44-08:46

Three runs, m0-1, m1-1 and m0-2 in that order, on the pull request's tree (commit `2b7ffada` on 0.1.45, built
locally for sm_60), with M0's configuration from the table of arms. All were usable. The screen was version
2026-10-19b, with the default phases plus decode4 and eval4. The two M0 runs differed by 0.33% or less on every
metric and gave the same 44 answers, character for character. Source: `results/SCREEN-pmtp.md`; the two rows of
tokens per wall second come from `tokens` and `wall_s` of the decode4 and eval4 records in
`results/engine-screen.jsonl`.

| Metric (the pull request's tree) | M0 (m0-1, m0-2) | M1 (m1-1) |
|---|---:|---:|
| 1.2K / 4K / 16K prompt: engine read tok/s | 205.75 / 390.85 / 694.95 | +0.1% / -0.2% / -0.3% |
| 1 user: engine decode tok/s | 39.60 | -0.3% |
| 4 users: total tok/s (prompts' reading included) | 30.70 | +4.8% |
| 4 users decoding, short prompts: each user's engine decode tok/s, summed | 121.33 | +7.8% |
| ... all four's tokens per wall second | 103.80 | +7.3% |
| 4 users, thinking, sampled: each user's engine decode tok/s, summed | 105.10 | +17.1% |
| ... all four's tokens per wall second | 51.13 | +10.3% |
| 16K joining 3 decoders: the joiner's TTFT s | 22.52 | 0.0% |
| ... the decoders' longest gap s | 22.70 | +0.1% |
| ... the four requests' makespan s | 61.99 | -8.9% |

M1's engine printed its plan at start ("the 4 pipelined slot groups draft up to 1 MTP proposal per slot",
`results/m1-1-arm.txt`), and its batch lines show the groups drafting: they kept 54-55% of the MTP proposals in
decode4 and 78% in eval4 (`results/m1-1-engine-lines.txt`).

By the rule fixed before the results, M1 does not go on: its target, the four users' total rate, rose 4.8%, below the
5% a screen asks. That rate includes the reading of the four 1.5K-token prompts, which M1 leaves as it is. With short
prompts, four users got 7.3% more tokens per wall second with greedy decoding and 10.3% more in the evaluation's
sampled thinking mode. The summed per-request decode rates rose 7.8% and 17.1%; that sum counts every request alike,
whatever the length of its answer. No metric was more than 0.3% worse.

M1 answered 3 of the 44 requests otherwise than M0, each late in the answer: a four-user translation from character
486 of 769, and two admission essays from characters 6,829 and 6,617 of about 6,800 (`results/m0-1-texts.jsonl`,
`results/m1-1-texts.jsonl`). Upstream measured the pull request exact with the settings of its "Exactness" section,
which the deployed configuration does not use; with the default settings, it says, outputs drift apart after some
tokens (`docs/BATCHING.md` of the pull request). The pull request is open, not merged (2026-10-19).

### The combination: K0, K1, K1, K0, 11:05-12:39

Four runs in this order: k0-3, k1-3, k1-4, k0-4, with the fixed driver and screen version 2026-10-19c. All were
usable. The first attempt (k0-1, k1-1, k1-2, with k0-2 interrupted) is set aside; see the change to the plan at
10:17. Source: `results/SCREEN-combo.md`.

| Metric (0.1.45, deployed configuration) | K0 (k0-3, k0-4) | K1 (k1-3, k1-4) |
|---|---:|---:|
| 1.2K / 4K / 16K prompt: engine read tok/s | 205.15 / 389.35 / 694.20 | +17.4% / +10.7% / +9.1% |
| 16K prompt alone: TTFT s | 23.13 | -8.3% |
| 1 user: engine decode tok/s | 39.50 | +0.5% |
| 4 users: total tok/s (prompts' reading included) | 30.65 | +2.7% |
| 16K joining 3 decoders: the joiner's TTFT s | 22.54 | +1.1% |
| ... the decoders' longest gap s | 22.73 | 0.55 s |
| ... the four requests' makespan s | 62.01 | -5.6% |
| 28K joining 3 decoders: the joiner's TTFT s | 35.55 | +0.6% |
| ... the decoders' longest gap s | 35.81 | 0.59 s |
| ... the four requests' makespan s | 75.52 | -8.3% |
| 4 users decoding, short prompts: all four's tokens per wall second | 103.44 | +0.4% |

K1 is confirmed by each criterion fixed at 08:27. In each K1 run against each K0 run, every prompt size was read
faster, by 12.2% to 12.6% on average over the three sizes; the decoders' longest gap while a 16K prompt joined was
0.55 s against 22.72 and 22.74 s; and the four requests finished 4.2% to 7.1% sooner. The 16 requests that ran alone
got the answers both K0 runs gave (`results/engine-screen.jsonl`).

The joining prompt's first token comes 1.1% later (C3 alone made it 11.0% later), and four users sent together get
2.7% more tokens per second. eval4 says nothing here: between the two K0 runs, with the same answers but one, its
rates differed by 26.3% (the server's per-request rates, summed) and 11.1% (per wall second), more than between the
arms.

Of the 51 requests both K0 runs answered alike, K1 answered 23 otherwise, all in the phases where requests decode
beside a read (four 8, eval4 3, admit 6, admit28 6), and the two K1 runs answered 19 requests otherwise than each other
(four 4, eval4 4, admit 5, admit28 6, by phase from `results/engine-screen.jsonl`). The two K0 runs differed in one
answer, a sampled eval4 request.

## IQ3_S: decision 0005's switches again, and the next candidates

Written 2026-10-20 at 11:10, before any of these runs, while decision 0004's `ab3-` runs were under way. The criteria
below are fixed now and not changed after results are seen.

These runs follow the `ab3-` runs and use the model decision 0004 keeps. If it keeps IQ3_XXS, this plan is written
again for IQ3_XXS before any run. Every arm runs Strata 0.1.45, the deployed binary (sha256 `00869ac7…`, in the
experiment tree `~/dev/strata-0.1.45`), with GSQ-RCO IQ3_S and the deployed configuration
(`configure_strata_q3.py --profile deployed --model iq3_s`: cuts 13/25/38 and the 6 GiB floors; the ZFS ARC at 2 GiB).
The arms run in `bench/ab_engine.sh`'s transient unit and are measured with `bench/engine_screen.py`, screen version
2026-10-19c, with the phases prefill, decode, four, decode4, eval4, admit, admit28 and turns. Arms file:
`bench/arms-iq3s.json`; configs: `cfg-s-*.json` in the tree.

| Arm | Change against K1 | Exact by its source | Targets |
|---|---|---|---|
| K1 | none: `STRATA_MMQ_GROUP_SORT=1` and `STRATA_PIPED_CONCURRENT=1`, as deployed | - | the baseline |
| K0 | both of decision 0005's switches off | - | decision 0005 again |
| P4 | `STRATA_SIDE_MIXER=2`, `STRATA_FUSE_WAIT=2`, `STRATA_B6_MMVQ_ROWS=1`, `STRATA_GR_UP75=1` | yes: each one's source says its outputs are bitwise the default's | decode rates |
| P6 | P4 with `STRATA_ADAPT_NOWAIT=1` and `STRATA_ADAPT_LAG=2`: 0.2.0-beta's sm_60 set without `STRATA_FUSE_DECODE`, which 0.1.45 does not have | no: the adaptive tier's swaps take effect at other windows | decode rates |
| R | `--vram-reserve-mib 1280` instead of 1536, on every card (the later cards take the first card's reserve) | no: some experts move from the CPU to CUDA2 | decode rates |
| C2 | `--prefill-pipe 768` with the 2048 cap | no | prompt read rate |

R adds about 128 expert slots to CUDA2, which holds 6218 of its layers' 6656 profiled experts at 2.0 MiB a slot (the
08:30 start's engine lines in `results/ab2-iq3s-robust-switch.txt`); the other cards already hold all of theirs.

The order is K0, K1, P4, P6, R, C2, K1, K0, with the tags s-k0-1, s-k1-1, s-p4-1, s-p6-1, s-r-1, s-c2-1, s-k1-2 and
s-k0-2. Every step is a fresh engine start.

Criteria:
- **K1 against K0:** the criteria of 2026-10-19 08:27, with K1's runs at the second and seventh places and K0's at the
  first and last. If K1 fails one of them on IQ3_S, the maintainer decides; the deployed switches stay until then.
- **A candidate goes on** to the confirmation when its change on a target metric is larger than the spread between
  the two K1 runs and at least 5% in its favour, and no other metric moves against it by more than 5% beyond that
  spread. The target metrics of P4, P6 and R are one user's engine decode rate, four users' total rate and four users
  decoding short prompts (all four's tokens per wall second); C2's is the engine's prompt read rate at each of the
  three prompt sizes.
- **Answers:** P4 must give the requests that run alone (the prefill, decode and turns phases) the answers both K1 runs
  give; a difference is a finding and stops it. For every arm, the requests it answers otherwise than K1 are
  reported, counted only where the two K1 runs agree.
- **The confirmation** puts the candidates that went on, together, against K1 in the order A, B, B, A (A = K1). They
  are adopted when every run is usable and, in each B run against each A run, the metrics on which they went on are
  better, with a mean gain of at least 5% when all of them are exact (P4 alone) and at least 10% otherwise; no other
  metric is worse by more than 5%; and, when all of them are exact, the requests that run alone get the A runs'
  answers.
- **C2** changes how prompts are rounded, so the maintainer decides on it with the screen's numbers; it is confirmed
  only if the maintainer adopts it.
- **An adopted R** is deployed only after a robustness run (`bench/ab_model_run.sh <tag> B robustness`) keeps every
  card at least 700 MiB of VRAM free and MemAvailable at or above 6 GiB.
- A run that is not usable is measured again under a new tag; it is not judged.

Amended at 12:10 the same day, before any of these runs, after a review of the plan, the arms file and the driver:
- **What P6 measures.** In 0.1.45, `STRATA_ADAPT_NOWAIT=1` makes the adaptive tier skip its wait, and the lag is then
  never read (`src/program/generate.cpp`, lines 14251 and 15621). With the layer split and the pipelined slot groups,
  either switch also makes every verifier publish every activation (`set_always_publish`, lines 9606-9612). P6 against
  P4 therefore measures `STRATA_ADAPT_NOWAIT=1` with that, not `STRATA_ADAPT_LAG=2`; upstream's P100 gain for the lag
  came from a run without it.
- **Where P4's switches act here.** `STRATA_SIDE_MIXER=2` acts only in one request's windows, not in a batch window
  (`src/core/verify.cpp`, lines 1008-1016). `STRATA_FUSE_WAIT=2` acts only on a stage whose experts are not all
  resident: CUDA2 when decoding (lines 1975-1984). `STRATA_B6_MMVQ_ROWS=1` acts on the Q6_K, Q4_K and IQ4_XS matrices
  this model has, and `STRATA_GR_UP75=1` on windows of three or more tokens. The engine prints no line for any of the
  six; the arm record shows only that the engine has the variables.
- **The spread** that a candidate's change is held against is that metric's own spread between the two K1 runs.
- **eval4's two metrics** are reported but do not stop a candidate: its two K0 runs differed by 26.3% and 11.1% on
  2026-10-19 (`results/SCREEN-combo.md`).
- **The decoders' longest gap** (16K and 28K joining three decoders) counts against a candidate only when it is worse
  by more than 5% beyond the spread and by more than 0.25 s; the K1 runs' gaps on IQ3_XXS were about half a second
  (`results/SCREEN-combo.md`).
- **The phases** are set for every step: `ENGINE_SCREEN_PHASES=prefill,decode,four,decode4,eval4,admit,admit28,turns`.

- **R's arm check** must also show CUDA2's cache above 6300 slots ("CUDA2 runs layers 25-37, expert cache 63xx
  slots"), the reserve's effect where it matters.
- The driver is changed before these runs: it refuses an `args_set` whose other arms hold the flag with different
  values and an `args_add` that repeats a flag the config holds, and it stops before a step when the arms file or a
  config changed since the check at the start.

Amended at 17:25 the same day: the first run of this screen, 16:24-17:19, is not used. During its first two steps,
other work ran on the machine (8 vCPUs, `results/AB-0.1.45-ple-hint.md`):
- during s-k0-1's measurement (16:39-16:51): a run of `scripts/test.sh`, over both decode4 rounds and
  the start of eval4, and a `scripts/check-drift.sh` run, hashes of the CUDA libraries, and scans and removals in /tmp;
- during s-k1-1's (17:05-17:17): two unit test runs, over decode4's second round and eval4, and a
  few shorter commands.

In s-k0-1's first decode4 round, the four users' engine decode rates summed to 102.0 tokens per second, in s-k1-1's
to 108.5 (`results/s-k0-1-screen.txt`, `results/s-k1-1-screen.txt`). The maintainer stopped the screen during s-p4-1's load and chose to run all eight steps
again, in the same order, under the tags s2-k0-1, s2-k1-1, s2-p4-1, s2-p6-1, s2-r-1, s2-c2-1, s2-k1-2 and s2-k0-2.
While they run, nothing else runs on the machine but the remote evaluation's driver, on CPU 7 as before. The criteria
do not change.

### IQ3_S screen: K0, K1, P4, P6, R, C2, K1, K0, 17:28-20:57

The second run of the screen, tags s2-* (the first is not used: see the amendment of 17:25 above). All eight runs are
usable, and every arm record shows the deployed engine, sha256 `00869ac7…` (`results/SCREEN-iq3s.md`, against K1;
`results/SCREEN-iq3s-k1-vs-k0.md`, K1 against K0). The arm records give the experiment tree's commit as `2b7ffada`
with a five-file diff: `~/dev/strata-pr2985` is a copy of the experiment tree whose `.git` file names the same
worktree entry, so git reports the branch the copy checked out.

Against K1, with the spread between the two K1 runs:

| metric | K1 spread | P4 | P6 | R | C2 |
|---|---:|---:|---:|---:|---:|
| 1 user: engine decode tok/s | 1.6% | +5.3% | +6.2% | +3.1% | -0.6% |
| 4 users: total tok/s | 1.3% | +5.8% | +6.2% | +2.3% | +13.7% |
| 4 users decoding short prompts: tokens per wall second | 3.0% | -1.9% | +1.6% | -0.5% | -0.2% |
| 1.2K / 4K / 16K prompt: engine read tok/s | 0.4% / 0.3% / 0.1% | +0.5% / +0.2% / +0.0% | +0.5% / +0.1% / +0.1% | +0.1% / +0.1% / -0.0% | +10.7% / +8.7% / -0.1% |

- **P4 and P6 go on**: on one user's decode and four users' total rate, each gains at least 5% and more than its
  spread, and no other metric moves against them by more than 5% beyond its spread (eval4 is reported only). P4 gives
  K1's answers to all 12 requests that run alone and that the two K1 runs answer alike (the prefill and decode
  phases). The turns phase cannot test this: both K1 runs, and both K0 runs, answered all four of its requests
  differently from each other, where on IQ3_XXS two runs of the same arm gave all four the same answers (k0-3 and
  k0-4, k1-3 and k1-4, m0-1 and m0-2 of 2026-10-19). These counts come from `results/engine-screen.jsonl`.
- **R does not go on**: +3.1% and +2.3% on its target metrics.
- **C2** reads 1.2K and 4K prompts 10.7% and 8.7% faster, and four users get 13.7% more tokens per second; no other
  metric moves against it by more than 5% beyond its spread.
- **Answers**, counted on the 21 requests that the two K1 runs answer alike: P4 answers 3 of them otherwise than K1
  (all in the four phase), P6 5 (four 4, decode 1), R 7 (four 4, decode 3), C2 9 (prefill 2, decode 3, four 4) and K0
  4 (four 4).
- **K1 against K0**, by the criteria of 2026-10-19 08:27: `STRATA_PIPED_CONCURRENT=1` passes: while a 16K prompt joins
  three decoders, their longest gap is 0.72 and 0.83 s in the K1 runs against 23.27 and 23.20 s in the K0 runs, and the
  four requests' makespan is 1.9% shorter (28K: 0.74 against 36.57 s); the joining prompt's first token comes 8.4%
  later (28K: 8.2%). `STRATA_MMQ_GROUP_SORT=1` fails: on IQ3_S, K1 reads prompts at K0's rate (-0.4%, +0.1% and +0.3%
  at 1.2K, 4K and 16K), where on IQ3_XXS the two switches together read them 9-17% faster (`results/SCREEN-combo.md`).
  Four users get 2.1% more tokens per second with K1, and K1 answers 7 of the 24 requests that both K0 runs answer
  alike otherwise than K0, all in the four phase (`results/SCREEN-iq3s-k1-vs-k0.md`). As the criteria of 08:27 judge
  K1 as a whole, K1 fails them, and the plan leaves the decision to the maintainer.

The maintainer decided after these results: P4 and P6 are confirmed together as the plan says (P6's switches against K1, A B B A,
with the 10% threshold, since P6 is not exact); C2 is adopted and confirmed; `STRATA_MMQ_GROUP_SORT=1` stays deployed
(no cost was measured; removing it would take a restart). The confirmations run after the review fixes are verified.

Written after the screen's results, before the confirmations run (first in commit f5f147b, then made stricter after a
review, the same evening): the plan does not say how a candidate that went on on more than one metric is judged, and
of the readings, the strictest for the candidate is taken. Each metric on which it went on must be better in each B run
than in each A run, and on each of them the mean of the B runs must beat the mean of the A runs by the threshold. For
P6's switches these are one user's decode and four users' total rate, with 10%. For C2 they are the read rates of 1.2K
and 4K prompts, with 10%; and, as this file put it for the same switch on 2026-10-19 (screen 2), its mean gain over
the three prompt sizes must reach 10% too. The other criteria of the plan stand.

### The confirmations of P6's switches and C2: how they run

Written 2026-10-29 at 15:50, before any of these runs, after the review fixes were deployed (2026-10-27,
`results/deploy-review-fixes-20261027.txt`) and the local evaluation ended. Both confirmations run in one call of
`bench/ab_engine.sh`, with `bench/arms-iq3s.json`, screen version 2026-10-19c and
`ENGINE_SCREEN_PHASES=prefill,decode,four,decode4,eval4,admit,admit28,turns`, in the order K1, P6, P6, K1, K1, C2, C2,
K1 with the tags cf-k1-1, cf-p6-1, cf-p6-2, cf-k1-2, cf-k1-3, cf-c2-1, cf-c2-2 and cf-k1-4. P6's confirmation is the
first four runs and C2's the last four; each is A, B, B, A with runs of its own, and every step is a fresh engine
start. Before the call, K1's config `cfg-s-k1.json` equals the live config but for exe, cwd and log, the engine in the
experiment tree has the deployed engine's sha256 (`00869ac7…`), and the config tool's dry run on the live config
changes nothing. The criteria are those above. If both are adopted, the combination is confirmed the same way, with
its own arm and a plan written before its runs. While these runs go on, nothing else runs on the machine.

### The confirmations of P6's switches and C2, 15:51-19:20

All eight runs are usable (`results/CONFIRM-iq3s-p6.md`, `results/CONFIRM-iq3s-c2.md`). Neither candidate is adopted,
and the service keeps K1. On each metric a candidate went on with, both of its runs beat both K1 runs, but only C2's
1.2K read rate gains the 10% the plan asks for. Each value is the mean of two runs' medians.

| metric | K1 | candidate | change |
|---|---:|---:|---:|
| P6: 1 user, engine decode tok/s | 44.20 | 46.70 | +5.7% |
| P6: 4 users, total tok/s | 27.27 | 28.17 | +3.3% |
| C2: 1.2K prompt, engine read tok/s | 200.35 | 222.40 | +11.0% |
| C2: 4K prompt, engine read tok/s | 379.00 | 412.60 | +8.9% |

C2 also had to gain 10% over the three prompt sizes. 16K prompts are read at K1's rate (+0.1%), so it gains 6.6%. It
gives four users 15.8% more tokens per second, which is not one of its target metrics. While a 16K prompt joins three
decoders, their longest gap grows by 0.13 s with P6 and 0.09 s with C2, under the 0.25 s the plan counts.

After the last run, the driver started `strata-q3` again, and `scripts/check-drift.sh` reported no drift
(`results/restart-after-confirm-20261029.txt`).

## Three upstream fixes on 0.1.45: plan and criteria

A first version of this plan, with five patches, was written at 20:20 on 2026-12-07 and committed at 20:57. A first
call of the driver started at 20:57 and was interrupted at 21:09, during bp-o-1's load, after a review of the patches;
it wrote no record. This version was written at 21:15, before any measurement; its criteria are not changed after
results are seen. What changed is at the end of this section.

The tree `~/dev/strata-0.1.45-bp` is 0.1.45 (`477ac13cb`) with three upstream commits, applied as
[`patches/README.md`](../patches/README.md) says, which gives the commit `58912b24b64837a9c67d48b565b00166ff1e0c1b`
each time:

| Patch | Upstream commit, first release | What it fixes |
|---|---|---|
| 0001 | `f8ff3420d` (#1503), 0.2.7 | With `--batch` and conversation parking, a park could reuse another conversation's K/V, and the restored conversation then continued from the other one's content |
| 0002 | `adf7324fe` (#4274), 0.2.16 | On sm_60 the `vmad` fallback of `__dp4a` let the compiler give the accumulator the register of an input |
| 0003 | `c08fd2ecc` (#4271 part 1), 0.2.11, without its test file | A streaming client that stopped reading held the engine until TCP gave up; now a write that has not finished after 60 s ends the request |

The deployed service has the conditions of 0001: `"parallel": 4` makes `server.py` pass `--batch 4`, and parking is
on. 0002 changes nothing in the deployed engine's code paths that run: in its sm_60 code no `vmad` of a
`strata_dp4a` chain reads, as its a or b operand, the register that the `vmad` before it wrote
(`bench/vmad_alias_check.py`, `results/vmad-alias-20261207.txt`). 0003 bears on decision 0008's case of a gateway
that vanishes during a stream.

Arms, in `bench/arms-bp.json`, both with the deployed config but for exe, cwd and log, written by
`bench/make_engine_configs.py ~/dev/strata-0.1.45-bp cfg-bp-b: cfg-bp-o@engine-cuda12-o:`, and both under the
backport tree's `serve/server.py` (0003 is the only change there, a socket timeout that the screen does not reach):

| Arm | Engine |
|---|---|
| O | the deployed engine, copied with `libstrata_kq.so` and `BUILD.json` from `~/dev/strata/engine-cuda12/` to the tree's `engine-cuda12-o/` (sha256 of the copies and the originals: `results/vmad-alias-20261207.txt`) |
| B | the backport tree's engine, built by `bench/build-engine.sh` (`results/vmad-alias-20261207.txt`) |

The order is O, B, B, O with the tags bp-o-1, bp-b-1, bp-b-2 and bp-o-2, in one call of `bench/ab_engine.sh`, screen
version 2026-10-19c, `ENGINE_SCREEN_PHASES=prefill,decode,four,decode4,eval4,admit,admit28,turns`. The gateway's
socket and the watchdog's timer are stopped during the call, so that only the screen reaches the test engine, and
started again after it. The numbers come from
`python3 -B bench/ab_engine_summary.py --arms bench/arms-bp.json --baseline O bp-o-1 bp-b-1 bp-b-2 bp-o-2`.

B is adopted when all of these hold:
- every run is usable, and each run's arm record shows its arm's engine: sha256 `00869ac7…` for O, and for B the
  sha256 that `results/vmad-alias-20261207.txt` gives for B's build;
- B's engine has no `vmad` chain whose next instruction reads the register the one before it wrote, by
  `bench/vmad_alias_check.py`;
- on each metric of the screen, the mean of B's runs is not worse than the mean of O's by more than 5 percentage
  points plus the spread between O's two runs, in percent (eval4 is reported only, and the decoders' longest gap counts
  as in the IQ3_S screen above);
- the requests of the prefill and decode phases get, in both B runs, the answers that both O runs give, where the two
  O runs agree. The turns phase is left out: on IQ3_S, two runs of the same engine answered all four of its requests
  differently (the IQ3_S screen above). 0001 and 0003 cannot change the answer of a request that runs alone, and
  0002 changes no result of a `vmad` chain that shares no register, so a difference is a finding and stops B.

The fixes are not adopted for speed, so no gain is asked for. If B is adopted, it is deployed by the upgrade runbook's
step 6, with the backport commit as the pin.

What changed from the first version:
- It had two more patches: upstream `01e404c14` (#2526: an idle batch slot's conversation is parked before an
  admission overwrites it), and the helper `checkpoint_failure_is_survivable()` of #3350, which `01e404c14` calls and
  0.1.45 does not have. A review found that #2526 parks nothing on this service: `park_slot` returns when MTP is on and
  batch MTP is off (the `use_mtp && !batch_mtp` test in `src/program/generate.cpp`), and here `--mtp` is set while
  `STRATA_BATCH_MTP=0` and no `--batch-mtp` is given. Its other part, at an admission, only changes which parked
  conversations the cache drops, and upstream corrected it later (`cea3ed40d`). Both are left out.
- The patches no longer hold the authors' email addresses, and the committer is fixed without one, so the commit is
  `58912b24…`, not the first version's.
- The criteria now name each arm's engine and the summary command, say what "5% beyond the spread" means and why the
  turns phase is left out, and the `vmad` check has a script and a result file.

### The backport's runs, 21:40-00:05

The call of 21:40 ran bp-o-1, bp-b-1 and bp-b-2. During bp-o-2's load, at 23:05, the session that had started the call
ended and took the driver with it, before it started strata-q3 again. The service stayed stopped until a start by hand
at 23:32:04, which was ready at 23:40:00 (`results/strata-q3-journal-20261207.txt`). bp-o-2 had written no record, and
ran in a second call from 23:40 (`results/ab_engine-backports-20261207.log`, `results/AB-backports-0.1.45.md`). All four
runs are usable, and each ran its arm's engine: `00869ac7…` for O, `89482452…` for B
(`results/vmad-alias-20261207.txt`). B is adopted:

- B's engine has no aliased `vmad` link (`results/vmad-alias-20261207.txt`).
- No metric is worse with B by more than 5 points plus O's spread. The largest losses are one user's decode rate,
  -0.9% (O's spread 0.4%), and the four requests' makespan while a 16K prompt joins, +2.2% (O's spread 1.1%). Four
  users get 3.8% more tokens per second, which no criterion asks for.
- The 12 requests of the prefill and decode phases get the same answers in all four runs. Of the 20 requests on which
  O's two runs agree, B's answers differ from O's on 3, all in the four phase; on one of them (`f03`) B's two runs
  agree with each other. O's two runs differ from each other on 32 of the 52 requests.
- No request of the screen reaches what the three fixes change: no conversation was restored, so no park reused K/V
  (`results/park-reuse-scan-bp-20261208.txt`: 0 restores, 22 give-backs and 73 parks in B's runs), no stream stalled,
  and neither engine has an aliased `vmad` chain. The A/B shows only that the patches change nothing else it
  measures; the conversation cache's unit test passes with 0001's new cases
  (`results/conversation-cache-test-20261208.txt`).

## Strata 0.2.28 on this machine: plan and criteria

Written 2026-12-08 at 02:26, before any of these runs. The criteria are not changed after results are seen.

0.2.28 (`e654c3151`, engine 0.1.75.0) is built here from source by `bench/build-engine.sh` in `~/dev/strata-0.2.28`
(engine sha256 `53a42c67…`), with CUDA 12.9 for sm_60 and `-DSTRATA_EXPERIMENTAL_SM60=ON`, under an account limit lifted
to 12 GiB (twice the build was killed at 6 GiB in `native_mmvq.cu`). Its server and venv are the release's
(`terminal/serve/server.py`, `terminal/.venv` from `terminal/requirements.txt`). Upstream ships no package for this
driver (535.230.02; its CUDA 12 package needs 575.51), has no 4×P100 numbers of its own, and changed the P100 prompt
path in 0.2.14 and removed llama.cpp's MMQ in 0.2.16, so `STRATA_MMQ_GROUP_SORT` does nothing there.

Arms, in `bench/arms-0228.json`, with the deployed config but for exe, cwd and log
(`bench/make_engine_configs.py ~/dev/strata-0.2.28/terminal cfg-n: cfg-nd:STRATA_ADAPT_NOWAIT=1`), in the tree
`~/dev/strata-0.2.28/terminal`, with `AB_ENGINE_PY` its venv's python:

| Arm | Change |
|---|---|
| N | none: the deployed config and environment, `STRATA_ADAPT_NOWAIT=0` as deployed |
| ND | `STRATA_ADAPT_NOWAIT=1`, the value of 0.2.28's sm_60 defaults, which a set variable overrides (`engine/src/core/nv_defaults.cpp`) |

The order is N, ND, ND, N with the tags v28-n-1, v28-nd-1, v28-nd-2 and v28-n-2, in one call of
`bench/ab_engine_quiet.sh`, started apart from the session, screen version 2026-10-19c and the same phases as the
backport A/B. The baseline is B's two runs of 2026-12-07 (bp-b-1, bp-b-2), the engine that is deployed since 02:16 with
the same config: one tree per call, so the deployed engine cannot alternate with 0.2.28 in one call. The numbers come
from `python3 -B bench/ab_engine_summary.py --baseline B bp-b-1 bp-b-2 v28-n-1 v28-nd-1 v28-nd-2 v28-n-2`.

This screen decides only whether an upgrade to 0.2.28 is worth its work (the new layout breaks the unit, the preflight,
the config tool and the rebuild runbook). A 0.2.28 arm goes on when:
- its runs are usable and loaded on this driver;
- on one user's engine decode rate, four users' total rate, or a prompt read rate, its mean beats B's by at least 10 %;
- and no metric is worse than B's by more than 5 points plus the spread of B's two runs.
Answers are reported, not judged: 0.2.28's kernels differ, so the same tokens are not expected. If an arm goes on, a
quality check and a plan for the upgrade come before any decision.

Amended at 02:53 the same day, while v28-n-1 was being measured. At 02:47 its first records had been looked at: its
prompt read rates were about 2% above B's at 1.2K and 4K, the same at 16K, and one user's decode was B's. The rule
below follows the precedent, not those numbers. From 02:50 to 02:52, two unit test runs (`tests/test_engine_screen.py` and
`tests/test_ab_engine_summary.py`, about 40 s of CPU at nice 19) ran on the machine during v28-n-1's screen. As with
the first IQ3_S screen of 2026-10-20, that run is not used: N's two runs are v28-n-2 and v28-n-3, the latter in a
second call after this one. The criteria do not change.

### The first 0.2.28 call is stopped; a second screen

Written 2026-12-08 at 03:05, before any run of this second screen; its criteria are not changed after results are seen.

The call of 02:27 was stopped at 03:02, during v28-nd-1's load. In v28-n-1, `STRATA_PIPED_CONCURRENT=1` did not act:
0.2.x turns the file tier's io prefetch on by default on Linux, and the concurrent read refuses to run beside an expert
source that stages its blobs (`results/v28-n-1-arm.txt`, line 131; `engine/src/program/generate.cpp:9093-9120` and
`engine/include/strata/program/batch_read.hpp:50-51` at v0.2.28). While a 16K or 28K prompt joined three decoders,
they stopped for 23.1 and 36.4 s (`results/v28-n-1-screen.txt`), as without the switch on 0.1.45. The arms of
`bench/arms-0228.json` did not test what is deployed, so none of their runs is used.

The second screen runs in one call of `bench/ab_engine_quiet.sh`, in `~/dev/strata-0.2.28/terminal`, with the arms of
`bench/arms-0228b.json`. Every arm has `STRATA_IO_PREFETCH=0`, must not print "STRATA_PIPED_CONCURRENT is off beside"
and must show a read on a thread of its own:

| Arm | Change against N2 | Targets |
|---|---|---|
| N2 | none: the deployed config, `STRATA_IO_PREFETCH=0` | the baseline, first and last |
| X1 | `STRATA_ADAPT_NOWAIT=1` (0.2.28's sm_60 default, not exact) | one user's decode, four users' total |
| X2 | `STRATA_DOWN_WS=1`, `STRATA_PATTN_SM60=1` (exact by their sources) | one user's decode, prompt read rates |
| X3 | `--batch-mtp`, `STRATA_PIPED_MTP=1`, `STRATA_BATCH_SELF_COMMIT=0` (drafts for the batch slots) | decode4 and eval4, both rates, four users' total |
| X4 | `--pipeline-windows 2`, `STRATA_PW_WITH_BATCH=1` (the stages overlap for a lone request; not exact) | one user's decode |
| X5 | `"parallel": 8` (8 slots, 4 groups of 2) | decode8, both rates |

The order is N2, X1, X2, X3, X4, X5, N2 with the tags v28b-n2-1, v28b-x1-1, v28b-x2-1, v28b-x3-1, v28b-x4-1,
v28b-x5-1 and v28b-n2-2, screen version 2026-10-19c, with the phases of the backport A/B and `decode8`
(eight users at once, two rounds of the eight essays of decode4). `decode8` is new; B's runs do not have it.

Criteria, as in the IQ3_S screen of 2026-10-20 (`python3 -B bench/ab_engine_summary.py --arms bench/arms-0228b.json
--baseline N2 v28b-n2-1 ... v28b-n2-2`):
- **A candidate goes on** to a confirmation when on a target metric its change against N2 is larger than N2's spread
  and at least 5 % in its favour, and no other metric moves against it by more than 5 points beyond that metric's
  spread. For X5, one user's decode and the 4-user metrics are reported and may be worse, since 8 slots take VRAM from
  the expert cache; the maintainer decides on X5 with those numbers.
- **Answers:** X2 must give the prefill and decode requests that both N2 runs answer alike the same answers; a
  difference stops it. For the others, the differences are reported.
- **0.2.28 itself** (N2 against B's runs bp-b-1 and bp-b-2 of 2026-12-07): reported with the rule of the first plan
  above (10 % on a target metric, no metric worse by more than 5 points beyond B's spread), across calls.

### The second 0.2.28 screen, 03:26-06:28

All seven runs are usable (`results/SCREEN-0228b.md`, driver log `results/ab_engine-0228b-20261208.log`). In each,
the arm check passed, the engine read 31 prompts on a thread of its own, and `/metrics` counted the 69 requests sent.
The service was back at 06:37 and `scripts/check-drift.sh` reported no drift.

Against N2 (mean of v28b-n2-1 and v28b-n2-2; each candidate has one run):

| metric | N2 | X1 | X2 | X3 | X4 | X5 |
|---|---:|---:|---:|---:|---:|---:|
| 1.2K prompt, engine read tok/s | 204.65 | +0.2% | +0.3% | +0.0% | -0.1% | -0.1% |
| 16K prompt, engine read tok/s | 683.30 | -0.2% | +1.4% | -0.1% | -0.2% | -0.4% |
| 1 user, engine decode tok/s | 44.00 | +3.0% | +0.2% | +20.0% | +35.2% | -7.5% |
| 4 users, total tok/s | 32.82 | +5.0% | +0.5% | +19.5% | +5.6% | +6.5% |
| decode4, summed engine decode tok/s | 112.97 | +0.6% | -0.2% | +10.1% | -2.9% | -5.6% |
| decode4, tokens per wall second | 100.09 | +3.4% | +1.1% | +6.3% | -2.5% | -9.5% |
| decode8, summed engine decode tok/s | 226.40 | +0.2% | +0.5% | +10.2% | +0.0% | -21.6% |
| decode8, tokens per wall second | 103.97 | +0.7% | -0.2% | +9.5% | -0.1% | +49.4% |
| eval4, tokens per wall second | 98.37 | +0.5% | +0.7% | +18.6% | -1.3% | -1.5% |
| 16K joining 3 decoders, TTFT s | 27.76 | -0.1% | -1.4% | +1.5% | -3.7% | -0.2% |
| ... the decoders' longest gap s | 0.49 | +2.5% | -0.5% | +32.0% | +16.8% | +4.6% |
| 28K joining 3 decoders, TTFT s | 43.22 | +0.2% | -0.9% | - | -2.9% | +0.3% |
| ... the decoders' longest gap s | 0.47 | +13.7% | +6.3% | - | +44.2% | +10.5% |

N2's own spread was 0.3% on four users' total, 0.5% on one user's decode, 3.6% on decode4's wall rate, 29.4% on the
16K gap and 12.6% on the 28K gap. eval4's summed engine rate is missing for every 0.2.28 run: its server gives no
`predicted_per_second` for those sampled thinking requests, so the records have no engine decode rate; the wall rate
is there.

One user's decode rate is the median of three requests, and here it moved with the answers more than with the
engine. N2's two runs gave the same three answers (319, 512 and 253 tokens, at 43.9-44.1, 52.4-53.0 and 40.4 tok/s);
X1, X3 and X4 gave none of them (`results/engine-screen.jsonl`, phase decode). X3 wrote the first two at N2's rates
(318 tokens at 44.2, 512 at 52.8) and the third to 512 tokens at 54.2 tok/s where N2 stopped at 253, so its median moved
from the first request to the second: its +20.0% is that answer, not a faster engine, as upstream's measurements of
`STRATA_PIPED_MTP` lead one to expect for one stream (`docs/BATCHING.md` at v0.2.28). X4 is faster on the two requests
that compare best: 48.6 against 44.0 tok/s (+10.5%, 286 against 319 tokens) and 59.5 against 52.7 tok/s (+12.9%, 512
tokens each); its +35.2% includes the third answer too. The phases with several users send 4 to 16 requests a run, and
N2's own two runs answered many of them differently (all 8 of decode4, all 16 of decode8, 3 of 8 in four), so their
rates average over the answers.

The plan's criteria say "as in the IQ3_S screen of 2026-10-20" and then state the 5-point rule without that screen's
floor of 0.25 s on the decoders' gap. Where a plan can be read two ways, the strictest reading for the candidate is
taken, as on 2026-10-29. Verdicts:
- **X1** goes on: four users' total +5.0% (34.47 against 32.82 tok/s). Nothing moves against it by more than 5 points
  beyond its spread (the 28K gap: +13.7% against a spread of 12.6%).
- **X2** does not go on: its largest gain is +1.4%. Its prefill and decode answers are N2's on every request both N2
  runs answer alike.
- **X3** goes on: four users' total +19.5%, decode4 +10.1% (summed) and +6.3% (wall), eval4's wall rate +18.6%. The
  16K gap is +32.0% against a spread of 29.4%. Both of its admit28 rounds were not as designed: the decoders finished
  their essays before the 28K joiner's first token. Its 28K metrics are measured in the next call.
- **X4** does not go on. One user decodes at 59.50 tok/s (+35.2%; +10.5% and +12.9% request by request, above), but the decoders' longest gap while a 28K prompt
  joins grows from 0.475 to 0.685 s (+44.2%, 31.6 points beyond the spread). With the IQ3_S screen's floor it would
  go on, since the gap grows by 0.21 s.
- **X5** is the maintainer's: eight users get +49.4% tokens per wall second (155.32 against 103.97), one user -7.5%,
  decode4's wall rate -9.5%.

**0.2.28 itself** (`results/SCREEN-0228b-vs-b.md`: N2 against the deployed engine's runs bp-b-1 and bp-b-2, on the
phases both calls ran) does not go on under the rule of the first plan. Four users' total gains 14.2% (32.82 against
28.73 tok/s), which meets the 10% bar, but a 16K prompt joining three decoders waits 10.9% longer for its first
token (27.76 against 25.03 s) and a 28K prompt 9.8% longer (43.22 against 39.38 s), more than 5 points beyond B's
spreads (0.3% and 0.1%). The decoders get more of the time: their longest gap falls 29.4% and 37.7%, they stream 72%
and 74% more chunks while the joiner is read (16K: 657.5 against 382.8 per round; 28K: 884.0 against 506.8, from the
records' `decoder_chunks_during`), and the four requests end 4.8% and 4.9% sooner. Prompt reads are 0.5-2.6% faster
and one user's decode is the same (-0.2%). Whether that trade suits this service is the maintainer's decision.

### Round 3 on 0.2.28: plan and criteria

Written 2026-12-08 at 07:23, after the second screen's results and before any of these runs. The criteria are not
changed after results are seen.

The screen goes to version 2026-12-08a: the admission phases send their joiner 8 s after the decoders, not 20 s, so
that decoders as fast as X3's are still decoding when a 28K joiner gets its first token. Every run of this call uses
the new version, so none is compared with an earlier call.

One call of `bench/ab_engine_quiet.sh` with `bench/arms-0228c.json`, in `~/dev/strata-0.2.28/terminal`, with
`ENGINE_SCREEN_PHASES=prefill,decode,four,decode4,decode8,eval4,admit,admit28,turns`, in the order N2, X3, X34, X1,
X1, X34, X3, N2 with the tags v28c-n2-1, v28c-x3-1, v28c-x34-1, v28c-x1-1, v28c-x1-2, v28c-x34-2, v28c-x3-2 and
v28c-n2-2. N2, X1 and X3 are the second screen's arms. X34 is X3 with X4's `--pipeline-windows 2` and
`STRATA_PW_WITH_BATCH=1` (`cfg-x34.json`); it is added after X4's numbers were seen, and is judged by the rule below
with the gap counted as in the second screen, without a floor.

Criteria, as in the confirmations of 2026-10-29 (`python3 -B bench/ab_engine_summary.py --arms bench/arms-0228c.json
--baseline N2 v28c-...`):
- **X1 and X3** are adopted for an upgrade to 0.2.28 when every run is usable and, on each metric they went on with
  (X1: four users' total; X3: four users' total, decode4's two rates, eval4's wall rate), each of their runs beats
  each N2 run and their mean beats N2's mean by at least 10% (neither is exact); and no other metric is worse than
  N2's mean by more than 5%, the decoders' longest gap only when it is also worse by more than 0.25 s.
- **X34** is adopted under the same rule, on X3's metrics and one user's engine decode rate, with the decoders'
  longest gap counted like every other metric (worse by more than 5% stops it).
- An admission metric counts only from rounds that ran as designed; an arm with no such round in a phase is not
  adopted.
- A run that is not usable is measured again under a new tag; it is not judged.
- An adopted arm goes to a quality check before any decision on the upgrade. The MTP depth (`--spec`,
  `--spec-min-p`) is swept after this call, on the arm that is adopted (N2 if none), with a plan written before it.

Note written 2026-12-08 at 07:52, while round 3 runs and before any of its records was looked at. The criteria above
stand and give the verdicts. One user's decode rate comes from the same three deterministic requests as in the second
screen, so an arm that answers them otherwise than N2 can move it by 20% or more without being faster (above). A
verdict that turns on that metric, for or against an arm, is reported as such, and the one-user rate is measured again
in round 4 with twelve requests before the maintainer decides.

### Round 4 on 0.2.28: draft depth and one user, plan and criteria

Written 2026-12-08 at 07:52, before round 3's results were seen and before any of these runs. The criteria are not
changed after results are seen.

Every arm has X3's switches (`--batch-mtp`, `STRATA_PIPED_MTP=1`, `STRATA_BATCH_SELF_COMMIT=0`), the arm with gains for
several users in the second screen. One request runs on the solo path, where X3 decoded the requests it answered as N2
did at N2's rates (above). The arms run in one call of `bench/ab_engine_quiet.sh` with `bench/arms-0228d.json`, which a
script starts once round 3's call has ended with exit 0 (no one is at the machine): screen version 2026-12-08a,
`screen_n` 12 (twelve decode requests), `ENGINE_SCREEN_PHASES=decode,four,decode4,eval4,admit,admit28` (draft depth
does not change how a prompt is read alone, and the eight-user phase queues on four slots).

| Arm | Change against X3 | Targets |
|---|---|---|
| X3 | none: `--spec 4`, `--spec-min-p 0.5`, `STRATA_PIPED_MTP=1` | the baseline, first and last |
| P2 | `STRATA_PIPED_MTP=2`: up to two proposals per batch slot and window | decode4's two rates, four users' total |
| S3 | `--spec 3`: solo windows of up to 3 tokens | one user's decode |
| S6 | `--spec 6` | one user's decode |
| M3 | `--spec-min-p 0.3`: drafts go on at lower confidence | one user's decode |
| M7 | `--spec-min-p 0.7` | one user's decode |
| X34 | X3 with `--pipeline-windows 2` and `STRATA_PW_WITH_BATCH=1` (round 3's X34) | one user's decode |

`STRATA_PIPED_MTP=3` is left out: on both of upstream's boxes it lost to `=1` at four streams (`docs/BATCHING.md`). The
order is X3, P2, S3, S6, X34, M3, M7, X3 with the tags v28d-x3-1, v28d-p2-1, v28d-s3-1, v28d-s6-1, v28d-x34-1,
v28d-m3-1, v28d-m7-1 and v28d-x3-2. Each arm's check must show its setting in the engine's start-up lines.

Criteria (`python3 -B bench/ab_engine_summary.py --arms bench/arms-0228d.json --baseline X3 v28d-...`):
- **A candidate goes on** to a confirmation when on a target metric its change against X3 is larger than X3's spread
  and at least 5% in its favour, and no other metric moves against it by more than 5 points beyond that metric's spread
  (the decoders' gap without a floor, as in the second screen).
- **One user's decode** must also be faster request by request: in at least 9 of the 12 decode requests, the arm's
  engine rate beats the mean of X3's two runs on the same request (computed from `results/engine-screen.jsonl`). Below
  9 of 12 it does not go on on that metric.
- Answers are reported, not judged.
- A run that is not usable is measured again under a new tag; it is not judged. A confirmation, and the quality check
  of an adopted arm, get a plan of their own, written before their runs.

### Round 3 on 0.2.28, 07:23-11:15

All eight runs are usable (`results/CONFIRM-0228c.md`, driver log `results/ab_engine-0228c-20261208.log`). In each,
the arm check passed, the engine read 31 prompts on a thread of its own, `/metrics` counted the 69 requests sent, and
every admission round ran as designed. The log has strata-q3 active again at 11:15:30.

Against N2 (mean of v28c-n2-1 and v28c-n2-2; each change is the mean of the arm's two runs, with each run's change in
brackets where the verdict uses them):

| metric | N2 | X1 | X3 | X34 |
|---|---:|---:|---:|---:|
| 4 users, total tok/s | 32.97 | +8.1% (+9.4, +6.9) | +14.9% (+12.5, +17.3) | +15.1% (+14.3, +15.8) |
| decode4, summed engine decode tok/s | 112.78 | -1.1% | +10.5% (+10.8, +10.2) | +8.9% (+8.1, +9.7) |
| decode4, tokens per wall second | 99.12 | +2.7% | +7.8% (+9.2, +6.4) | +8.4% (+8.6, +8.2) |
| decode8, summed engine decode tok/s | 227.62 | -0.9% | +10.3% | +9.6% |
| decode8, tokens per wall second | 102.90 | +2.9% | +11.4% | +10.1% |
| eval4, tokens per wall second | 98.68 | -2.2% | +20.4% (+23.1, +17.7) | +15.8% (+12.7, +18.8) |
| 1 user, engine decode tok/s | 44.05 | +19.4% | +19.6% | +32.6% |
| 16K joining 3 decoders, TTFT s | 27.61 | +0.1% | +1.6% | -0.9% |
| ... the decoders' longest gap s | 0.57 | -11.4% | +0.0% | +15.3% |
| 28K joining 3 decoders, TTFT s | 43.06 | -0.1% | +1.4% | -0.7% |
| ... the decoders' longest gap s | 0.55 | +3.2% | +24.4% | +35.3% |
| ... the four requests' makespan s | 72.83 | -0.5% | -8.5% | -7.8% |

The three prompt reads and the 16K prompt alone are within 0.3% of N2 for every arm. N2's own spread was 0.7% on four
users' total, 1.5% on decode4's wall rate, 3.8% on eval4's wall rate, 27.1% on the 16K gap and 2.7% on the 28K gap.

One user's rate is again set by the answers (`results/engine-screen.jsonl`, phase decode). N2's two runs answered the
three requests with 319, 512 and 253 tokens, at 44.0-44.1, 52.6-53.1 and 40.4-40.5 tok/s. Every other arm answered all
three otherwise (`text_sha`); X3 gave the same three answers in both runs, as N2 did. Each run of X1 and X3 decoded the
first two within 2.4% of N2's mean (X3: 318 and 512 tokens at 44.3-44.4 and 52.5-52.9 tok/s, +0.7% and -0.3% on the
means) and wrote 512 tokens for the third, so their median moved to the second request. X34 is faster on the first two:
48.45 against 44.05 tok/s (+10.0%, 263 against 319 tokens) and 58.60 against 52.85 (+10.9%, 512 tokens each), as X4 was
in the second screen. No verdict below turns on this metric.

Verdicts by the round's criteria:
- **X1** is not adopted. Both runs beat both N2 runs on four users' total, but by 8.1% on the mean (35.64 against 32.97
  tok/s), under the 10% bar.
- **X3** is not adopted. Both runs beat both N2 runs on all four of its metrics. Three gain more than 10%: four users'
  total +14.9% (37.87 against 32.97), decode4's summed rate +10.5% and eval4's wall rate +20.4% (118.83 against 98.68).
  decode4's wall rate gains 7.8% (106.86 against 99.12; runs 108.25 and 105.46 against 98.39 and 99.85), under the
  bar. No other metric is worse by more than 5% except the 28K gap, +24.4% (0.553 to 0.688 s, from the rounds in
  `results/engine-screen.jsonl`),
  which is worse by 0.135 s, under the 0.25 s floor.
- **X34** is not adopted. decode4 gains 8.9% (summed) and 8.4% (wall), under the bar, and the decoders' longest gap is
  worse by 15.3% at 16K and 35.3% at 28K (0.553 to 0.748 s, `results/engine-screen.jsonl`), where more than 5% stops
  it.

No arm is adopted, so no quality check follows: the plan gives one to an adopted arm. The plan also says the draft depth
is swept on the adopted arm, N2 if none. Round 4's plan, written at 07:52 before these results, runs every arm on X3
instead, and the script started it at 11:17:52 as written. Its reason, that X3 "decoded the requests it answered as
N2 did at N2's rates", does not hold: X3 answered none of the three decode requests as N2 did, in the second screen
or here, though each of its runs decoded the first two within 0.8% of N2's mean. Round 4 measures the
draft depth on X3 only.

### Round 4 on 0.2.28, 11:17-14:49

All eight runs are usable (`results/SCREEN-0228d.md`, driver log `results/ab_engine-0228d-20261208.log`). In each,
the arm check passed, the engine read 29 prompts on a thread of its own, `/metrics` counted the 49 requests sent, and
every admission round ran as designed. strata-q3 was active again at 14:49:18; `scripts/check-drift.sh` then reported
no drift and `scripts/check-deployment.sh` no problems.

Against X3 (mean of v28d-x3-1 and v28d-x3-2; each candidate has one run). "Wins" counts the decode requests on which
the run's engine rate beats the mean of X3's two runs on the same request (`results/engine-screen.jsonl`, phase decode):

| metric | X3 | P2 | S3 | S6 | M3 | M7 | X34 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 user, engine decode tok/s (median of 12) | 53.52 | -0.3% | -2.2% | -8.3% | +0.0% | -0.8% | +10.7% |
| ... wins of 12 | | 2 | 3 | 0 | 3 | 1 | 12 |
| 4 users, total tok/s | 37.71 | +5.9% | +5.6% | +0.0% | +2.8% | +2.8% | -0.5% |
| decode4, summed engine decode tok/s | 124.28 | -3.6% | +1.0% | +0.7% | -0.8% | +0.7% | -1.0% |
| decode4, tokens per wall second | 109.07 | -4.0% | +0.0% | +0.4% | -2.6% | -2.5% | -5.0% |
| eval4, tokens per wall second | 113.73 | +5.6% | -1.6% | +2.8% | -1.4% | +2.5% | -1.1% |
| 16K joining 3 decoders, TTFT s | 28.15 | +1.2% | +0.2% | -0.1% | -0.8% | -0.2% | -2.7% |
| ... the decoders' longest gap s | 0.59 | -0.4% | -7.2% | +14.8% | -2.1% | -13.9% | -1.3% |
| 28K joining 3 decoders, TTFT s | 44.03 | +1.6% | +0.1% | -0.3% | +0.3% | -0.4% | -2.7% |
| ... the decoders' longest gap s | 0.68 | +9.5% | +2.9% | +27.0% | +1.5% | -2.2% | +0.7% |

X3's own spread was 0.8% on one user's decode, 0.6% on four users' total, 1.9% and 0.4% on decode4's two rates, 4.3%
on eval4's wall rate, 11.0% on the 16K gap and 4.4% on the 28K gap. X3's two runs gave the same answer to each of the
12 decode requests, at rates within 1.2% of each other. The candidates answered many otherwise (`text_sha`; of the 21
requests X3's runs answer alike, 12 in decode, 5 in four and 4 admission joiners, the counts in decode and in four):
P2 0 and 3, S3 11 and 5, S6 11 and 4, M3 8 and 4, M7 9 and 4 (and 1 joiner), X34 10 and 5. Answers are reported, not judged.

Verdicts by the round's criteria:
- **X34** goes on to a confirmation. One user decodes 10.7% faster (59.25 against 53.52 tok/s) and wins 12 of 12
  requests; on the nine that both end at 512 tokens it gains 9.6% to 26.8%, and on the two it answers as X3 does
  (requests 1 and 2, counting from 0) 9.6% and 13.2%. The largest move against it is decode4's wall rate, -5.0%
  (103.66 against 109.07), 4.6 points beyond the spread, 0.4 points short of the limit.
- **P2** does not go on. Four users' total gains 5.9% (39.92 against 37.71) and eval4's wall rate 5.6%, but the
  decoders' longest gap while a 28K prompt joins grows by 9.5% (0.685 to 0.750 s, from the rounds in
  `results/engine-screen.jsonl`), 5.1 points
  beyond the spread of 4.4%. The records give the gap to 0.01 s, about 1.5 points here, so the margin is within one
  step of the record. decode4 falls 3.6% (summed) and 4.0% (wall).
- **S3, S6, M3 and M7** do not go on: one user's decode is -2.2%, -8.3%, +0.0% and -0.8%, and they win 3, 0, 3 and 1
  of the 12 requests. M3's one large win (+31.2%, request 8 counting from 0) is an answer of 512 tokens where X3 stopped at 248.
  `--spec 4` and `--spec-min-p 0.5` stay.

What follows needs the maintainer. X34 is measured against X3, which round 3 did not adopt against N2 (decode4's wall
rate +7.8%, under the 10% bar), and 0.2.28 itself made a prompt that joins three decoders wait 10.9% (16K) and 9.8%
(28K) longer for its first token than the deployed engine did (`results/SCREEN-0228b-vs-b.md`, screen version
2026-10-19c, the joiner 20 s after the decoders). A confirmation of X34 gets a plan of its own once the maintainer has
decided whether an upgrade to 0.2.28 with X3 is wanted.

## Where the TMMLU+ drop comes from, 0.2.28 or X3: plan and criteria

Written on 2026-12-10, before any sample of this run, and published here before its first window so that its time can
be checked; it is the plan `runs/src-20261211/PLAN.md` of the evaluation harness (`~/dev/p100-q3-eval`, commit
`7d212e9`, to be published), with citations of results files added. The run is not looked at before its last window
ends: its logs are read for its progress (samples done, errors), not for right or wrong answers. The computations
behind the design, and the sha256 of the arms' engines and configs, are in `results/src-design-20261210.txt`.

### Background

On TMMLU+ (268 items, 4 samples per item, seeds 7, 1007, 2007 and 3007), against 0.1.45 (runs/final-20261019):

- X3, 0.2.28 with the batch slots' MTP drafts (runs/x3-20261209): -1.59 points (95% -3.03..-0.14;
  `results/quality-x3-tmmluplus-k4-20261209.txt`). The service went back to 0.1.45.
- 0.2.28 without X3 (runs/n2-20261210): -1.40 points (95% -2.80..+0.004). X3 against it: -0.19 points
  (95% -1.49..+1.11; `results/quality-n2-tmmluplus-k4-20261210.txt`). Neither interval lies wholly below 0, so that
  run did not tell where the drop is.

### Hypotheses

On the 37 items below, not on the whole benchmark:
- H1: 0.2.28 without X3 (C) answers fewer right than 0.1.45 with the three fixes (A), the version the service runs
  now. The earlier A run was 0.1.45 without the fixes; the fixes change some outputs (`results/AB-backports-0.1.45.md`:
  3 of 20 answers differed), and their effect on accuracy was not measured, so H1 is against the service as it runs.
- H2: 0.2.28 with X3 (B) answers fewer right than 0.2.28 without X3 (C).

### Arms

- A: the production service as it runs, 0.1.45 with the three fixes: engine sha256 89482452cafd3460, config
  `~/dev/strata/strata-iq3_xxs.json` sha256 9b8274cd3ff5af52, the same engine arguments as runs/final-20261019, which
  also ran on the service while its users used it. Nothing is stopped: `live_window.sh`. Its users' requests share the
  4 batch slots and the conversation cache with the evaluation; B and C serve the gateway's users too, but at night
  with fewer of them. Each A window's count of other users' replies is reported (`live-counts.txt`). H1 compares the
  engines and servers under these conditions.
- B: 0.2.28 with X3: `cfg-x3-qc.json`, sha256 52ef16fbab78821d (the live config of 2026-12-09, sha256
  f2da5783d3fcd3da, with the tree's new path and its own log), engine sha256 53a42c672e7164d3; the engine must run
  `--batch-mtp` with `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0`: `qc_arm.sh` in place of strata-q3.
- C: 0.2.28 without X3: `cfg-n2-qc.json`, sha256 25f35fa87499f765 (as runs/n2-20261210), the same engine; the engine
  must not run `--batch-mtp` nor have `STRATA_PIPED_MTP=1`: `qc_arm.sh` in place of strata-q3.
- B's and C's configs differ only in `--batch-mtp`, `STRATA_PIPED_MTP`, `STRATA_BATCH_SELF_COMMIT` and the log path.

### Items and samples

- The 37 items of `items/tmmluplus-m37.jsonl`: the TMMLU+ items with at least one right and at least one wrong
  answer among the 12 earlier samples of A (0.1.45 without the fixes), B and C together. The same rule for every arm,
  applied to their pooled count. Of the other 231 items, 224 were right in all 12 samples and 7 wrong in all 12.
- Samples 4 to 19 of each item in each arm (seeds 4007 to 19007), 16 per item and arm, 592 per arm. Only these new
  samples are analysed: with the seeds that chose the items, an engine can repeat the answer it gave then.
- `driver2.py` local as before (temperature 1.0, top_p 0.95, top_k 20, min_p 0, penalties neutral, a seed per
  sample, 4 in flight). A sample is right when its reply ended with "stop" and the grader reads the right letter; a
  reply that ended otherwise is wrong.
- A sample that fails (driver2 records an error) is generated again in a later window with the same seed; after 3
  failures of any cause it counts as wrong (`driver2.py --max-fails 3` does not run it again). Failures are reported
  per arm by cause (`src_test.cause`: the engine's #879 fault, a server error event, a stream that ended early, a
  restart, a transport failure, an HTTP error). A sensitivity analysis counts as wrong every sample that had a
  failure of the engine's side (#879, server error event, stream ended early) before its usable reply; restarts and
  transport failures are not the engine's (`driver2.py` names a reply cut by a restart a restart; a reply that hangs
  until driver2's 7200 s timeout counts as a transport failure).
- A window whose arm is found to have run anything other than its definition (engine, arguments, STRATA_* environment,
  config; arm-info.txt and live-info.txt record them), or whose harness files changed during it, has its records set
  aside before any grading by `set_aside.py` (the records started in the window move to `<file>.set-aside-<time>`) and
  its samples are run again.

### Windows

The scripts check each arm's engine and config sha256 (and B's and C's arguments and environment) and refuse a window
that does not match; `src_chain.sh` hashes the harness files when it starts and does not run a window whose files
differ then. Six windows from 00:30, `src_chain.sh`: C on 2026-12-11, A on 12-12, B on 12-13, B on 12-14, A on 12-15,
C on 12-16; each arm's first window does samples 4-11, its second the rest. From 08:30 no new sample starts. B and C
stop the production service for about 6 to 6.5 hours each (8 seeds at 0.71-0.75 hours, and two starts of about 9
minutes: `results/quality-n2-tmmluplus-k4-20261210.txt`); A shares it with its users. Samples a window did not do are
done by the arm's next window, and after the last windows by make-up windows from 00:30 (the first short arm in the
order C, A, B, one arm per night; an arm whose make-up windows did nothing twice in a row gets no more), until every
arm has all 592 or until the window of 2026-12-20, whichever is first. If an arm is still short then, the results are
reported as incomplete with no reading. The cost of this rule: two make-up windows in a row that do nothing for an
arm, also for a passing reason (the service busy or not loaded at 00:30), end that arm's make-ups.

### Change of schedule, 2026-12-10, before the first window

On 2026-12-10 the maintainer allowed the windows to run by day. `src_chain.sh` was stopped before its first window
(none had run, so no sample of this run exists from it), and `src_chain_day.sh` runs the same windows back to back
from its start: the same arms, order, samples per window, checks, failure cap, run directory and make-up rule, with
these differences:

- A window starts when the one before it has ended. Its deadline is 8 hours after its start, the same length as
  00:30 to 08:30. Up to four make-up windows follow at once, the same number as on 12-17 to 12-20.
- Before each window, it waits up to 30 minutes for the production service to be active and loaded, and for
  `qc_arm.sh`'s rescue timer to be gone. Without that check, a rescue timer left by a B or C window could end the next A
  window's evaluation when it fires. If either is not so, the chain stops and leaves the service as it is.
- The chain also stops if the harness's `STOP` file is there before a window. It also stops when two B or C windows
  stopped the service, exited non-zero and did no sample, with no sample done between them. Back to back, a fault
  that repeats after the service is stopped would otherwise restart the service once a window.

B and C therefore stop the production service by day too, and the A windows share it with its users by day; each A
window's count of other users' replies is still reported. A chain that stopped may be started again once the cause is
fixed (a window does only the samples its arm still lacks); an arm still short after 2026-12-20 is reported as
incomplete with no reading, as above. The analysis is unchanged. The sha256 of the new file, at the harness's commit
`a0f8b36` (the other files are as below):

```
88f3e24ac1de3fc9e732679e5c84bec6bf70e802cae1fa78c115e762fe1b6c26  src_chain_day.sh
```

### Analysis (`src_test.py`, fixed with this plan)

- Primary, for each hypothesis: the exact test conditional on each item's total of right answers in the two arms
  (items as strata; under the null the arm labels of an item's 32 samples are exchangeable, so the lower arm's right
  answers in the item are hypergeometric). Statistic: the hypothesized lower arm's right answers over all items;
  one-sided p = P(T <= observed). Holm over H1 and H2 at a family alpha of 0.025.
- Effect: the mean over the 37 items of the per-item difference in the share of right answers, with its paired 95%
  t-interval. The test, not this interval, decides (Holm's first step is at 0.0125 one-sided). The same times 37/268
  is printed as what it would be on the whole benchmark if the other 231 items did not change; this run does not
  test that, since the items were chosen because their answers vary.
- Reading: H1 rejected: the drop is (at least partly) 0.2.28's. H2 rejected: it is (at least partly) X3's, that is,
  X3's configuration as a whole (batch MTP drafts, `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0`, where C has
  0.2.28's default, on). Both: both.
  Neither: the run does not tell where the drop is; the intervals say what it allows on these items. A hypothesis
  that is not rejected is not read as "no drop".
- The run says nothing about a drop on the other 231 items: 224 of them were right in all 12 earlier samples, so a
  small drop spread over many such items would not show here.
- No service decision follows from this run alone.
- Reported but not part of the reading: reply lengths per arm, and the sensitivity analysis above. The earlier samples
  0-3 are not compared with the new ones: they chose the items, so they are biased towards wrong answers.

### Why this design (computed before the run, from the earlier samples)

- The 37 items take about half of a full run's time (48-54%; their replies average 7,851-9,219 tokens, against
  2,247-2,359 over all items): about 0.71 (C), 0.75 (B) and 0.82 (A) hours per seed at 4 in flight.
- Power of the primary test by simulation (`power_exact.py`, `results/src-design-20261210.txt`), each item's chance
  from its 12 earlier samples (Jeffreys), 16 samples per item and arm, at 0.0125 one-sided (Holm's first step): a drop
  of 1.0 point over the whole benchmark, spread over the items as a logit shift, is found with 0.72, 1.4 points with
  0.96; the same drops held by 5 items: 0.71 and 0.96. Under the null it rejects in 0.010 of the runs.
- A paired t-test over items, by the same kind of simulation with a normal approximation of the stratified test beside
  it (`power2.py`, the same file): the 5-item drops with 0.21 and 0.31 only, against 0.70 and 0.95; this is why the
  stratified test is the primary one. With 8 samples per item and arm, a drop spread over the items as a logit shift
  is found with 0.43 and 0.74 (normal approximation).
- These powers are for drops on the 37 items. A drop on items outside them is not seen at all.
- The observed -1.40 was looked at because it was near the line, so the true drop is likely smaller.
- In the earlier records, every sample's prompt had the expected token count (prompt_drift 0), and the wrong answers
  were wrong letters (A 72, B 89, C 88), not answers the grader could not read (A 1, B 1, C 0).

### Fixed files

The sha256 of the harness files at commit `7d212e9`; `src_chain.sh` refuses a window whose files differ from
the ones it hashed when it started.

```
640f0792923e2614c00e6ee9f9ebc9bccb1320439b9bbb15ebbea2173519e228  src_chain.sh
0ecfbd3796dfdebebb43e4bd9b77fc0ade04c6a01a4af8daec65b040bdf8739b  qc_arm.sh
14f7a5c7ee242f71fbd4a66757a3e8b4401cc252ea8f3a1f4bec1f948ec9c871  live_window.sh
980517e90930bad50e0c15e91c58e0412707591b82cfba9bfe4817dc190e13b8  run_side.sh
d886f7ad5dc315f5db219e6dd71c250059c027d76eb378eee4a2c62d0a8fc5a3  driver2.py
1a75378f9153523e7966c3f03393d6e9c17e26bedddcf2fbcdd9465a81b3749d  render.py
5850885c2cb4695098b6db7b6bfb42bcdd58274f2f856c8dac260101b91e4760  tok.py
38befc2539a675af5a6e9c4f6c3d5a3222e917f31bbd55f2576117f785aa7bdc  score.py
2b765f117f60b680fc08762aeb6fab836e3492bbf8a9d1480a876a8b7bcc83e7  mc_grader.py
d58aeca278a67fa3a89e721ccdc7ef141dba31ed7747b0915c3969486fffefb9  src_test.py
68a3e1465e319b7b076d816619ad6500d7240aa021ce2a820483cbb7824ebfed  set_aside.py
ede4d1766494091c7390c61524a20e81736c074590d575cae5beb0a93f4c601a  items/tmmluplus-m37.jsonl
fb5ba62304d2779441d7bfb626c1dcfce71c1120b8220e0cb1677b02b6297d50  runs/src-20261211/PLAN.md
```

### Result of the run

The windows ran from 2026-12-10 15:59 to 2026-12-12 07:09. Every arm has its 592 samples and none failed. B and C
kept the service stopped for 25.7 hours in all (`results/quality-src-tmmluplus-20261212.txt`, which holds the logs,
the test's output and every number below).

| Arm | Right of 592 on the 37 items |
|---|---|
| A, 0.1.45 with the fixes | 378 |
| B, 0.2.28 with X3 | 359 |
| C, 0.2.28 without X3 | 357 |

The test rejects neither hypothesis: H1 (C below A) has p 0.079 and H2 (B below C) p 0.58, against 0.0125 at Holm's
first step. By the plan's reading, the run does not tell where the drop is.

What else the samples show, from analyses written after the test (not part of the reading):

- The samples show no effect of X3 on the answers. B has 2 more right than C, and the letters the two arms pick
  differ no more than chance would give.
- The drop is smaller than the one that led to the rollback. On these items B - A was -11.5 points in the samples the
  items were chosen from and is -3.2 in the new ones. Spread over the whole benchmark, with the other items assumed
  unchanged, that is about -0.4 points instead of -1.6.
- The earlier A samples came from 0.1.45 without the fixes. They scored 103 of 148 on these items, more than A does
  now (p 0.075), while B and C score close to their earlier samples. Since then the engine got the fixes and the
  server config changed; the run cannot tell whether the gap is chance or comes from these changes.
- B's first window scored 192 of 296 and its second 167 (p 0.02). The two windows ran the same engine, config and
  environment, and neither journal shows a fault.
- With four requests at once, each of B's replies ran at 32.2 tokens per second against 28.5 for C and 28.4 for A.

## How much 0.2.28 with X3 differs from 0.1.45 on TMMLU+: plan

Written on 2026-12-12, after the run above and before any sample of this one, and published here before its first
window. It is the plan `runs/src2-20261212/PLAN.md` of the evaluation harness (commit `9a51b15`). The computations
behind it, the sha256 of its files and of the plan are in `results/src2-design-20261212.txt`.

### Why

The run before this one (runs/src-20261211, `results/quality-src-tmmluplus-20261212.txt`) did
not tell where the TMMLU+ drop of 0.2.28 with X3 comes from. It found no effect of X3, and a smaller drop than the one
that led to the rollback: on the 37 items whose answers vary, 0.2.28 with X3 scored 3.21 points below 0.1.45 with the
fixes. Over the whole benchmark, with the other 231 items assumed unchanged, B would be 0.44 points lower, with a 95%
interval of -1.19 to +0.31 (the per-item t-interval of that file's analysis E2, -8.65 to +2.23, times 37/268). The 231
items were never measured with enough samples to know whether they change.

The maintainer asked how large the difference is. This run estimates it over the whole benchmark.

### Arms

- A: 0.1.45 with the three fixes, the production service as it runs (`live_window.sh`), engine sha256
  89482452cafd3460, config sha256 9b8274cd3ff5af52; it must not run `--batch-mtp`. Nothing is stopped.
- B: 0.2.28 with X3, `cfg-x3-qc.json` (sha256 52ef16fbab78821d), engine sha256 53a42c672e7164d3, run by `qc_arm.sh` in
  place of the service, which is stopped for each B window; it must run `--batch-mtp` with `STRATA_PIPED_MTP=1` and
  `STRATA_BATCH_SELF_COMMIT=0`. A window whose engine or config does not match refuses.

0.2.28 without X3 is left out: the version that would be deployed is B.

A's windows share the service with its users, and B's arm serves the users who come while it runs. The comparison is
under these conditions; the other users' replies in each window are counted and reported.

### Items and samples

- The 37 items of `items/tmmluplus-m37.jsonl`: samples 20..51 (seeds 20007..51007), 32 per item and arm. With samples
  4..19 of runs/src-20261211, 48 per item and arm.
- The other 231 items, `items/tmmluplus-s231.jsonl` (the lines of `items/tmmluplus.jsonl` not in the first file):
  samples 4..11 (seeds 4007..11007), 8 per item and arm. Of them, 224 were right and 7 wrong in all 12 earlier samples.
- None of these seeds was used on these items before. The earlier samples 0..3 (runs/final-20261019 for A,
  runs/x3-20261209 for B) are not used: they chose the 37 items and showed the drop, and A's were 0.1.45 without the
  fixes.

A sample is right when its reply ends with "stop" and `mc_grader.py` reads the right letter. A sample that failed 3
times without a usable reply counts as wrong.

### Windows

`src2_chain.sh` runs ten windows back to back, each arm's chunk next to the other arm's:

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Arm | B | A | A | B | B | A | A | B | B | A |
| Items | 37 | 37 | 231 | 231 | 37 | 37 | 37 | 37 | 37 | 37 |
| Samples | 20..27 | 20..27 | 4..11 | 4..11 | 28..35 | 28..35 | 36..43 | 36..43 | 44..51 | 44..51 |

A window does the samples its arm still lacks on its items, from sample 20 (37 items) or 4 (231 items) up to the
window's last sample, so a window cut short is made up by the next window of the same arm and items. A window with
nothing left to do is skipped. After the ten, up to four make-up windows go to the first (arm, items) still short, in
the order (B, 37), (A, 37), (B, 231), (A, 231); one whose make-up windows did nothing twice in a row gets no more. A
window starts no sample after 8 hours, and its evaluation is stopped 30 minutes later.

The chain stops, leaving the service as it is:

- if, within 30 minutes before a window, the service is not active and loaded with its watchdog timer on and no rescue
  timer of `qc_arm.sh` armed;
- if the harness's `STOP` file is there before a window;
- when a B window leaves the service failed or inactive;
- after two B windows that stopped the service, failed and did no sample, with no B sample between them;
- when the harness files change during a window. That window's samples are then moved aside by hand with
  `set_aside.py` (by the window's start and end times) before the chain is started again or the analysis runs.

The harness files must match the sha256 in `results/src2-design-20261212.txt`, published with this plan, when the
chain starts and before each window. A chain that stopped may be started again with the same files. No window starts
after 2026-12-20 00:00.

Time, from runs/src-20261211 and the earlier samples (wall hours per sample, 4 requests at once): on the 37 items A
0.81 and B 0.73, on the 231 items A 0.75 and B 0.64. The service is stopped for about 30 hours in all, in five
stretches of about 6 hours, each with about 20 minutes of loading (and sometimes a 10-minute wait for the rescue timer
before the next window). A's windows take about 32 hours on the running service. About 62 hours in all.

The results are not looked at before the chain ends: its logs are read for progress (samples done, failures, the
service), not for right or wrong answers, and `src2_test.py` is not run before then.

### Analysis (`src2_test.py`, fixed with this plan)

The estimate is D, the difference of the share right over the 268 items, B minus A, each item counted once. The items
are treated as fixed, so the noise counted is the sampling of answers within an item.

- D^ is the mean over the 268 items of B's share right minus A's.
- Its standard error adds each item's and arm's sampling variance, estimated as p^(1 - p^)/(n - 1).
- The 95% interval is D^ plus or minus 1.96 standard errors. With a flat prior on D and the normal approximation, the
  probabilities that D is below 0, -0.5 and -1 points are printed too.
- The reading needs every sample. If a sample is still missing once no window can start (after 2026-12-20 00:00), the
  run is reported as incomplete with no reading.

Reading, by the interval:

- wholly below 0: B scores lower than A on TMMLU+, by an amount within the interval;
- wholly above 0: B scores higher, by an amount within the interval;
- it holds 0 and its lower end is above -0.5 points: B is at most 0.5 points below A;
- otherwise: the run does not tell whether B is lower, nor whether by more than 0.5 points.

No service decision follows from the reading; the maintainer decides with it.

Printed but not part of the reading: each part's counts and its share of D^; the t-interval over the 268 items'
differences (items as random, the method of the earlier quality checks, wider because it also counts how the true
difference varies between items); each arm's share right by window; the exact stratified test of B below A; the estimate
from the new samples alone and from the 37 items' samples 4..19 alone; and the estimate with every sample that had a
failure of the engine's side counted as wrong.

### Limits

- Samples 4..19 of the 37 items, a third of their samples here, were looked at before this plan; this run was asked
  for because of them, and the 0.5-point line was chosen after them.
- The interval assumes the windows do not differ: each sample is counted as independent within its item. In
  runs/src-20261211, B's two windows scored 192 and 167 of 296 (p 0.02, one of three such checks there), with the same
  engine, config and environment. A real difference between windows would make the interval too narrow; each arm's
  share right by window is printed to show it.
- When only one arm has errors too rare to show in its samples, the interval's misses fall more often on that arm's
  side. In simulation (`results/src2-design-20261212.txt`) the interval covered D in 94.7%
  to 95.2% of runs in every case, but with errors in 1% of B's samples on the 224 items and none in A's, it lay wholly
  above D in 3.5% of runs and wholly below it in 1.7%, against 2.5% each.
- The estimate is for TMMLU+ as this harness asks it (one prompt per item, `mc_grader.py`), not for other benchmarks.

### Expected precision

From `results/src2-design-20261212.txt`: the 95% interval's half-width is about 0.38 points if the
224 items stay always right, 0.48 if their error rate is 0.3%, and 0.66 if it is 1%.

### Result of this run

The chain ran from 2026-12-12 09:21 to 2026-12-15 09:34. Both arms have every sample of the plan and none failed.
The B windows kept the service stopped for 31.9 hours in all, 2.1 of them in a first try of window 4 that did no
sample (`results/quality-src2-tmmluplus-20261215.txt`, which holds the logs, the analysis's output and every number
below).

| | A, 0.1.45 with the fixes | B, 0.2.28 with X3 |
|---|---|---|
| 37 items, 48 samples each (16 from runs/src-20261211) | 1107 of 1776 | 1113 of 1776 |
| 231 items, 8 samples each | 1792 of 1848 | 1792 of 1848 |

D, B minus A over the 268 items, is +0.05 points, with a 95% interval of -0.501 to +0.594. The lower end lies just
below -0.5, so by the plan's reading the run does not tell whether B is lower, nor whether by more than 0.5 points.

Not part of the reading:

- From `src2_test.py`'s other output: samples 4..19 of the 37 items alone, with the 231 items counted as no
  difference, give -0.44 points (95% interval -1.09 to +0.21); this run's new samples alone give +0.29 (-0.31 to
  +0.90).
- On the 37 items, B's six windows scored 167 to 203 of 296 and A's 172 to 193. In `src2_explore.py`, written after
  the reading, within-item shuffles of the windows give p 0.008 for B and 0.25 for A; on this run's four windows
  alone, which leave out the two that led to the plan's limit on windows, 0.058 and 0.20. With the window as the unit
  on the 37 items, the interval for D is -0.68 to +0.78 points.
- Other users came on Monday 2026-12-14: 202 replies in A's window 7 and 45 in B's window 8. No other window had any.

The first try of window 4 failed during the monthly ZFS scrub, which had run since 00:24 on Sunday 2026-12-13. B's
engine was not loaded 30 minutes after the service stopped at 03:36, so `qc_arm.sh` stopped it and started the service
at 04:07. That start was not ready within `strata-wait-ready.sh`'s 30 minutes, and systemd's restart at 04:39 was
still loading when the chain stopped at 05:08:16, as the plan says: the service was not ready in the 30 minutes before
window 5. The scrub was paused by hand at 05:08:59, and the restart failed at 05:09:52. Of the next two starts, the
first failed at once ([deployment record](deployment-record.md#4-problems-found-in-this-deployment-by-impact), section
4 item 7) and the second was ready at 05:39 after 1531 s. After the scrub ended at 05:59, the model's file read at 22
to 52 MB/s until 10:28 and at 61 to 77 MB/s until 11:49; at 12:10 and 12:30 it read at 109 and 139 MB/s, and the chain
was started again at 12:30 with the same files. Window 4 then ran, and no sample was lost or set aside. Its B engine
loaded in 949 s and the service after it in 736 s, against 536 to 548 s for the other eight loads in `qc_arm.log`.
