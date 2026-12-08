Thanks for the triage, @zacharyblasczyk. On main (`3f72fa282`), the threaded path that #7930 keeps for an unlocked table sends no hints, because `hint()` still returns on `faulted`: with `RLIMIT_MEMLOCK` at 0, a gather of 256 tokens made 0 `MADV_WILLNEED` calls. I rebased this PR onto main and reduced it to that one line and a test that counts the calls; the description has the runs. The first version is still at `7114105c8`. @Niko1221, if you would rather fix it another way, I will close this.

---

Not part of the comment as posted: the reply to the triage note of 2026-12-08
([#issuecomment-7504334579](https://github.com/Niko1221/Strata/pull/2918#issuecomment-7504334579)), posted as
[#issuecomment-7514073105](https://github.com/Niko1221/Strata/pull/2918#issuecomment-7514073105). The count of 0 calls
is in `results/pr2918-reduced-20261208.txt` (rerun at 12:56 UTC); the new description is in `pr-2918-reduced.md`.
