#!/usr/bin/env python3
"""Configs for an engine experiment (bench/ab_engine.sh): the deployed config with only exe / cwd / log moved to the
tree under test, the arm's environment added and, when given, engine arguments appended (the arms file names them
as the arm's args_add).  Writes <tree>/<name>.json for each arm and prints each one's difference from the deployed
config, so a reader sees that nothing else changed.
Usage: bench/make_engine_configs.py TREE NAME[@ENGINE DIR][+parallel=N]:KEY=VALUE[,KEY=VALUE...][:ARGS TO ADD[:ARGS TO REMOVE]] ...
  (+parallel=N, 1 to 8: the arm's slot count, which server.py passes as --batch N; bench/ab_engine.sh's config_set)
  (ENGINE DIR, engine-cuda12 when not given, is the directory of the tree whose strata the arm runs: engine-cuda12-<name>
  holds a second build, for bench/ab_engine.sh to compare two engines; NAME is letters, digits, '.', '_' and '-')
  (the arguments to remove are one run of the deployed config's arguments, removed from every arm of an experiment
  alike, e.g. "--batch-groups auto" for #2985, which an explicit --batch-groups turns off)
  e.g. bench/make_engine_configs.py ~/dev/strata-0.1.45 \\
           cfg-gs0:STRATA_MMQ_GROUP_SORT=0,STRATA_MMQ_RESIDENT_SORT_NE=0 \\
           "cfg-pp768:STRATA_MMQ_GROUP_SORT=0,STRATA_MMQ_RESIDENT_SORT_NE=0:--prefill-pipe 768"
"""
import json
import os
import re
import sys
from pathlib import Path

DEPLOYED = Path.home() / "dev/strata/terminal/strata-iq3_xxs.json"


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    tree = Path(argv[0]).expanduser().resolve()
    if not (tree / "engine-cuda12" / "strata").is_file():
        sys.exit(f"no engine in {tree}")
    base = json.loads(DEPLOYED.read_text())
    for spec in argv[1:]:
        name, _, rest = spec.partition(":")
        name, _, slots = name.partition("+")
        if slots and not re.fullmatch(r"parallel=[1-8]", slots):
            sys.exit(f"{name}: '+{slots}': only +parallel=N, N from 1 to 8")
        name, _, engine = name.partition("@")
        engine = engine or "engine-cuda12"
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", name):
            sys.exit(f"{name!r}: a name is letters, digits, '.', '_' and '-', and starts with no '.' or '-'")
        if not re.fullmatch(r"engine-cuda12(-[A-Za-z0-9._]+)?", engine) or not (tree / engine / "strata").is_file():
            sys.exit(f"{name}: no engine {tree / engine / 'strata'}")
        kvs, _, extra = rest.partition(":")
        extra, _, drop = extra.partition(":")
        env = dict(kv.split("=", 1) for kv in kvs.split(",") if kv)
        c = json.loads(json.dumps(base))
        c["exe"], c["cwd"], c["log"] = str(tree / engine / "strata"), str(tree), str(tree / f"{name}.log")
        if slots:
            c["parallel"] = int(slots.split("=")[1])
        c.setdefault("env", {}).update(env)
        args, gone = list(c.get("args") or []), drop.split()
        if gone:
            at = [i for i in range(len(args) - len(gone) + 1) if args[i:i + len(gone)] == gone]
            if len(at) != 1:
                sys.exit(f"{name}: the deployed args hold {gone} {len(at)} times, not once")
            args = args[:at[0]] + args[at[0] + len(gone):]
        c["args"] = args + extra.split()          # never --flag=value: the engine refuses it
        out = tree / f"{name}.json"
        # the deployed config holds the service's API keys since decision 0008: only the owner may read the copy
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(c, indent=2) + "\n")
        diff = {k: c[k] for k in c if k not in ("env",) and c[k] != base.get(k)}
        envd = {k: v for k, v in c["env"].items() if (base.get("env") or {}).get(k) != v}
        print(f"{out}: {diff}; env {envd}; args - {drop.split() or 'nothing'} + {extra.split() or 'nothing'}")


if __name__ == "__main__":
    main(sys.argv[1:])
