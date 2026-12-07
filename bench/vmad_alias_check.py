#!/usr/bin/env python3
"""Whether an sm_60 engine has the dp4a register sharing of Strata #4274 (standard library only).

On sm_60 Strata computes __dp4a with four chained `vmad` instructions (include/strata/kernels/dp4a.hpp). Each one adds
one byte product of its a and b operands to the accumulator that the one before it wrote. Before the fix (upstream
adf7324fe), the compiler could give the accumulator the register of a or b: the first `vmad` then overwrote an input
that the next ones still read. This script reads the engine's sm_60 SASS and follows each chain from one `vmad` to the
next (the next byte selector, the same predicate, this one's destination as its accumulator) and reports every link
whose next instruction reads that destination as its a or b operand.

  python3 bench/vmad_alias_check.py ENGINE [ENGINE ...]     (runs ~/cuda-12.9/bin/cuobjdump -sass -arch sm_60)
  python3 bench/vmad_alias_check.py --sass FILE              (SASS text already dumped)

It prints, per engine, the number of `vmad` instructions, the links followed, the links that read the register the
link's first instruction wrote ("aliased"), the instructions it could not parse and the chains it could not follow.
Exit status 0 when there is at least one `vmad`, every one is parsed and followed, and none is aliased; 1 otherwise.
"""
import os
import re
import subprocess
import sys

CUOBJDUMP = os.path.expanduser("~/cuda-12.9/bin/cuobjdump")
VMAD = re.compile(r"(@!?P\d+\s+)?VMAD\.S8\.S8\s+(R\d+),\s*(-?R\w+?)(?:\.(B\d))?(?:\.reuse)?,\s*"
                  r"(-?R\w+?)(?:\.(B\d))?(?:\.reuse)?,\s*(R\w+)")


def check(lines):
    """Counts over SASS lines: vmad, links, aliased, unparsed, unfollowed."""
    n = {"vmad": 0, "links": 0, "aliased": 0, "unparsed": 0, "unfollowed": 0}
    found = []

    def follow(ins):
        for i, (pred, dst, _a, sel, _b, _sb, _acc) in enumerate(ins):
            k = int((sel or "B0")[1])
            if k == 3:
                continue
            for p2, _d2, a2, sel2, b2, _sb2, acc2 in ins[i + 1:]:
                if int((sel2 or "B0")[1]) == k + 1 and acc2 == dst and p2 == pred:
                    n["links"] += 1
                    if dst in (a2.lstrip("-"), b2.lstrip("-")):
                        n["aliased"] += 1
                        found.append(dst)
                    break
            else:
                n["unfollowed"] += 1

    ins = []
    for line in lines:
        if "Function :" in line:
            follow(ins)
            ins = []
            continue
        m = VMAD.search(line)
        if m:
            n["vmad"] += 1
            ins.append(((m.group(1) or "").strip(),) + m.groups()[1:])
        elif "VMAD" in line:
            n["unparsed"] += 1
    follow(ins)
    return n


def report(name, n):
    ok = n["vmad"] > 0 and n["aliased"] == n["unparsed"] == n["unfollowed"] == 0
    print(f"{name}: vmad {n['vmad']}, links {n['links']}, aliased {n['aliased']}, unparsed {n['unparsed']}, "
          f"unfollowed {n['unfollowed']}: {'ok' if ok else 'NOT OK'}")
    return ok


def main(argv):
    if not argv:
        sys.exit(__doc__)
    if argv[0] == "--sass":
        with open(argv[1], errors="replace") as f:
            return 0 if report(argv[1], check(f)) else 1
    ok = True
    for exe in argv:
        r = subprocess.run([CUOBJDUMP, "-sass", "-arch", "sm_60", exe], capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            print(f"{exe}: cuobjdump failed: {r.stderr.strip()[:200]}")
            ok = False
            continue
        ok = report(exe, check(r.stdout.splitlines())) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
