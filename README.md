# Strata on 4× Tesla P100: Qwen3.8-Flash-Next

The configuration, operations scripts and measurements of a production LLM service. [Strata](https://github.com/Niko1221/Strata) serves Qwen3.8-Flash-Next, a mixture-of-experts model, in ISTA-DASLab's GSQ-RCO IQ3_S quantization on four Tesla P100 16 GB cards (Pascal, `sm_60`). One lab uses it through OpenAI-compatible and Anthropic-compatible APIs.

## Speed

Measured on the running service on 2026-12-27, with reasoning off and temperature 0, in two runs on one engine start (`perf-20261227-1` and `perf-20261227-2`). The only other traffic during the runs was a short request, for 8 tokens, every five minutes ([record](results/perf-20261227-traffic.txt)).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/speed-dark.svg">
  <img src="docs/images/speed.svg" width="480" alt="Seconds to the first token, one request at a time: 219–286-token prompts 1.6–1.9 s, 4.4K-token prompts 10.6–11.0 s, 32K-token prompts 40.7–41.2 s.">
</picture>

<sub>Every request of the runs' `replicate` test: three per prompt and run, one at a time, at most 256 tokens per answer, nothing from the prompt cache (`results/stress.jsonl`). The test is modelled on a [community benchmark on four Tesla P100 cards](https://github.com/Niko1221/Strata/blob/477ac13cbe8e582c20484871ce459d20d82df09d/bench/results/2026-10-06-community-4x-tesla-p100/README.md).</sub>

Several clients at once, with prompts of about 65 tokens and answers of up to 512 tokens:

| Clients | Seconds to the first token | Tokens per second, all clients together | Tokens per second, each request after its first token |
|---|---|---|---|
| 1 | 0.8 | 42.3–42.9 | 45.2–46.3 |
| 2 | 1.2 | 71.1–72.1 | 39.8 |
| 4 | 2.1–2.2 | 110.7–111.1 | 31.9–32.0 |

<sub>Strata's `tools/serve_load.py`, three rounds per run (`results/perf-20261227-*-serve_load.json`): the median first token, the median round's total and the median request. The two numbers of a range are the two runs.</sub>

While a long prompt is read, the other users slow down. When a 16K-token prompt arrived while three users were generating, they went from 37–41 to 7.6–8.6 tokens per second each, and the new answer started 28 s later. When four 16K-token prompts arrived at once, the first answer started 24 s later and the last 102–107 s later (`results/perf-20261227-*-four_user.jsonl`, `admit` and `burst`).

## How it runs

The engine splits the model's 48 layers over the four cards, and each token passes them in turn. The cards hold 98% of the experts. The other experts, the per-layer embedding table and the conversations parked between turns are in RAM.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/deployment-dark.svg">
  <img src="docs/images/deployment.svg" width="480" alt="Clients, server.py, one Strata engine on four Tesla P100 cards with their layers and memory, and host RAM.">
</picture>

<sub>Run `perf-20261227-1`: the engine's arguments and start-up lines (`results/perf-20261227-1-arm.txt`), and the most memory in use on each card and the most RAM locked during the run (`results/perf-20261227-1-monitor.csv`). The experts in RAM are those no card holds, and copies of those in card slots that are lent while a prompt is read.</sub>

| Item | Details |
|---|---|
| Engine | Strata 0.2.28 with [three patches](patches/README.md) (commit `25f6d3d2f`), built with CUDA 12.9 for `sm_60`. MTP drafting also when several requests decode at once ([decision 0011](docs/decisions/0011-strata-0.2.28-with-x3-again.md), which also has the answer-quality check against 0.1.45), and two pipelined windows for a request that is alone and has no repetition, frequency or presence penalty ([decision 0013](docs/decisions/0013-pipelined-windows-with-two-engine-patches.md)) |
| Model | Qwen3.8-Flash-Next GSQ-RCO IQ3_S, revision `ed59f92` ([why IQ3_S](docs/decisions/0004-iq3-s.md)) |
| Configuration | Output of `tools/configure_strata_q3.py --profile deployed --model iq3_s --reserve-mib 1024`; without its `api_key` it matches `config/strata-iq3_xxs.deployed.json` (SHA-256 `73171913…`) |
| Slots | 4 requests at once, 32K context each |
| Access | `127.0.0.1:8080` with an API key; lab members come in through the lab's LLM gateway, over an overlay network ([decision 0008](docs/decisions/0008-gateway-through-a-forwarder-on-the-overlay.md)) |
| Host | VMware VM with a ZFS root file system |

Why each setting is what it is, with its measurements: [deployment record](docs/deployment-record.md).

## Found on this hardware

- ZFS: with the per-layer embedding table locked in RAM, Strata still sent a read-ahead hint for every row, and OpenZFS read from disk for the rows that were not in its cache. On 0.1.43.1 with IQ3_XXS, one 16K-token prompt read 15.5–17.8 GB and prefill ran at 407–440 tok/s. With `--no-ple-prefetch` added, which the service still uses, it ran at 670–682 tok/s (`results/ple_prefetch_console.txt`, [section 4](docs/deployment-record.md#4-problems-found-in-this-deployment-by-impact)). Upstream stopped the hints for a locked table in 0.2.29. [PR #2918](https://github.com/Niko1221/Strata/pull/2918) from this work, for a table whose lock is refused, is in 0.2.37.
- With `--pipeline-windows` beside batch slots, 0.2.28 stopped with `verify: timed out at layer 0` on a request decoded alone after a prompt had borrowed experts. A patch here avoids it ([decision 0013](docs/decisions/0013-pipelined-windows-with-two-engine-patches.md)); upstream's fix, [#9342](https://github.com/Niko1221/Strata/pull/9342), is in 0.2.37.

## Operate

```bash
scripts/check-deployment.sh   # the service's status; exits with 1 if it finds a problem
scripts/check-drift.sh        # whether the machine and the running service match this repository
scripts/test.sh               # the repository's self-test, before each commit
scripts/deploy.sh             # whether origin/main can be deployed here; --apply deploys it
```

A restart of `strata-q3.service` cuts users off while the model loads: about 9 to 13 minutes (538–752 s on 0.2.28: `results/deploy-0228-*.txt`). The service runs scripts from this checkout, so the checkout stays at `~/dev/p100-q3-deployment`.

Runbooks: [daily operations](docs/runbooks/operations.md), [changing the configuration](docs/runbooks/change-config.md), [deploying a commit](docs/runbooks/deploy.md), [upgrading Strata](docs/runbooks/upgrade-strata.md) and [rebuilding on a new VM](docs/runbooks/rebuild.md). The rebuild runbook is for 0.1.45, not yet for 0.2.28, and has not been run on a VM. Do not run its steps on this machine: they change the files the service runs.

## Documentation

| Document | Contents |
|---|---|
| [Deployment record](docs/deployment-record.md) | The evidence for each setting, measured results, known limits and the test method |
| [Decision records](docs/decisions/) | One for each important choice |
| [Engine experiments](docs/engine-experiments.md) | Plans, criteria and results of the engine tests |
| [Test results](results/README.md) | Index of the raw output files |
| [System changes](docs/reference/system-changes.md) | What was changed on the machine outside this repository, and how to undo it |
| [Upstream posts](docs/upstream/) | What was sent to Strata's tracker, and [findings not yet sent](docs/upstream/candidates.md) |
| [Changelog](CHANGELOG.md), [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Agent instructions](AGENTS.md) | Changes by date; how to report a problem or send a change; the rules for coding agents |

## License

Apache-2.0, see [`LICENSE`](LICENSE). `patches/` holds commits for Strata, and some files in `results/` hold excerpts of its code and documentation, under Strata's MIT License: see [`results/LICENSE-strata.txt`](results/LICENSE-strata.txt).

Maintainer: [thc1006](https://github.com/thc1006).
