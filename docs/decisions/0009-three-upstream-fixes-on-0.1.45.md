---
status: accepted
date: 2026-12-08
decision-makers: thc1006
---

# Run Strata 0.1.45 with three upstream fixes, built here

## Context and Problem Statement

The service runs Strata 0.1.45 (`477ac13cb`). Upstream is at 0.2.28 (2026-12-05), and three of its fixes bear on this
service:

- #1503 (`f8ff3420d`, in 0.2.7): with `--batch` and conversation parking, a park could reuse another conversation's
  K/V, and the restored conversation then continued from the other one's content. The service runs with both:
  `"parallel": 4` makes `server.py` pass `--batch 4`, and parking is on. 0.1.45's `copy_from_slot` does not drop the
  retained K/V. The engine log since 2026-10-19 holds no park that followed the sequence the issue shows.
- #4271 part 1 (`c08fd2ecc`, in 0.2.11): a streaming client that stops reading holds the engine until TCP gives up.
  Decision 0008 names the case: a gateway that vanishes during a stream.
- #4274 (`adf7324fe`, in 0.2.16): on sm_60, the compiler may give the accumulator of the `vmad` fallback of `__dp4a`
  the register of an input. The deployed engine has no such case (`results/vmad-alias-20261207.txt`), but another
  build of the same source can.

Upgrading to 0.2.28 is a separate question: its CUDA 12 package needs driver 575.51 or newer (535.230.02 here), and it
has another layout and another prompt path.

## Considered Options

1. 0.1.45 with the three upstream commits, built here
2. 0.1.45 as it is
3. Strata 0.2.28

## Decision Outcome

Chosen option: 1, because it fixes the three faults with small changes (`git diff --stat`: 11 lines of `generate.cpp`,
28 of `conversation_cache.hpp`, 4 of `dp4a.hpp` and 9 of `serve/server.py`, besides tests), and the A/B found no metric worse by more than its limit and the
same answers for every request that runs alone (`docs/engine-experiments.md`, `results/AB-backports-0.1.45.md`).

- `patches/strata-0.1.45/` holds the three commits without the authors' email addresses. Applied on `477ac13cb` with
  the committer `patches/README.md` names, they give `58912b24b64837a9c67d48b565b00166ff1e0c1b`, which
  `config/deployed-artifacts.sha256` pins.
- Upstream `01e404c14` (#2526) was left out: on this service it parks nothing, as `park_slot` returns when MTP is on
  without batch MTP.

### Consequences

- Good, because a parked conversation can no longer continue from another one's content.
- Good, because a stalled stream frees the engine after 60 s.
- Bad, because the deployed source is no longer an upstream commit: a rebuild applies the patches
  ([rebuild](../runbooks/rebuild.md), steps 3 and 6), and the next upgrade must check whether its release has them.
- Bad, because the timeout is for a whole write: a client that reads slower than the stream is produced, while the
  socket buffers are full, could be cut after 60 s.

### Confirmation

`scripts/check-drift.sh` checks that `~/dev/strata` is at the pinned commit, with its files, and the engine's sha256.

## Pros and Cons of the Options

- Option 2: bad, because #1503 can mix two users' conversations, and the service now has users through the gateway.
- Option 3: bad, because it can only be built here, not installed (its driver floor), its P100 prompt path and
  defaults differ, and an open report (#5536) gives 30% slower decoding with IQ3_S and MTP on two cards since 0.2.10.
  It is measured separately.

## More Information

Re-evaluate at the next upgrade: a release with all three fixes makes `patches/strata-0.1.45/` obsolete.
