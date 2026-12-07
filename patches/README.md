# Patches for Strata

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

Strata is under the MIT License, and so are these patches: see [`results/LICENSE-strata.txt`](../results/LICENSE-strata.txt).
