# Strata on 4× Tesla P100: Qwen3.8-Flash-Next deployment and benchmarks

This repository holds the configuration, operations scripts and measurements of a production service built on [Strata](https://github.com/Niko1221/Strata), an LLM inference engine. The service runs ISTA-DASLab's GSQ-RCO IQ3_S quantization of Qwen3.8-Flash-Next, a mixture-of-experts (MoE) model, on four NVIDIA Tesla P100 16 GB GPUs (Pascal, sm_60). The machine is a VMware VM with a ZFS root file system. The service answers OpenAI-compatible and Anthropic-compatible APIs on `127.0.0.1:8080`, and the members of one lab reach it through their LLM gateway ([decision 0008](docs/decisions/0008-gateway-through-a-forwarder-on-the-overlay.md)).

The engine splits the model's 48 layers over the four cards, and each token passes them in turn. The cards hold 98% of the experts (`results/reserve-20261227-engine.txt`), as they did on 0.1.45 in the run the figure shows. The other experts, the per-layer embedding table and the conversations parked between turns are in RAM.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/deployment-dark.svg">
  <img src="docs/images/deployment.svg" width="960" alt="The service: clients, server.py, one Strata engine on four Tesla P100 cards with their layers and memory, and host RAM.">
</picture>

<sub>The engine as it ran in decision 0004's run `ab3-iq3s-1` on 2026-10-20: its arguments and start-up lines (`results/ab3-iq3s-1-arm.txt`), and the most memory in use on each card and the most RAM locked during the run (`results/ab3-iq3s-1-monitor.csv`). The watchdog interval comes from `systemd/strata-q3-health.timer`.</sub>

## What the measurements show

All numbers but the QUANTS.md figures come from this machine. The [deployment record](docs/deployment-record.md) gives the method, the raw files and the limits of each one.

Since 2026-12-20 the service runs Strata 0.2.28 with X3 again ([decision 0011](docs/decisions/0011-strata-0.2.28-with-x3-again.md)). It was measured on 2026-12-08; the plans, criteria and results are in [engine experiments](docs/engine-experiments.md#strata-0228-on-this-machine-plan-and-criteria):

- Against the engine deployed then (0.1.45 with the three fixes, runs of 2026-12-07), 0.2.28 with the config deployed then and `STRATA_IO_PREFETCH=0` gave four users with 1.5K-token prompts 14.2% more tokens per second together, and four users decoding from short prompts 1.0% more. A 16K or 28K prompt that joined three decoding users waited 10.9% or 9.8% longer for its first token, while the longest pause of those users fell from 0.70 to 0.49 s or from 0.76 to 0.47 s (`results/SCREEN-0228b-vs-b.md`). Under the criteria set before the runs, the longer wait ruled the upgrade out.
- The criteria adopted no switch of 0.2.28. With `--batch-mtp`, `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0` (X3), the four users with 1.5K-token prompts got 14.9% more than on 0.2.28 without them, but the four decoding from short prompts only 7.8% more tokens per wall-clock second, under the 10% gain the criteria asked for (`results/CONFIRM-0228c.md`). With `--pipeline-windows 2` and `STRATA_PW_WITH_BATCH=1` added as well, one user decoded 10.7% faster in one run, and the four decoding from short prompts got 5.0% fewer tokens per wall-clock second (`results/SCREEN-0228d.md`). On 2026-12-26 it was measured again with two engine patches, and it is on since 2026-12-27 ([decision 0013](docs/decisions/0013-pipelined-windows-with-two-engine-patches.md)).

The maintainer first switched on 2026-12-09 against those criteria, for more tokens to several users at once ([decision 0010](docs/decisions/0010-strata-0.2.28-with-batch-mtp-drafts.md)), and the service went back to 0.1.45 the same day: on TMMLU+, with four samples per item each, B - A was -1.59 points (95% interval -3.03 to -0.14: `results/quality-x3-tmmluplus-k4-20261209.txt`), wholly below 0, the rollback rule set before that check. Three runs followed, each with its plan committed before its first sample; the plans of the last two were published (PRs #27 and #30). The last one, over the whole benchmark with 48 samples per item on the 37 items whose answers vary and 8 on the other 231, measured B - A at +0.05 points, with a 95% interval of -0.501 to +0.594: by its plan's reading it does not tell whether B is lower, nor whether by more than 0.5 points (`results/quality-src2-tmmluplus-20261215.txt`, [result](docs/engine-experiments.md#result-of-this-run)). GPQA Diamond, one sample per item against four, scored 91.41% against 90.28% (`results/quality-x3-20261209.txt`).

IQ3_S on Strata 0.1.45 (config SHA-256 `e3e5a7b4…`), in decision 0004's runs `ab3-iq3s-1` and `ab3-iq3s-2` of 2026-10-20, before the three fixes of decision 0009. The fixes' A/B found no metric worse by more than its limit (`results/AB-backports-0.1.45.md`). With one request at a time, the first token came 2.3–2.8 s after a short prompt was sent, 11.0–11.8 s after 4.4K tokens and 41.0–41.8 s after 32K. With four clients at once, a run's median round gave 94.6–95.0 tokens per second together, and its median request 26.9–27.0 tokens per second after its first token.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/speed-dark.svg">
  <img src="docs/images/speed.svg" width="960" alt="Time to the first token by prompt length, and tokens per second with 1, 2 and 4 clients at once.">
</picture>

<sub>From the runs' records ([decision 0004](docs/decisions/0004-iq3-s.md)). Left: every request of their `replicate` test, three per prompt and run, with reasoning off, at most 256 tokens per answer and nothing served from the prompt cache (`results/stress.jsonl`). The test is modelled on a [community benchmark on four Tesla P100 cards](https://github.com/Niko1221/Strata/blob/477ac13cbe8e582c20484871ce459d20d82df09d/bench/results/2026-10-06-community-4x-tesla-p100/README.md) in Strata's repository. Right: Strata's `tools/serve_load.py`, at most 512 tokens per answer, three rounds per run (`results/ab3-iq3s-*-serve_load.json`). "All clients together": the tokens all clients received in a round, over the round's time, for a run's median round. "A request": a request's tokens over its time after its first token, for a run's median request.</sub>

On Strata 0.1.45, deployed on 2026-10-19:

- While a 16K-token prompt was read, 0.1.45's concurrent prompt read cut the longest pause of three users who were generating from about 23 s to 0.50–0.61 s with IQ3_XXS ([section 3.8](docs/deployment-record.md#38-strata-0145-and-its-two-switches-engine-experiments)), the quantization of the same model that the service ran before IQ3_S, and to 0.64–0.88 s with IQ3_S (`results/SCREEN-iq3s-k1-vs-k0.md`; the rounds are in `results/engine-screen.jsonl`).
- GSQ-RCO IQ3_S against IQ3_XXS, two runs of each in the order IQ3_XXS, IQ3_S, IQ3_S, IQ3_XXS and a robustness run of IQ3_S ([decision 0004](docs/decisions/0004-iq3-s.md), `results/AB-iq3s-ab3.md`): IQ3_S read prompts 13.16% (4.4K tokens) and 9.61% (32K) slower, and served 1.92%, 6.47% and 6.53% fewer tokens per second with 1, 2 and 4 clients. It is deployed for its quality: it agrees with Q8_0 more often (top-1 87.69% against 84.46%, Strata's QUANTS.md at v0.1.45) and scores higher on ISTA-DASLab's model card.

The ZFS read-ahead hint problem, measured on Strata 0.1.43.1 with IQ3_XXS: with the per-layer embedding (PLE) table locked in RAM (`--ple-io ram`), the engine still sends one `madvise(MADV_WILLNEED)` hint per PLE row, and so does 0.1.45. OpenZFS turns each hint into an ARC prefetch of the 128 KiB record that holds the row (the dataset's record size: `results/zfs-dataset-20261022.txt`), and reads the record from disk when it is not in the ARC, ZFS's read cache. One 16K-token prompt read 15.5–17.8 GB from disk, and prefill ran at 407–440 tok/s. With `--no-ple-prefetch`, which the service runs with, prefill ran at 692–706 tok/s ([section 4](docs/deployment-record.md#4-problems-found-in-this-deployment-by-impact)).

<details>
<summary>Earlier, on Strata 0.1.43.1 with IQ3_XXS: speed with short prompts, the layer split, long prompts and conversation parking</summary>

The engine ran until 2026-10-19, the model until 2026-10-20.

- Four users with short prompts reached 100.0 tok/s in total. One user decoded at 48.7–52.0 tok/s with multi-token prediction ([section 3.1](docs/deployment-record.md#31-one-user-and-short-prompts-deployed)).
- Moving the layer split from 12/24/36 to 13/26/38 raised four-user decode from 85.9 to 100.6 tok/s. IQ3_S runs 13/25/38 ([section 2](docs/deployment-record.md#2-how-the-final-configuration-differs-from-the-original-setup-guide)).
- Long prompts paused the other users. While a 16K-token prompt was read, users who were generating stopped for about 23 s. When four 16K-token prompts arrived at once, the last user waited 94.4 s for the first token ([section 3.2](docs/deployment-record.md#32-long-inputs-and-concurrent-users-the-main-p100-limit-deployed)).
- With 8 GiB of RAM for conversation parking, multi-turn conversations stayed cached while six clients competed for four slots. Cache reuse went from 0/16 to 16/16, and the median time to first token from 38.8 s to 20.2 s ([section 3.4](docs/deployment-record.md#34-conversation-parking)).

</details>


## Current state of the service

| Item | Details |
|---|---|
| Service | `strata-q3.service`, 4 slots (requests served at once), 32K context each; clients need an API key |
| Access | `127.0.0.1:8080`, and `strata-gateway-proxy.socket` for the lab's LLM gateway, on the overlay network's interface only ([decision 0008](docs/decisions/0008-gateway-through-a-forwarder-on-the-overlay.md)) |
| Engine | Strata 0.2.28 with [`patches/strata-0.2.28`](patches/README.md) (commit `25f6d3d2f`: `cache_salt` since 2026-12-24, [decision 0012](docs/decisions/0012-cache-salt-patch-on-0.2.28.md); two pipelined windows since 2026-12-27 for a request that is alone and has no penalty, [decision 0013](docs/decisions/0013-pipelined-windows-with-two-engine-patches.md)) in `~/dev/strata`, run from its `terminal/`, built with CUDA 12.9 for `sm_60` only, with X3 (`--batch-mtp`, `STRATA_PIPED_MTP=1`, `STRATA_BATCH_SELF_COMMIT=0`) and `STRATA_IO_PREFETCH=0` since 2026-12-20 ([decision 0011](docs/decisions/0011-strata-0.2.28-with-x3-again.md); also on 2026-12-09, [decision 0010](docs/decisions/0010-strata-0.2.28-with-batch-mtp-drafts.md)). It has the three fixes of [decision 0009](docs/decisions/0009-three-upstream-fixes-on-0.1.45.md); 0.1.45 with them is kept at `~/dev/strata-0.1.45-fixes` |
| Model | ISTA-DASLab's Qwen3.8-Flash-Next GSQ-RCO IQ3_S (revision `ed59f92`), since 2026-10-20 ([decision 0004](docs/decisions/0004-iq3-s.md)); IQ3_XXS before |
| Configuration | Output of `tools/configure_strata_q3.py --profile deployed --model iq3_s --reserve-mib 1024`; without its `api_key` it matches `config/strata-iq3_xxs.deployed.json` (SHA-256 `73171913…`) |
| Upstream | ZFS read-ahead hint problem: on 2026-12-08, issue #2281 is closed ([follow-up comment](https://github.com/Niko1221/Strata/issues/2281#issuecomment-6216816902)), [PR #2918](https://github.com/Niko1221/Strata/pull/2918) is open, now for the hints of a table whose lock was refused, and upstream has stopped the hints for a locked table in `eae0e2f63` and `188b6b1f0`, first released in 0.2.29, after the 0.2.28 measured here |

## Repository layout

| Path | Purpose |
|---|---|
| `config/` | Desired state: the tool arguments in `profile.conf`, snapshots of the Strata config, the SHA-256 list of the deployed files, the venv's package list and the host units' states |
| `systemd/` | systemd units, a drop-in and the logrotate rule, installed to `/etc` |
| `scripts/` | Scripts that run on the host: the pre-start check, the wait for the model load, the watchdog, the status and drift checks, the host units' check, the installer for system files, the repository self-test and the deploy script |
| `tools/` | `configure_strata_q3.py`, which turns the config that Strata's `setup.sh` writes into the deployed configuration |
| `tests/` | Unit tests, and the stub harnesses of the `bench/` drivers |
| `bench/` | Load, latency and robustness tests, A/B tests of engine versions, switches and models, tracing, and the engine build script |
| `results/` | Raw test results ([index](results/README.md)) |
| `patches/` | Strata commits to apply to a release: upstream ones, and one written for this service ([list](patches/README.md)) |
| `examples/requests/` | Example API requests |
| `docs/` | Documentation, listed below. `docs/images/`: this page's figures and `readme_figures.py`, which draws them from measured runs |
| `.github/workflows/` | CI: `test.yml` runs `scripts/test.sh --repo-only --harnesses --jobs 6` |

## Install and use

[Rebuilding the deployment from scratch](docs/runbooks/rebuild.md) is the procedure for the deployment of 0.1.45 with its three fixes and IQ3_S on a new VM that replaces this machine; it has not been rewritten for 0.2.28. It has not been run on one. Most of its file steps were rehearsed in a sandbox on this machine on 2026-10-30, before the three fixes; applying and building them (steps 3 and 6) was not rehearsed. Do not run its steps on this machine: they would change the files the service runs. To reinstall only the files in `/etc` and `/usr/local/sbin`, run `scripts/install-system-files.sh` (with `--dry-run` first to see what it would install).

```bash
scripts/check-deployment.sh        # service status; exits with 1 if it finds a problem
scripts/check-drift.sh             # whether the machine and the running service match the repository
scripts/test.sh                    # repository self-test; run it before each commit (CI also runs the stub harnesses)
scripts/deploy.sh                  # whether origin/main can be deployed here (runs its checks); --apply deploys it
sudo systemctl restart strata-q3   # stops the service for its users for about 9–13 minutes (590 s, 663 s and 752 s on 0.2.28 with X3: results/deploy-0228-x3-20261209.txt, results/deploy-0228-x3-20261220.txt, results/deploy-0228-salt-20261224.txt; 625 s on 0.1.45: results/rollback-0145-20261209.txt)
```

## Documentation

| Document | Contents |
|---|---|
| [Daily operations](docs/runbooks/operations.md) | Status, start and stop, logs, test requests, recovery from the failed state, preparation for long tests, rerunning the benchmarks |
| [Changing the configuration](docs/runbooks/change-config.md) | Changing Strata parameters, systemd units or the watchdog, and letting the gateway in |
| [Deploying a commit from GitHub](docs/runbooks/deploy.md) | Bringing this checkout up to a newer `main` whose `test` workflow passed |
| [Rebuilding the deployment from scratch](docs/runbooks/rebuild.md) | CUDA 12.9.1, the Strata 0.1.45 tree and its patches, setup, the engine build, IQ3_S's files and pack, the config, the systemd install and the engine screen on a new VM, and which steps the rehearsal of 2026-10-30 checked |
| [Evaluating and upgrading Strata](docs/runbooks/upgrade-strata.md) | Building a new release, comparing it with the deployed one, and what an upgrade to 0.2.x changes here |
| [System changes and how to undo them](docs/reference/system-changes.md) | Everything the deployment changed outside the repository |
| [Deployment record](docs/deployment-record.md) | The evidence for each setting, measured results, known limits and the test method |
| [Engine experiments](docs/engine-experiments.md) | Plans, criteria and results of the engine screens: switches of 0.1.45 with IQ3_XXS and IQ3_S, the three upstream fixes, and Strata 0.2.28 |
| [Upstream posts](docs/upstream/) | What was posted to Strata's tracker: [a comment on issue #2281](docs/upstream/issue-2281-comment.md), [issue #8951](docs/upstream/issue-8951.md) (the drafting note of 0.2.28), [PR #2918](docs/upstream/pr-2918.md) with [a comment](docs/upstream/pr-2918-comment.md) and [a reply on its rebase](docs/upstream/pr-2918-rebase-comment.md), its [reduced version](docs/upstream/pr-2918-reduced.md) and [reply to its triage](docs/upstream/pr-2918-triage-reply.md), and bug reports [#2990](docs/upstream/issue-2990.md) (fixed upstream in 0.2.7) and [#2991](docs/upstream/issue-2991.md) (closed upstream on 2026-11-05 with other old issues). [Candidates](docs/upstream/candidates.md): findings not yet posted |
| [Test results](results/README.md) | Index of the raw output files and the commands that regenerate the summaries |
| [Changelog](CHANGELOG.md) | Changes by date |
| [Contributing](CONTRIBUTING.md), [Security policy](SECURITY.md), [Instructions for coding agents](AGENTS.md) | How to report problems and send changes, and the rules for coding agents |

<details>
<summary>Decision records</summary>

The records are in [`docs/decisions/`](docs/decisions/):

- [0001](docs/decisions/0001-keep-ops-repo-separate-from-strata.md): keep this repository separate from Strata
- [0002](docs/decisions/0002-repository-layout.md): repository layout
- [0003](docs/decisions/0003-ci-on-github-deploy-by-pull.md): CI on GitHub, deployment pulled by this machine
- [0004](docs/decisions/0004-iq3-s.md): IQ3_S, 6 GiB RAM floors and a 2 GiB ARC
- [0005](docs/decisions/0005-strata-0.1.45-group-sort-concurrent-read.md): Strata 0.1.45 with its grouped prompt sort and concurrent prompt reads
- [0006](docs/decisions/0006-harnesses-in-ci-checks-by-hand.md): the stub harnesses run in CI, and commits that change the checks are deployed by hand
- [0007](docs/decisions/0007-memory-limit-of-the-maintainers-account.md): the maintainer's account may use at most 6 GiB of RAM and no swap
- [0008](docs/decisions/0008-gateway-through-a-forwarder-on-the-overlay.md): the LLM gateway reaches the service through a forwarder on the overlay network
- [0009](docs/decisions/0009-three-upstream-fixes-on-0.1.45.md): three upstream fixes on 0.1.45
- [0010](docs/decisions/0010-strata-0.2.28-with-batch-mtp-drafts.md): Strata 0.2.28 with the batch slots' MTP drafts (X3), rolled back the same day
- [0011](docs/decisions/0011-strata-0.2.28-with-x3-again.md): Strata 0.2.28 with X3 again, after the whole-benchmark TMMLU+ run
- [0012](docs/decisions/0012-cache-salt-patch-on-0.2.28.md): a patch on 0.2.28 that keeps cached prompts apart by `cache_salt`
- [0013](docs/decisions/0013-pipelined-windows-with-two-engine-patches.md): two pipelined windows for a request that is alone, with two engine patches
- [0014](docs/decisions/0014-vram-reserve-1024.md): a VRAM reserve of 1024 MiB per card

</details>

## Changing this repository

1. Change the repository first, then apply the change to the machine. For Strata settings, follow [Changing the configuration](docs/runbooks/change-config.md). For system files, use `scripts/install-system-files.sh`.
2. Commit only after `scripts/test.sh` passes, with an entry in `CHANGELOG.md`. After the commit, `scripts/check-drift.sh` in this checkout must report `no drift` (before the commit, it reports the change as drift). In another checkout or worktree, it passes only at the commit of this one; `scripts/check-drift.sh --candidate` compares the machine with that tree instead. After a push, the `test` workflow on GitHub must pass too.
3. Record each important decision in `docs/decisions/` (template: [adr-template.md](docs/decisions/adr-template.md)).
4. Keep the checkout at `~/dev/p100-q3-deployment`: `strata-q3.service` calls the scripts in `scripts/` by absolute path.
5. A change made outside this checkout, such as a pull request or a push from another clone, reaches the machine through `scripts/deploy.sh`. A change to what is installed outside the checkout, or to the checks themselves, is deployed by hand ([Deploying a commit from GitHub](docs/runbooks/deploy.md)).

## License

Apache-2.0, see [`LICENSE`](LICENSE). Some files in `results/` contain excerpts of Strata's documentation and code, and `patches/` holds commits of Strata, which are under the MIT License: see [`results/LICENSE-strata.txt`](results/LICENSE-strata.txt).

Maintainer: [thc1006](https://github.com/thc1006).
