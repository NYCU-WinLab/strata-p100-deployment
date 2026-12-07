---
status: accepted
date: 2026-12-08
decision-makers: thc1006
---

# Run Strata 0.1.45 with three upstream fixes, built here

## Context and Problem Statement

The service runs Strata 0.1.45 (`477ac13cb`). Upstream released 0.2.28 on 2026-12-05
([release](https://github.com/Niko1221/Strata/releases/tag/v0.2.28)), and three of its fixes bear on this service:

- [#1503](https://github.com/Niko1221/Strata/issues/1503) (`f8ff3420d`, first in 0.2.7): with `--batch` and
  conversation parking, a park could reuse another conversation's K/V, and the restored conversation then continued
  from the other one's content. The service runs with both: `"parallel": 4` makes `server.py` pass `--batch 4`, and
  parking is on. 0.1.45's `copy_from_slot` does not drop the retained K/V. In the engine log since 2026-10-19, 21 parks
  reused K/V, and none followed the order the issue shows (`results/park-reuse-scan-20261208.txt`).
- [#4271](https://github.com/Niko1221/Strata/issues/4271), part 1 (`c08fd2ecc`, first in 0.2.11): a streaming client
  that stops reading holds the engine until TCP gives up. Decision 0008 names the case: a gateway that vanishes
  during a stream.
- [#4274](https://github.com/Niko1221/Strata/issues/4274) (`adf7324fe`, first in 0.2.16): on sm_60, the compiler may
  give the accumulator of the `vmad` fallback of `__dp4a` the register of an input. The deployed engine has no such
  case, and neither has the patched build (`results/vmad-alias-20261207.txt`), but another build of the same source
  can.

## Considered Options

1. 0.1.45 with the three upstream commits, built here
2. 0.1.45 as it is
3. Strata 0.2.28

## Decision Outcome

Chosen option: 1, because the changes are small (`git diff --stat 477ac13cb 58912b24b`: 11 lines of
`src/program/generate.cpp` and 11 of its SYCL copy, 28 of `conversation_cache.hpp`, 4 of `dp4a.hpp` and 9 of
`serve/server.py`, besides tests), and the A/B against the deployed engine found no regression: no metric worse by
more than its limit, and the same answers to the 12 requests of the prefill and decode phases
(`docs/engine-experiments.md`, `results/AB-backports-0.1.45.md`).

- The A/B looked for regressions only: none of its requests restored a conversation, so no park reused K/V
  (`results/park-reuse-scan-bp-20261208.txt`), no stream stalled, and neither engine has an aliased `vmad` chain.
  That the fixes work rests on upstream's tests and on the conversation cache's unit test, which passes with 0001's
  new cases (`results/conversation-cache-test-20261208.txt`).
- `patches/strata-0.1.45/` holds the three commits without the authors' email addresses. Applied on `477ac13cb` with
  the committer `patches/README.md` names, they give `58912b24b64837a9c67d48b565b00166ff1e0c1b`, which
  `config/deployed-artifacts.sha256` pins. The deployed engine is the build the A/B ran, an incremental build in
  `~/dev/strata-0.1.45-bp`; a clean build was not compared with it.
- Upstream `01e404c14` (#2526) was left out: on this service it parks nothing, as `park_slot` returns when MTP is on
  without batch MTP (`docs/engine-experiments.md`).

### Consequences

- Good, because a park can no longer reuse K/V that belongs to another conversation.
- Good, because a stalled stream frees the engine after 60 s.
- Bad, because the deployed source is no longer an upstream commit: a rebuild applies the patches
  ([rebuild](../runbooks/rebuild.md), steps 3 and 6), and the next upgrade must check whether its release has them.
- Bad, because the timeout is for a whole write: a client that reads slower than the stream is produced, while the
  socket buffers are full, could be cut after 60 s.

### Confirmation

`scripts/check-drift.sh` checks that `~/dev/strata` is at the pinned commit, with its files, and the engine's sha256.

## Pros and Cons of the Options

- Option 2: bad, because #1503 can continue one user's conversation from another's, and the service has users
  through the gateway since decision 0008.
- Option 3: bad, because it can only be built here: its CUDA 12 package needs driver 575.51 or newer
  (`tools/packaging/build_cuda_linux.sh:21` and `docs/OLDER_GPUS.md` at v0.2.28; this machine has 535.230.02). On
  P100 it reads prompts on another path from 0.2.14 on (`engine/include/strata/prefill/gp100_prompt_default.hpp`), and
  an open report, [#5536](https://github.com/Niko1221/Strata/issues/5536), gives about 30% slower prompt reading and
  decoding from 0.2.10 on, on two RTX 3060 with IQ3_S and MTP. It is measured separately.

## More Information

Re-evaluate at the next upgrade: a release with all three fixes makes `patches/strata-0.1.45/` obsolete.
