#!/usr/bin/env python3
"""Which parks in an engine log reused retained K/V after a batch slot gave its conversation back (Strata #1503).

The fault of #1503 shows in the log as this order: a restore ("conversation cache: restored N tokens"), then a slot
giving its conversation back to the main session ("batch: slot S gave back"), then a park that reused K/V
("parked ... reused_kv_bytes=" above 0). The fix (upstream f8ff3420d) prints a line when it cuts a reuse.

  python3 bench/park_reuse_scan.py ENGINE_LOG

Prints the counts of restores, give-backs and parks, every park with reused K/V and the event before it since the last
restore or park, and how many parks follow the order above. Standard library only.
"""
import re
import sys


def scan(lines):
    events = []   # (line number, kind, text)
    for n, line in enumerate(lines, 1):
        if "conversation cache: restored" in line:
            events.append((n, "restore", line))
        elif re.search(r"batch: slot \d+ gave back", line):
            events.append((n, "giveback", line))
        elif "conversation cache: parked" in line:
            events.append((n, "park", line))
    reused, suspect = [], 0
    for i, (n, kind, line) in enumerate(events):
        m = re.search(r"reused_kv_bytes=(\d+)", line)
        if kind != "park" or not m or int(m.group(1)) == 0:
            continue
        gave, j = False, i - 1
        while j >= 0 and events[j][1] == "giveback":
            gave = True
            j -= 1
        after_restore = j >= 0 and events[j][1] == "restore"
        suspect += gave and after_restore
        reused.append((n, int(m.group(1)), events[j][1] if j >= 0 else "none", gave))
    counts = {k: sum(1 for e in events if e[1] == k) for k in ("restore", "giveback", "park")}
    return counts, reused, suspect


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    with open(argv[0], errors="replace") as f:
        counts, reused, suspect = scan(f)
    print(f"restores {counts['restore']}, give-backs {counts['giveback']}, parks {counts['park']}, "
          f"parks with reused K/V {len(reused)}")
    for n, size, before, gave in reused:
        print(f"  line {n}: reused {size} bytes; the last restore or park before it: {before}; "
              f"a give-back between: {'yes' if gave else 'no'}")
    print(f"parks after a restore and a give-back, with reused K/V (#1503's order): {suspect}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
