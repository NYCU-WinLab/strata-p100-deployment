# Contributing

This repository describes one production machine: Strata serving Qwen3.8-Flash-Next GSQ-RCO IQ3_S on 4× Tesla P100. The
configuration and the measurements are specific to that hardware.

## Issues

Open an issue for a mistake in the documentation, a procedure that does not work as written, or a question about a
measurement. For a security problem, follow the [security policy](SECURITY.md) instead.

## Pull requests

- Run `scripts/test.sh --repo-only` before you open a pull request, on Linux with the packages that
  [`.github/workflows/test.yml`](.github/workflows/test.yml) installs (among them Python 3.10, git, systemd, gcc and
  shellcheck). It must end with `all checks passed`. The `test` workflow runs it with `--harnesses` (the stub
  harnesses too) and `--jobs 6` (the unit tests in six processes) on every pull request. Without `--repo-only`, the
  script also checks programs that exist only on the production machine.
- A change to `tools/configure_strata_q3.py` needs a unit test in `tests/`.
- A change to the deployed configuration needs measurements from this hardware. Put the raw output in `results/` and
  explain the change in [docs/deployment-record.md](docs/deployment-record.md). When the README's figures should show
  the new runs, set `RUNS`, `RELEASE` and `ENGINE` in `docs/images/readme_figures.py`, run it, and update the README's text around the
  figures.
- Do not edit existing files in `results/`. They are raw measurements.
- Write documentation in plain English, and add an entry to [CHANGELOG.md](CHANGELOG.md) for a notable change.

## Changing the deployment

For the maintainer, in the checkout the service runs from.

1. Change the repository first, then apply the change to the machine. For Strata settings, follow
   [Changing the configuration](docs/runbooks/change-config.md). For system files, use
   `scripts/install-system-files.sh`.
2. Commit only after `scripts/test.sh` passes, with an entry in `CHANGELOG.md`. After the commit,
   `scripts/check-drift.sh` in this checkout must report `no drift` (before the commit, it reports the change as
   drift). In another checkout or worktree, it passes only at the commit of this one;
   `scripts/check-drift.sh --candidate` compares the machine with that tree instead. After a push, the `test` workflow
   on GitHub must pass too.
3. Record each important decision in `docs/decisions/` (template:
   [adr-template.md](docs/decisions/adr-template.md)).
4. Keep the checkout at `~/dev/p100-q3-deployment`: `strata-q3.service` calls the scripts in `scripts/` by absolute
   path.
5. A change made outside this checkout, such as a pull request or a push from another clone, reaches the machine
   through `scripts/deploy.sh`. A change to what is installed outside the checkout, or to the checks themselves, is
   deployed by hand ([Deploying a commit from GitHub](docs/runbooks/deploy.md)).

## License

This repository is licensed under Apache-2.0. Under section 5 of the [license](LICENSE), a contribution you submit is
under the same terms, unless you explicitly state otherwise.
