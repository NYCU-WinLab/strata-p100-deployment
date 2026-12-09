### Area

Engine (server: `strata_control/drafting.py`)

### Desktop app, Terminal or source?

Source build, `terminal/serve/server.py` started by a systemd unit on Linux.

### What happened

With `--batch-mtp`, `--batch 4` on a 4-card layer split and `"env": {"STRATA_PIPED_MTP": "1"}` in the config, the server prints at each start

```
[strata] Drafting: none in parallel slots (one token per request and step); a single request still drafts
```

and `/metrics` has the same text in `engine.drafting_note`. The slots do draft. The engine says at start

```
strata generate: STRATA_PIPED_MTP: 4 pipelined groups of 1 slot draft up to 1 MTP proposal per slot each window
strata generate: --batch-mtp: 4 slot drafters on CUDA3 (53 MiB of private K/V state and buffers each, sharing the solo drafter's weights); 12.49 GiB free there
```

and after a phase of four requests

```
strata batch (pipelined, 4 groups of 1): 710 group-steps, 1278 rows in 29750 ms = 43.0 rows/s (admissions included) (568 of 708 proposals kept)
```

Only the note is wrong. The engine's arguments are not changed.

Cause: `batch_mtp_dropped` reads `STRATA_PIPED_MTP` (and `STRATA_BATCH_MTP`, `STRATA_BATCH_MTP_SERIAL`) from `os.environ`, the server's own environment. The engine gets `child_env(cfg)`, which lays the config's `env` over `os.environ` (`server.py`, `for k, v in (cfg.get("env") or {}).items()`). A switch set in the config's `env` reaches the engine but not this check. `slots_draft_nothing` (`STRATA_BATCH_MTP`) and `slot_drafts_run` (`STRATA_BATCH_DF2`) read the environment the same way.

The function is the same in v0.2.28 (`drafting.py:1082`), v0.2.29 (`:1361`) and main 3c18849d1 (`:1382`, the check at `:1394`; called at `:2503`).

A possible fix: give these checks the engine's environment, `os.environ` with `cfg["env"]` over it as `child_env` builds it, instead of `os.environ`. Until then, with `"drafting": "mtp"`, setting the switch in the server's own environment as well removes the note: the check returns False (second case below), and `decide` gives MTP with no reason.

### Smallest steps or command that reproduce it

From `terminal/` of v0.2.28:

```
$ python -c "from strata_control import drafting as d; print(d.batch_mtp_dropped(['--batch-mtp', '--batch', '4', '--layer-split', '13,25,38'], 4, 4))"
True
$ STRATA_PIPED_MTP=1 python -c "from strata_control import drafting as d; print(d.batch_mtp_dropped(['--batch-mtp', '--batch', '4', '--layer-split', '13,25,38'], 4, 4))"
False
```

A start with the switch only in the config's `env` takes the first case.

### Reproduction status

Every start with this config, and in `/metrics` of the running server.

### Strata version

v0.2.28 (e654c3151), built from source (`-DSTRATA_EXPERIMENTAL_SM60=ON`). The code is unchanged in v0.2.29 and main 3c18849d1.

### Graphics card, memory and system

4x Tesla P100-PCIE-16GB (sm_60), driver 535.230.02, CUDA 12.9, Ubuntu 22.04.5, 62 GiB RAM.

### Model, size and settings

Qwen3.8-Flash-Next GSQ-RCO IQ3_S with the MTP layer: `--batch 4 --batch-mtp --layer-split 13,25,38 --spec 4 --batch-groups auto`, config `env` with `STRATA_PIPED_MTP=1` and `STRATA_BATCH_SELF_COMMIT=0`, `"drafting": "mtp"` (the same note without a `drafting` key).

### Logs

The lines above. Related: #8700, where the slots get no `--batch-mtp` and the same note is right.

---

Not part of the issue as posted: posted on 2026-12-09 as https://github.com/Niko1221/Strata/issues/8951, titled
`[Engine] serve: "Drafting: none in parallel slots" when STRATA_PIPED_MTP is in the config's env, while the slots draft`.
The engine lines are from `results/v28c-x3-1-arm.txt` and `results/v28c-x3-1-engine-lines.txt:73`, the server line from
`results/drafting-note-0228-20261209.txt`.
