# Evaluating and upgrading Strata to a new upstream release

- When to use: upstream has published a new release, and you need to decide whether it is worth upgrading.
- Prerequisites: `~/dev/strata-git` (a partial clone of upstream, `--filter=blob:none`), and a time window in which you can stop the service (each A/B run needs one restart; the 0.1.44.1 evaluation had 5 runs, 18:37–21:37: `results/ab-v441-driver.log`). Run the commands below from the repo root.
- Last verified:
  - Steps 3 and 4 (the config for the new tree, `ab_versions.sh` and `ab_summary.py`): used on 2026-10-16 to evaluate 0.1.44.1 (the files were in `deploy/` at the time).
  - `bench/build-engine.sh`: run on 2026-10-18 against the 0.1.45 tree, which was already built; no files needed recompiling.
  - The 0.1.45 A/B on 2026-10-17 compared the hint on and off, the patch, `--ple-io mmap`, and the per-layer embedding (PLE) file on ext4. It had no 0.1.43.1 arm.
  - Step 6: done on 2026-10-19 to switch from 0.1.43.1 to 0.1.45 (`results/deploy-0.1.45-20261019.txt`); the old tree, a zip then, was moved with `mv`. Done again on 2026-12-08 to switch to 0.1.45 with the patches, with `git worktree move` for both trees and `~/dev/strata-0.1.45-orig` as the old tree's name (`results/deploy-backports-20261208.txt`).

## Steps

