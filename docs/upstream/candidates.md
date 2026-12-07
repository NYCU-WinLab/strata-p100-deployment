# Findings that could go upstream

Each entry: what was found on this machine, its evidence, and what upstream could take from it. Nothing here has been
posted. Before posting, the maintainer agrees to the text, as with the earlier posts in this directory.

## 2026-12-08

1. **0.2.28 runs on driver 535 when built from source.** On 4× Tesla P100 PCIe 16 GB with driver 535.230.02 and the
   CUDA 12.9 toolkit, `cmake -S engine` with `-DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=60` built
   engine 0.1.75.0, which loaded IQ3_S on a 4-card layer split in 534 s and answered a full screen
   (`results/v28-n-1-arm.txt`, `results/v28-n-1-after.txt`). `docs/OLDER_GPUS.md` says the range 525–575 is not
   promised, and the CUDA 12 package needs 575.51 (`tools/packaging/build_cuda_linux.sh:21`). A data point for that
   page.
2. **The build needs more than 6 GiB for one nvcc job.** With `-j 6` and then `-j 2` under a 6 GiB cgroup limit,
   `src/kernels/cuda/native_mmvq.cu` was killed (exit 137) both times; with 12 GiB and `-j 2` it built. setup.py's
   "10-20 minutes, once" gives no memory figure. A note for `docs/OLDER_GPUS.md` or setup's build message.
3. **On Linux, the default io prefetch turns `STRATA_PIPED_CONCURRENT` off beside `--resident-experts`.** 0.2.x turns
   io prefetch on by default for the file tier (`engine/src/program/generate.cpp:9093-9120`). With experts not all in
   VRAM (here 97% resident), the source stages its blobs, and the concurrent read refuses to run: "STRATA_PIPED_CONCURRENT
   is off beside an expert source that stages its blobs" (`results/v28-n-1-arm.txt:131`). The decoders then stop for
   the whole read of a joining prompt: 23.1 s for 16K and 36.4 s for 28K (`results/v28-n-1-screen.txt`), against
   0.7–0.8 s on 0.1.45 with the same switch (`results/AB-backports-0.1.45.md`). The only sign is one engine line; a
   user who set the switch gets no warning from the server. Not yet checked: that `STRATA_IO_PREFETCH=0` brings it back.
4. **4× P100 numbers for 0.2.28.** Upstream has no 4× P100 result for any 0.2.x release (the community report of
   2026-10-06 is 0.1.39). The screen of 0.2.28 against 0.1.45 on this machine, once it has run with the concurrent read
   on, can go to `docs/bench-results/` with the standard benchmark.
