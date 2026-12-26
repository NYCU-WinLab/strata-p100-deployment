# Findings that could go upstream

Each entry: what was found on this machine, its evidence, and what upstream could take from it. Nothing here has been
posted unless the entry says so. Before posting, the maintainer agrees to the text, as with the earlier posts in this
directory.

## 2026-12-08

1. **0.2.28 runs on driver 535 when built from source.** On 4× Tesla P100 PCIe 16 GB with driver 535.230.02 and the
   CUDA 12.9 toolkit, `cmake -S engine` with `-DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=60` built
   engine 0.1.75.0, which loaded IQ3_S on a 4-card layer split in 534 s and answered a full screen
   (`results/v28-n-1-arm.txt`, `results/v28-n-1-after.txt`). `docs/OLDER_GPUS.md` says the range 525–575 is not
   promised, and the CUDA 12 package needs 575.51 (`tools/packaging/build_cuda_linux.sh:21`). A data point for that
   page.
2. **The build needs more than 6 GiB for one nvcc job.** With `-j 6` and then `-j 2` under a 6 GiB cgroup limit,
   `src/kernels/cuda/native_mmvq.cu` was killed (exit 137) both times; with 12 GiB and `-j 2` it built. setup.py's
   "10-20 minutes, once" gives no memory figure. A note for `docs/OLDER_GPUS.md` or setup's build message.
3. **On Linux, the default io prefetch turns `STRATA_PIPED_CONCURRENT` off beside `--resident-experts`.** 0.2.x turns
   io prefetch on by default for the file tier (`engine/src/program/generate.cpp:9093-9120`). With experts not all in
   VRAM (here 97% resident), the source stages its blobs, and the concurrent read refuses to run: "STRATA_PIPED_CONCURRENT
   is off beside an expert source that stages its blobs" (`results/v28-n-1-arm.txt:131`). The decoders then stop for
   the whole read of a joining prompt: 23.1 s for 16K and 36.4 s for 28K (`results/v28-n-1-screen.txt`), against
   0.7–0.8 s on 0.1.45 with the same switch (`results/AB-backports-0.1.45.md`). The only sign is one engine line; a
   user who set the switch gets no warning from the server. `STRATA_IO_PREFETCH=0` brings it back: in each of the
   seven runs of the second screen the engine read 31 prompts on a thread of its own, and the decoders' longest gap
   while a 16K or 28K prompt joined was 0.4-0.7 s (`results/SCREEN-0228b.md`).