Since 2026-12-20 the deployed tree is 0.2.28 ([decision 0011](../decisions/0011-strata-0.2.28-with-x3-again.md); also on 2026-12-09); the steps below were written for 0.1.x, and [What an upgrade to 0.2.x changes here](#what-an-upgrade-to-02x-changes-here) says where 0.2.x differs. From 2026-12-08 to 2026-12-20, but for 2026-12-09, it was 0.1.45 with the three commits of `patches/strata-0.1.45/` ([decision 0009](../decisions/0009-three-upstream-fixes-on-0.1.45.md)). For a new release, check that it has each of them (`patches/README.md` names the upstream commits; `git -C ~/dev/strata-git merge-base --is-ancestor <commit> <tag>`), and carry the ones it lacks.

`~/dev/strata` is itself a worktree of `~/dev/strata-git` since 2026-10-19. Move it with `git worktree move`, never with `mv`: after a `mv`, git refuses the next `worktree move` ("is a missing but already registered worktree"), and `move -f` would drop the old tree's git record. Give the old tree a name no other directory has (`~/dev/strata-0.1.45` is taken by an experiment tree).

1. Read the release notes, and check the state of the PLE read-ahead hint:
   ```bash
   git -C ~/dev/strata-git fetch origin tag <tag>
   git -C ~/dev/strata-git show <tag>:src/kernels/ngram.cpp | grep -n 'if (impl_->locked) return'
   ```
   No output means that the release does not have the line of PR #2918's first version (`7114105c8`; v0.1.45 does not), so it must also keep `--no-ple-prefetch` unless upstream fixed it in another way. v0.2.29 skips the hints in another way (see [What an upgrade to 0.2.x changes here](#what-an-upgrade-to-02x-changes-here)). In any release without the line, read `PleTable::gather_batch` to check whether it still issues the hint when the table is locked.
2. Build the new release in a separate directory, without touching `~/dev/strata`:
   ```bash
   git -C ~/dev/strata-git worktree add --detach ~/dev/strata-<version> <tag>
   grep '^LLAMA_CPP_COMMIT' ~/dev/strata/setup.py ~/dev/strata-<version>/setup.py   # copy llama.cpp directly only if the two lines are identical
   cp -a ~/dev/strata/third_party/llama.cpp ~/dev/strata-<version>/third_party/
   bench/build-engine.sh ~/dev/strata-<version> <version>
   ```
   Expected: the last line is `built … engine sha256 …`. If it prints `build failed` and the end of `build.log` that it shows has a compiler that was killed (`Killed signal terminated program …`, or `Killed`), and `oom_kill` in `/sys/fs/cgroup/user.slice/user-1003.slice/memory.events` went up, the build passed the account's 6 GiB limit: lift the limit for the build as [Daily operations](operations.md#the-memory-limit-of-the-maintainers-account) says, or lower `-j` in `bench/build-engine.sh`.
3. Create the config for the new tree: the live config, with `exe`, `cwd` and `log` pointing to the new tree. Save it as `~/dev/strata-<version>/strata-iq3_xxs.json`. To test with read-ahead on (arm C), also save a copy without `--no-ple-prefetch` as `strata-iq3_xxs-prefetch.json`. `make()` in `bench/make_v045_configs.py` shows how to write them.
4. Run the A/B comparison:
   - First run `sudo systemctl stop strata-q3-health.timer`.
   - Change the `V441=` line of `bench/ab_versions.sh` to the new tree. Its `PY=` line uses `~/dev/strata/.venv`. If the new release has a different `requirements.txt`, first create a venv for the new tree and change this line.
   - Restart each version at least twice, and alternate the order. Use tags that `results/` does not have yet:
     ```bash
     bench/ab_versions.sh A:<old>-1 B:<new>-1 B:<new>-2 A:<old>-2
     python3 -B bench/ab_summary.py <old>-1 <new>-1 <new>-2 <old>-2 > results/AB-<new-version>.md
     ```
     The title in `ab_summary.py` is hard-coded on line 72: change it to the new version number first.
   - When the script ends, also when it fails, it starts the production service again. After the test, run `sudo systemctl start strata-q3-health.timer`, and check that `strata-q3` is active.
5. Decide: add a decision record in `docs/decisions/` (whether to upgrade, and the reasons), and add an entry to `CHANGELOG.md`.
6. Switch over (done on 2026-10-19 for 0.1.45):
   - `serve/server.py` must be replaced together with the engine: switch the whole tree as one unit, never only the engine. Put the new tree at `~/dev/strata` and keep the old one. Every place in `scripts/`, `systemd/`, `tests/`, `tools/` and `bench/` that names `~/dev/strata` then stays right (`grep -rnE 'dev/strata([/"[:space:]}]|$)|"dev" / "strata"' scripts systemd tests tools bench`).
   - `tools/configure_strata_q3.py` names the release that its assumptions about `setup.py`, `serve/server.py` and the engine's options were checked against: the Audited source in the docstring, and `SOURCE_COMMIT` (`58912b24b`, 0.1.45 with the patches, since 2026-12-08), which a test holds equal to the pin in `config/deployed-artifacts.sha256`. Check them against the new release first, then change these two places, and run `scripts/test.sh`.
   - In one commit: the tool's changes, `config/strata-iq3_xxs.deployed.json` (the tool's output from `config/strata-iq3_xxs.setup.json`), and in `config/deployed-artifacts.sha256` the engine, every file next to it, and the config. If the venv changes too, write `config/strata-venv.txt` again in that commit, with the command in its header: `scripts/check-drift.sh` compares each package of the venv, and the sha256 of its `RECORD`, with the file. The commit's preflight refuses the old config, so deploy it by hand ([deploy.md](deploy.md)), in the same window as the switch.
   - Before the window, make a clean worktree of the release with the engine directory of the tree that was measured (the same binary):
     ```bash
     git -C ~/dev/strata-git worktree add --detach ~/dev/strata-<version>-prod <commit>
     cp -a ~/dev/strata-<version>/engine-cuda12 ~/dev/strata-<version>-prod/
     cp -a ~/dev/strata-<version>/third_party/llama.cpp ~/dev/strata-<version>-prod/third_party/   # for bench/build-engine.sh
     ```
   - The window (for a 0.2.x tree, [the window for a 0.2.x tree](#the-window-for-a-02x-tree) instead). `git worktree move` reads a relative target from the directory `-C` names, so give absolute paths. Run the lines one at a time, as on 2026-10-19. If `test.sh` fails, stop there: the service still runs. Put the checkout back to the commit it was on before the pull, and start the watchdog again, as in step 4 of [Deploy by hand](deploy.md#deploy-by-hand). If `cmp` reports a difference or `check-drift.sh` reports drift, do not run the start line until you know the cause:
     ```bash
     sudo systemctl stop strata-q3-health.timer
     git -C ~/dev/p100-q3-deployment pull --ff-only origin main && ~/dev/p100-q3-deployment/scripts/test.sh
     ~/dev/p100-q3-deployment/scripts/install-system-files.sh       # when systemd/ changed; then restart a changed oneshot
     sudo systemctl stop strata-q3                                   # when /metrics says idle
     git -C ~/dev/strata-git worktree move ~/dev/strata ~/dev/strata-<old version>   # a name no directory has
     git -C ~/dev/strata-git worktree move ~/dev/strata-<version>-prod ~/dev/strata
     cp -a ~/dev/strata-<old version>/.venv ~/dev/strata/.venv       # the same path as before; once (again, it makes .venv/.venv)
     cp -p ~/dev/strata-<old version>/strata-iq3_xxs.json ~/dev/strata/
     cd ~/dev/p100-q3-deployment && python3 tools/configure_strata_q3.py ~/dev/strata/strata-iq3_xxs.json $(sed -e 's/#.*//' config/profile.conf)
     scripts/check-drift.sh && sudo systemctl start strata-q3 && sudo systemctl start strata-q3-health.timer
     scripts/check-deployment.sh
     ```
     Expected: `no drift` before the start, `no problems found` after it. The engine's start-up lines show the new version. `check-drift.sh` compares the config without its `api_key`; a `cmp` with the snapshot always differs now that the config has one.

## Rollback

Keep the old tree; do not delete it. The deployed commit's preflight refuses the old tree's config, so the commit goes
back with the tree:

1. `sudo systemctl stop strata-q3-health.timer strata-q3`
2. `git -C ~/dev/strata-git worktree move ~/dev/strata ~/dev/strata-<version>-prod` and `git -C ~/dev/strata-git worktree move ~/dev/strata-<old version> ~/dev/strata` (a tree that is not a worktree, such as 0.1.43.1's zip, with `mv`)
3. Revert the deployment commit on GitHub (`git revert <commit>` in a clone, then push), wait for its `test` run, and run
   `git -C ~/dev/p100-q3-deployment pull --ff-only origin main` and `scripts/install-system-files.sh` (the old units).
   To start sooner, check out the previous commit here first (`git -C ~/dev/p100-q3-deployment switch --detach <previous commit>`).
   Once the revert is on GitHub, run `git -C ~/dev/p100-q3-deployment switch main` and the pull above: `scripts/deploy.sh` refuses a checkout off `main`.
4. `sudo systemctl reset-failed strata-q3` (the unit starts at most 4 times in an hour, and a tree that failed to load may
   have used them up), `sudo systemctl start strata-q3 strata-q3-health.timer`, then `scripts/check-drift.sh` and
   `scripts/check-deployment.sh`.

## What an upgrade to 0.2.x changes here

Read on 2026-12-08 against v0.2.28 (`e654c3151`, built in `~/dev/strata-0.2.28`) and done on 2026-12-09 for the switch
to it ([decision 0010](../decisions/0010-strata-0.2.28-with-batch-mtp-drafts.md)); the service went back to 0.1.45 the same day
and ran 0.2.28 again from 2026-12-20 ([decision 0011](../decisions/0011-strata-0.2.28-with-x3-again.md)). v0.2.28 has the three commits of
`patches/strata-0.1.45/` (`git merge-base --is-ancestor`), so none of those is carried. Since 2026-12-24 the tree carries
`patches/strata-0.2.28/` ([decision 0012](../decisions/0012-cache-salt-patch-on-0.2.28.md)), which an upgrade has to carry or
drop; the upstream commit that the patch applies to is `e654c3151`.

0.2.16 split the tree: the git root holds `engine/` and `terminal/`, and the server runs from `terminal/`
(`terminal/serve/server.py:67`, `ROOT = Path(__file__).resolve().parents[1]`). The server, the venv, the config, the
engine and `data/` are under `terminal/`, and step 6's "every place that names `~/dev/strata` then stays right" no
longer holds. What changed here for it:

- `systemd/strata-q3.service`: `WorkingDirectory` and the three paths of `ExecStart` name `~/dev/strata/terminal`. It
  sets `STRATA_NO_PRESET=1`: otherwise each start lays the active tuning of the user's preset store over the config
  after the preflight has checked it (`terminal/serve/server_parts/http_api.py:488-516`,
  `terminal/strata_control/presets.py`). The logrotate rule names the log under `terminal/`.
- `scripts/strata-preflight.sh`, `scripts/strata-health.sh`, `scripts/check-deployment.sh`: their default directory.
  The preflight's memory gate is 45 GiB: 0.2.28 with X3 takes up to 38.2 GiB at start, about 2–3 GiB more than 0.1.45 (the two are
  measured at different points)
  ([deployment record](../deployment-record.md), "Memory needed to start").
- `tools/configure_strata_q3.py`: `SOURCE_COMMIT` and the audited source name `e654c3151`. It writes and requires
  `--batch-mtp`, `STRATA_PIPED_MTP=1`, `STRATA_BATCH_SELF_COMMIT=0` and `STRATA_IO_PREFETCH=0` (16 env keys), and
  `"drafting": "mtp"`: the arguments of Auto, but Auto starts the engine again without a drafter when a card runs out
  of memory during the load (`nodraft_retry_args`). On this
  machine 0.2.x turns the file tier's io prefetch on unless `STRATA_IO_PREFETCH=0`, and the prefetch turns the
  concurrent read off ([engine experiments](../engine-experiments.md#the-first-0228-call-is-stopped-a-second-screen)).
  It refuses a config with a key of 0.2.x that changes what the engine runs and that it does not follow
  (`UNFOLLOWED_KEYS`). It still lets through `engine_ready_s` (a timeout) and `args_written` (what `setup.py` wrote).
- `config/deployed-artifacts.sha256`: the engine directory is `terminal/engine-cuda12/` and has no
  `libstrata_kq.so`; the config, `data/expert-profile.bin` and the venv are under `terminal/`, and the venv has no
  `.strata-pip.json`. `config/strata-venv.txt` is written from `terminal/.venv` (no cmake or ninja; truststore and
  zstandard added).
- `scripts/check-drift.sh` compares the whole checkout with the pinned commit when the server's directory is its
  `terminal/`, and checks the server's own Python in `terminal/serve/`, `terminal/serve/server_parts/`,
  `terminal/strata_control/` and `terminal/strata_cli/`. Its model of the engine's environment follows 0.2.x's
  `child_env` (`MALLOC_ARENA_MAX`, `GGML_NO_BACKTRACE`, `OMP_NUM_THREADS`, the `STRATA_ROUTE_TAIL_SKIP` default);
  `tests/test_check_drift.py` holds the model to 0.2.28's own functions in the 0.2.x tree (`STRATA_DIR`, else
  `~/dev/strata`, else `~/dev/strata-0.2.28-prod`), and the 0.1.x model to 0.1.45's in `~/dev/strata`,
  `~/dev/strata-0.1.45-fixes` or `~/dev/strata-0.1.45-orig`.
- `bench/`: the A/B, model-switch, model-run, robustness and profile scripts and `make_engine_configs.py` default to
  `~/dev/strata/terminal`. The prompt corpus of `bench/stress_matrix.py` and `bench/engine_screen.py` is read from
  `~/dev/strata-0.1.45-orig` (0.1.45's docs at `477ac13cb`, `corpus_sha` `8c9096f7594a7ce2`, which the engine screens
  used from the IQ3_S screen on), not from the deployed tree.

Not yet changed for 0.2.x:

- Step 1: the file is `engine/src/kernels/ngram.cpp`; with the old path `git show` fails and the grep prints nothing,
  which reads as "the line is missing". At v0.2.28 the line is missing; `PleTable::gather_batch` skips the hint for a
  locked table only on its threaded path (2048 rows or more), and the decode's serial path still hints, so
  `--no-ple-prefetch` stays. v0.2.29 (identical to main `3f72fa282`) has `eae0e2f63` and `188b6b1f0`: a locked table
  gets no row hints on either path, 0 for 64 rows and 0 for 4096 in a CPU build (`results/pr2918-reduced-20261208.txt`).
  Whether `--no-ple-prefetch` can go with it is not measured here.
- Steps 2 and 6 and [rebuild](rebuild.md): `LLAMA_CPP_COMMIT` is in `terminal/setup.py`, there is no
  `third_party/llama.cpp` to copy, and `bench/build-engine.sh` takes cmake and ninja from `~/dev/strata/.venv`, which
  the 0.2.28 tree does not have. The build needed the account's limit lifted to 12 GiB
  ([engine experiments](../engine-experiments.md#strata-0228-on-this-machine-plan-and-criteria)).
  `bench/make_v045_configs.py` writes 0.1.45's test configs.
- Step 4: `bench/ab_versions.sh` still has the paths of 0.1.x (`~/dev/strata/.venv`, and the config and
  `serve/server.py` at the tree's root), which a 0.2.x tree does not have.
- `/health`, `/v1/models`, `/v1/status`, `/v1/load`, the key handling and the `engine started:` line that the scripts
  read are the same.

### The window for a 0.2.x tree

The commit names paths that exist only after the trees have moved, so `scripts/test.sh` (its check of the units'
programs) and `scripts/check-drift.sh` pass only after the move, and `scripts/deploy.sh` cannot vet the commit. A full
`scripts/test.sh` takes about 25 minutes (1501 s and 1519 s in `results/test-sh-20261030.txt` and `results/test-sh-1bde1d2-20261030.txt`, with fewer
tests than now),
so it runs before the window on the prepared tree and after the start, not while the service is down.

A switch between two trees of 0.2.28, as to `patches/strata-0.2.28` 0002 and 0003 on
2026-12-27 ([decision 0013](../decisions/0013-pipelined-windows-with-two-engine-patches.md)), changes no path and no unit, so it
needs no `install-system-files.sh`. The window, one line at a time (`git worktree move` onto a directory that exists
moves the tree into it, so each move first checks that its target is free):

```bash
sudo systemctl stop strata-q3-health.timer
sudo systemctl stop strata-q3                                   # when /metrics says idle
[ ! -e ~/dev/strata-0.2.28-nopw ] && git -C ~/dev/strata-git worktree move ~/dev/strata ~/dev/strata-0.2.28-nopw
[ ! -e ~/dev/strata ] && git -C ~/dev/strata-git worktree move ~/dev/strata-0.2.28-pw-prod ~/dev/strata
git -C ~/dev/p100-q3-deployment pull --ff-only origin main
cd ~/dev/p100-q3-deployment                                     # on a DRIFT line, the next line starts nothing
scripts/check-drift.sh && sudo systemctl start strata-q3 && sudo systemctl start strata-q3-health.timer
scripts/check-deployment.sh && scripts/check-drift.sh
python3 -B bench/switch_check.py outputs ~/switch-answers.json  # exit 1: read the answer it names
python3 -B bench/switch_check.py salt                           # exit 1: read which of its lines failed
```

To roll this switch back, stop the service first: trees moved under a running service leave the new engine serving.
Copy these lines before you run them: the checkout at `3d9c4a8` has the runbook of before the switch.

```bash
sudo systemctl stop strata-q3-health.timer strata-q3
[ ! -e ~/dev/strata-0.2.28-pw-prod ] && git -C ~/dev/strata-git worktree move ~/dev/strata ~/dev/strata-0.2.28-pw-prod
[ ! -e ~/dev/strata ] && git -C ~/dev/strata-git worktree move ~/dev/strata-0.2.28-nopw ~/dev/strata
git -C ~/dev/p100-q3-deployment switch --detach 3d9c4a8          # the commit before the pull
sudo systemctl reset-failed strata-q3; sudo systemctl start strata-q3 strata-q3-health.timer
cd ~/dev/p100-q3-deployment && scripts/check-drift.sh && scripts/check-deployment.sh
```

Then revert the deployment commit on GitHub and put the checkout back on `main` ([Rollback](#rollback), step 3).

To go back past [decision 0012](../decisions/0012-cache-salt-patch-on-0.2.28.md) too, to the engine without
`cache_salt`, use `~/dev/strata-0.2.28-nosalt` in place of `~/dev/strata-0.2.28-nopw` and `1a2f811` in place of
`3d9c4a8` in the rollback lines, and revert both deployment commits.

Before the window, with the service running: prepare the tree with its `terminal/engine-cuda12`, `terminal/.venv`
and the config in `terminal/` (the live config's `api_key`, the paths under `terminal/`, then
`tools/configure_strata_q3.py`), mode 0600. Wait for the commit's `test` run on GitHub, and on the commit run, each in
the capped scope of [AGENTS.md](../../AGENTS.md):

```bash
scripts/test.sh --repo-only
STRATA_DIR=~/dev/strata-<version>-prod python3 -B -m unittest tests.test_configure_strata_q3 tests.test_check_drift.ModelOfServerPy02
```

Without shellcheck, as on this machine, the first command ends with `FAILED` even when everything it runs passes
(`shellcheck is not installed (CI installs it)`); the `test` run on GitHub has shellcheck.

The window, one line at a time (`~/dev/strata-0.1.45-fixes` was the old tree's name on 2026-12-09; give it a name no
directory has):

```bash
sudo systemctl stop strata-q3-health.timer
sudo systemctl stop strata-q3                                   # when /metrics says idle
git -C ~/dev/strata-git worktree move ~/dev/strata ~/dev/strata-0.1.45-fixes
git -C ~/dev/strata-git worktree move ~/dev/strata-<version>-prod ~/dev/strata
git -C ~/dev/p100-q3-deployment pull --ff-only origin main
~/dev/p100-q3-deployment/scripts/install-system-files.sh
cd ~/dev/p100-q3-deployment && scripts/check-drift.sh           # no drift (the service is stopped: what runs is not compared)
sudo systemctl start strata-q3 && sudo systemctl start strata-q3-health.timer
scripts/check-deployment.sh && scripts/check-drift.sh
```

Then run `scripts/test.sh` in the capped scope, beside the service. If `check-drift.sh` reports drift before the
start, find the cause, or roll back ([Rollback](#rollback)): move the trees back, check out the previous commit, run
`install-system-files.sh` and start.
