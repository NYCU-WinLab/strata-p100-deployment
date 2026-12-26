# Patches for Strata

## `strata-0.1.45/`

`strata-0.1.45/` holds three upstream commits for Strata 0.1.45 (`477ac13cb`), as `git format-patch` wrote them, with
the authors' email addresses left out:

| Patch | Upstream commit | Issue |
|---|---|---|
| 0001 | `f8ff3420d` | #1503 |
| 0002 | `adf7324fe` | #4274 |
| 0003 | `c08fd2ecc`, without `serve/test_serve_robustness.py` | #4271, part 1 |

Applied on `477ac13cb` with a fixed committer, they give the commit `58912b24b64837a9c67d48b565b00166ff1e0c1b`:

```bash
GIT_COMMITTER_NAME=strata-p100-deployment GIT_COMMITTER_EMAIL= \
  git am --committer-date-is-author-date ~/dev/p100-q3-deployment/patches/strata-0.1.45/*.patch
```

Why each one and how they were tested: [docs/engine-experiments.md](../docs/engine-experiments.md#three-upstream-fixes-on-0145-plan-and-criteria).

## `strata-0.2.28/`

Three commits for Strata 0.2.28 (`e654c3151`), written for this service and not upstream commits. 0001 is deployed since
2026-12-24 ([decision 0012](../docs/decisions/0012-cache-salt-patch-on-0.2.28.md)), 0002 and 0003 since
2026-12-27 ([decision 0013](../docs/decisions/0013-pipelined-windows-with-two-engine-patches.md)).
`config/deployed-artifacts.sha256` pins the commit the three give.

| Patch | What it does |
|---|---|
| 0001 | A request's `cache_salt` limits which cached prompt states it continues from |
| 0002 | With `--pipeline-windows`, decode serially, and launch no pipelined window, while experts are lent to a prompt |
| 0003 | `STRATA_BATCH_GRAPH_LIMIT` sets how many batch window layouts a card keeps (64 without it, at least 8); dropping one also frees its deferred commit graphs |

A request may carry `cache_salt`, a non-empty string. It continues only from states read under the same value, in the
live session, the batch slots and the parked conversations. Requests without the field share with each other, as
without the patch. The engine and `terminal/serve/server.py` change together: with `--batch`, the engine's INFO line
has `cache_salt=1`, and the server answers 400 to a `cache_salt` when its engine does not have it.

Without 0002, the engine stopped with `verify: timed out at layer 0` on a request decoded alone after a prompt had
borrowed experts ([record](../results/pw-20261225-old-engine.txt)). Upstream's pull request #9342 fixes the same crash
and captures more graphs, which left 48 MiB free on the first card here.

Applied on `e654c3151` with a fixed committer, they give the commit `25f6d3d2f51e333cc37153394c70352b22f16baa`
(0001 alone gives `3cca586da5326015355e13e14476be12d972b6d7`):

```bash
GIT_COMMITTER_NAME=strata-p100-deployment GIT_COMMITTER_EMAIL= \
  git am --committer-date-is-author-date ~/dev/p100-q3-deployment/patches/strata-0.2.28/*.patch
```

0001's tests run without a GPU: `conversation_cache_salt_test` (CMake option `STRATA_BUILD_CONVERSATION_TESTS`), and in
`terminal/`, `python3 -B -m unittest serve.test_cache_salt`; on the GPUs, `bench/switch_check.py salt` checks it. 0002
and 0003 have no test without a GPU: `bench/pipeline_check.py` sends their requests to a test engine
([run](../results/pw-20261226.jsonl)). The deployed binary was built by compiling the C++ files the patches affect
([0001](../results/build-0228-salt-20261224.txt), [0002 and 0003](../results/build-0228-pw-20261225.txt)).

Strata is under the MIT License, and so are these patches: see [`results/LICENSE-strata.txt`](../results/LICENSE-strata.txt).