4. **4× P100 numbers for 0.2.28.** Upstream has no 4× P100 result for any 0.2.x release (the community report of
   2026-10-06 is 0.1.39). Against 0.1.45 with three fixes, same model and config (`results/SCREEN-0228b-vs-b.md`):
   prompt reads +0.5 to +2.6%, one user's decode the same (44.00 against 44.10 tok/s), four users' total +14.2%. Of
   0.2.28's switches (`results/SCREEN-0228b.md`, one run each against two baseline runs): `--batch-mtp` with
   `STRATA_PIPED_MTP=1` gives four users +19.5% and one user nothing (as upstream measured on 2 cards; the screen's
   +20.0% for one user is one answer of another length); `--pipeline-windows 2` with `STRATA_PW_WITH_BATCH=1` gives one
   user +10.5% and +12.9% on the two requests that compare best (59.5 tok/s on 512 tokens, on 4 stages);
   `STRATA_DOWN_WS=1` with `STRATA_PATTN_SM60=1` +1.4% at most; 8 slots give eight users +49.4% tokens per wall second.
   Upstream's own numbers for these are from 1 or 2 cards. Round 3 (`results/CONFIRM-0228c.md`, two runs per arm,
   against 0.2.28 with the deployed config and `STRATA_IO_PREFETCH=0`) repeats the first, and the second on top of it:
   `--batch-mtp` with `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0` gives four users +14.9%, four short decodes
   +10.5% (summed engine rate) and +7.8% (wall), four sampled thinking requests +20.4% (wall), one user +0.7% and -0.3%
   on the first two requests (other answers of 318 and 512 tokens), and lengthens the decoders' longest gap while a 28K
   prompt joins from 0.553 to 0.688 s (`results/engine-screen.jsonl`). Adding `--pipeline-windows 2` with
   `STRATA_PW_WITH_BATCH=1` to that setting gives, against it, four users +0.2%, four short decodes +0.5% (wall) and the
   thinking requests -3.9%, each within its own spread (4.2%, 2.6% and 4.5%), four short decodes -1.4% (summed), beyond
   its 0.5%, and that gap 0.748 s; against the baseline, one user +10.0% and +10.9% (the first answer 263 against 319
   tokens). `STRATA_ADAPT_NOWAIT=1` gives four users +8.1%. Round 4 (`results/SCREEN-0228d.md`, one run each against two
   runs of round 3's baseline with `--batch-mtp`, `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0`): for one user,
   none of `--spec 3`, `--spec 6`, `--spec-min-p 0.3` and `0.7` is faster than `--spec 4` with `--spec-min-p 0.5` by
   more than the baseline's spread of 0.8% (-8.3% to +0.0%); `STRATA_PIPED_MTP=2` gives four users +5.9% and four short
   decodes -3.6% (summed) and -4.0% (wall); `--pipeline-windows 2` with `STRATA_PW_WITH_BATCH=1` gives one user +10.7%,
   faster on all 12 requests, and four short decodes -5.0% (wall). To go to `docs/bench-results/` with the standard
   benchmark.
5. **The concurrent read gives the decoders more of the time in 0.2.28 than in 0.1.45.** With three decoders and a
   joining prompt, 0.2.28's decoders stream 72% (16K) and 74% (28K) more chunks while the prompt is read, their longest
   gap is 29-38% shorter and the four requests end about 5% sooner, but the joiner's first token comes 10.9% (16K) and
   9.8% (28K) later (`results/SCREEN-0228b-vs-b.md`; chunks from `decoder_chunks_during` in
   `results/engine-screen.jsonl`). A data point for whoever tunes the read's share; no switch for it was found.
6. **0.2.28's server gives no decode rate for a request whose thinking reaches its budget.** In the screen's eval4
   phase (thinking, effort high), 25 of 28 requests stream 1,035-1,040 reasoning chunks, the budget's end, and their
   final `timings` have no `predicted_per_second`; the 3 whose thinking ended earlier (880-1,009 chunks) have one
   (`results/engine-screen.jsonl`, tags v28b-*). 0.1.45 gave a rate for all four of bp-b-1's, each at 1,040 chunks.
   `serve/test_request_accounting.py` keeps a rate unknown when a leg's figures are missing, so the cut leg seems to
   lose its decode time. A client that reads `timings` for speed sees nothing for these.

## 2026-12-09

7. **0.2.28's server says the batch slots do not draft when `STRATA_PIPED_MTP` is set in the config's `env`.**
   `drafting.batch_mtp_dropped` (`terminal/strata_control/drafting.py:1082-1103`) reads `STRATA_PIPED_MTP` from the
   server's own environment, not from the config's `env`, which the server passes to the engine. With `--batch-mtp`,
   `--batch 4` on a 4-card layer split and `STRATA_PIPED_MTP=1` in the config, the server prints "Drafting: none in
   parallel slots (one token per request and step); a single request still drafts" at each start
   (`results/drafting-note-0228-20261209.txt`; those screens' configs had no `drafting` key, Auto, and `"drafting":
   "mtp"` gives the same note by `drafting.py:1779-1781`), and `/metrics` carries it as `engine.drafting_note`
   (`serve/server.py:1084`). The slots do draft: the engine kept 568 of 708 proposals in one X3 phase
   (`results/v28c-x3-1-engine-lines.txt:73`; without `--batch-mtp`, `results/v28c-n2-1-engine-lines.txt:73` has none).
   Only the note is wrong; the engine's arguments are not changed. `batch_mtp_dropped` and `slots_draft_nothing` could
   judge by the environment the engine gets, `os.environ` with the config's `env` laid over it as `child_env` does,
   for `STRATA_BATCH_MTP` and `STRATA_BATCH_MTP_SERIAL` too. Posted on 2026-12-09 as issue #8951
   ([text](issue-8951.md)), the maintainer's decision; v0.2.29 and main `3c18849d1` have the same function.

## 2026-12-26

8. **A dropped batch layout keeps its save and deferred commit graphs.** With `STRATA_PIPED_MTP=1` each batch layout has
   up to four graphs. `Verifier::evict_batch_graph` destroys the window and commit graphs and leaves `save_bm_` and
   `dcommit_bm_` (`engine/src/core/verify.cpp`, 0.2.28 and main `464a7bde8`). Eviction did not happen here until the
   limit of item 9 was lowered. Our fix is `patches/strata-0.2.28/0003`; it keeps the two graphs of a layout whose
   window still waits for its commit. Already reported upstream as issue #4391 (0.2.7), closed on 2026-11-05 as not
   planned in a sweep of older reports; its note says closed does not mean rejected. No new issue.
9. **The batch layout limit of `--batch-mtp` is fixed at 64.** With that limit, the service used 8 batch window
   layouts (each of the four slots with one or two rows; `results/vram-probe-20261225.jsonl`), and captured more
   graphs for them while experts were lent: far under 64, so every graph stayed in VRAM. On 4x P100 with `--pipeline-windows 2` and pull request #9342's doorbell graphs,
   the first card fell to 48 MiB free (`results/pw-20261225-upstream-fix.jsonl`); on the service the first card went
   from 1414 to 878 MiB as layouts were captured (`results/vram-probe-20261225.jsonl`). Main `464a7bde8` has the same
   64. An option to set it, as `patches/strata-0.2.28/0003`'s `STRATA_BATCH_GRAPH_LIMIT`, would do. Not posted.

## 2026-12-27

10. **A request with thinking off can lose the pipelined windows without naming a penalty.** For `qwen4exp` the
    server's `MODEL_CARD_SAMPLING` adds `presence_penalty` 1.5 to a request with thinking off that does not ask for
    temperature 0 or set the field, and `--pipeline-windows 2` decodes a request with a penalty serially. The engine
    names the reason once per process (`a request with repetition penalties (penalty_last_n) decodes serially`). Upstream
    could support penalties on the pipelined path, or say in `--help` that a model card's penalty turns it off. Not
    posted.

11. **Data for #9547 from a Pascal card: `--deterministic` leaves experts to the CPU when a layer of a window misses
    more than 16.** On 0.2.28 with this repository's patches (0002 and 0003 change `verify.cpp`), `sm_60`, a native
    IQ3_S pack, `STRATA_IQ_MT_MIN=1`, `--deterministic` and the adaptive tier on, the CPU took experts in 13 of 26
    serial runs and 23 of 39 pipelined runs, and every pair of differing answers to a request had such a run
    (`results/exact-paths-20261227*`, arm swap). The `decode timing` line shows the CPU experts with two decimals, 0.00
    in all but one of those runs; lookups minus hits in the cache line counts them. #9547 already names the limit and
    this sign (a comment of 2026-12-20). Not posted.
