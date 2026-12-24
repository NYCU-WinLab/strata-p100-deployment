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

One commit for Strata 0.2.28 (`e654c3151`), written for this service and not an upstream commit. It is deployed since
2026-12-24 ([decision 0012](../docs/decisions/0012-cache-salt-patch-on-0.2.28.md)): `config/deployed-artifacts.sha256`
pins the commit it gives.

| Patch | What it does |
|---|---|
| 0001 | A request's `cache_salt` limits which cached prompt states it continues from |

A request may carry `cache_salt`, a non-empty string. It continues only from states read under the same value, in the
live session, the batch slots and the parked conversations. Requests without the field share with each other, as
without the patch. The engine and `terminal/serve/server.py` change together: with `--batch`, the engine's INFO line
has `cache_salt=1`, and the server answers 400 to a `cache_salt` when its engine does not have it.

Applied on `e654c3151` with a fixed committer, it gives the commit `3cca586da5326015355e13e14476be12d972b6d7`:

```bash
GIT_COMMITTER_NAME=strata-p100-deployment GIT_COMMITTER_EMAIL= \
  git am --committer-date-is-author-date ~/dev/p100-q3-deployment/patches/strata-0.2.28/*.patch
```

Its tests run without a GPU: `conversation_cache_salt_test` (CMake option `STRATA_BUILD_CONVERSATION_TESTS`), and in
`terminal/`, `python3 -B -m unittest serve.test_cache_salt`. The deployed binary was built by
compiling the four C++ files it affects ([record](../results/build-0228-salt-20261224.txt)); on the GPUs,
`bench/switch_check.py salt` checks it.

Strata is under the MIT License, and so are these patches: see [`results/LICENSE-strata.txt`](../results/LICENSE-strata.txt).
