# [Engine] ple: send the row hints for a PLE table whose lock was refused (#7930)

Rebased onto main (`3f72fa282`) and reduced to what the triage note of 2026-12-08 (#8686) lists as not landed. The first version (`7114105c8`) skipped the hints for a locked table; `eae0e2f63` and #7930 now do that.

## Problem

#7930 keeps the hinted path for a table that `--ple-io ram` touched at open but could not lock, because its pages can be reclaimed. On main, `hint()` in `gather_batch` still returns when `impl_->faulted` is set (`eae0e2f63`), and such a table has `faulted` set, so the threaded path sends no hints. With `RLIMIT_MEMLOCK` at 0, a `gather_batch` of 256 tokens (4096 rows) on such a table made 0 `MADV_WILLNEED` calls.

## Change

- `engine/src/kernels/ngram.cpp`: `hint()` returns on `locked` only. The same gather then makes 4096 calls. A locked table does not reach `hint()`. The small-batch path from `eae0e2f63` still reads an unlocked table that `--ple-io ram` touched without hints; this PR does not change it.
- `engine/src/ngram/ple_reader_test.cpp`: `row_hints_follow_the_lock` counts the `MADV_WILLNEED` calls on Linux with glibc (it defines `madvise` and passes each call on). A locked table gets none, on the small-batch path and on the threaded path. A plain mapping gets some on both. A table whose lock was refused gets some on the threaded path; that case runs in a child with `RLIMIT_MEMLOCK` at 0, soft and hard, because `open()` raises the soft limit to the hard one. `locked()` is checked against `VmLck`. Where a case cannot run (no lock possible, one hardware thread, `CAP_IPC_LOCK`, a sanitizer's `mlock`), the test prints a note.

## Validation

Linux with glibc, as a user without `CAP_IPC_LOCK`. `ple_reader_test` built for the CPU from `ngram.cpp`, `ple_reader.cpp`, `direct_file.cpp`, `memory.cpp` and the test (g++ 11.4, `-std=c++20 -O2 -pthread -Wall -Wextra -Wshadow`). The build gives four warnings, all `-Wshadow` in `ngram.cpp` at lines 318-515; main gives the same four, and none are in the lines this PR changes or in the test.

**Passed:**

- `ple_reader_test --selftest` with `RLIMIT_MEMLOCK` at 7.85 GiB, 64 KiB and 0. At 0 the locked case prints a note.

**Failed, as intended:**

- Main without the change in `ngram.cpp`, at all three limits: `a refused lock: gather_batch made no row hints on the threaded path`.
- Seven other wrong versions of `ngram.cpp`: #7930 reverted; the threaded path taken as in RAM for every table; the small-batch path without hints for every mapped table; the `locked` test in `hint()` inverted; the lock never recorded; the lock recorded when asked for instead of when it succeeds; `close()` leaving `locked` set. Each fails at 7.85 GiB and 64 KiB. At 0, where nothing can be locked, the two that need a lock to show (never recorded, left set by `close()`) pass.

**Not run:**

- The engine builds, `ctest`, Windows, macOS, and any speed run. The speed effect of the hints on an unlocked table is the one #7930 measured on Strix Halo; I have no unified-memory machine.

---

Not part of the description as posted: the first line is the PR's title. On 2026-12-08 this replaced the description in
`pr-2918.md` and the branch was force-pushed from `7114105c8` to `3da9500bd`. The first version of this text, posted at
10:30 UTC, said "no warnings in the two changed files"; the rerun for the record found four `-Wshadow` warnings in
`ngram.cpp` that main has too, and the sentence was corrected at 13:07 UTC. Every number above comes from
`results/pr2918-reduced-20261208.txt`: the selftest at three memlock limits on the PR head, on main's `ngram.cpp` with
the new test, and on nine changed versions of `ngram.cpp` (m1-m9: m1 is main's hint line, and m8 passes because the test
checks a refused lock only on the threaded path), and the hint counts (0 and 4096) from `hint_probe.cpp`. Main
`3f72fa282` is identical to v0.2.29.
