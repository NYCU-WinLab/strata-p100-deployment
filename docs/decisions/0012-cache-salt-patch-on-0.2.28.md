---
status: accepted
date: 2026-12-24
decision-makers: thc1006
---

# Run Strata 0.2.28 with the cache_salt patch

## Context and Problem Statement

Strata 0.2.28 continues a request from any cached state that starts with the same tokens (the live session, the batch
slots and the parked conversations), whoever sent it, and `usage.prompt_tokens_details.cached_tokens` says how many
tokens it took. On the engine deployed before this change, a request with another `cache_salt` or with none reused 4792 of 4797 tokens of
the request before it: the engine does not know the field (`results/switch-salt-20261224-old-salt.txt`).

[`patches/strata-0.2.28/`](../../patches/README.md) is one commit on top of 0.2.28, written for this service: a request
with `cache_salt` continues only from states read under the same value (pull request #35).

## Considered Options

1. Build and run 0.2.28 with the patch
2. Run 0.2.28 as released, with the patch kept in `patches/` only

## Decision Outcome

Chosen option: "Build and run 0.2.28 with the patch", because a caller that sends `cache_salt` then shares cached states
only under that value, and a request without the field is served as before.

### Consequences

- Good, because a gateway can keep its users' cached prompts apart, one value for each.
- Bad, because the tree is no longer an upstream commit: an upgrade has to carry the patch or drop the isolation. Its
  pull request says that 0.2.40 needs a hand merge in five files.
- Bad, because two users who send the same long prompt under different values each read it in full.
- Bad, because the effect on speed is not measured.
- The binary is not a full build: the four C++ objects that depend on the patch were compiled and linked with the
  objects of the engine deployed before (`results/build-0228-salt-20261224.txt`); `BUILD.json` is that engine's with `src`
  set by hand. A full build of the same commit gives another sha256, as any rebuild does.
- The binary first runs on the GPUs at the switch; a check of Confirmation that fails there rolls the switch back.

### Confirmation

`scripts/check-drift.sh` (the tree at `3cca586da`, the engine's sha256), `scripts/check-deployment.sh` (`engine.cache_salt`
in `/metrics`), and `bench/switch_check.py`: `outputs` sends nine requests whose answers must hold given strings, and
`salt` sends one prompt with `cache_salt` A, A, B and without it, of which only the second may reuse it.

At the switch on 2026-12-24 all of them passed (`results/deploy-0228-salt-20261224.txt`). The second request reused 4793 tokens alone and 4794 with
three other requests running, and the third and fourth reused none (`results/switch-salt-20261224-new-salt.txt`).

## More Information

The engine and `terminal/serve/server.py` change together, so the whole tree is switched
([upgrade runbook](../runbooks/upgrade-strata.md#the-window-for-a-02x-tree)). The tree without the patch is kept at
`~/dev/strata-0.2.28-nosalt`.
