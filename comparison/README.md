# Two MNIST models on one GPU

Native PyTorch and 12 frameworks train the same linear classifier and 64-unit MLP on one 4 GiB RTX 2050. Each fit makes 128 SGD updates on 4,096 MNIST images and evaluates 1,024 held-out images. Every framework gets the same initial weights, sample order, FP32 training loop and validation function. [Models](models.py) · [Training loop](common/training.py) · [Implementations](implementations/)

We tested Jayrun **0.4.0** from checkout `51292a2090bf6145028ee0eddd0efcdf7425c806`. Its `jayrun/` tree is `1b919f8d726e415a9d945e97e9c9a4b5287cc781`. All 241 package files match the public tag, wheel and source distribution. The table lists the tested framework versions. [Tagged source](https://github.com/jayrun-project/jayrun/tree/f5e43b068d9b275d8c8f34dafdd1ca92c94a4a61) · [PyPI 0.4.0](https://pypi.org/project/jayrun/0.4.0/) · [File verification](evidence/version.json) · [Framework sources and dependency locks](requirements/README.md)

## Two complete fits

Wall-clock seconds per **pair**, median of five fresh runtimes per configuration on AC power. Cold runs from process launch to the first completed concurrent pair. A repeat fits two fresh models on the same runtime. The memory columns give median full-runtime peaks for the concurrent configuration. [Per-block timings](timings.csv) · [Variability, stage times and worker alternatives](evidence/primary/tables/summary.md) · [Cold and repeat timing plot](evidence/primary/tables/coarse-latency.png)

| Tested framework | Concurrent cold (s) | Sequential repeat (s) | Concurrent repeat (s) | Host cgroup (MiB) | Host PSS (MiB) | Owned GPU (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native PyTorch 2.9.0+cu130 | 3.06 | 0.135 | 0.0853 | 634 | 973 | 488 |
| Jayrun 0.4.0 | 3.2 | 0.139 | 0.0859 | 643 | 983 | 488 |
| Ray Core 2.60.1 | 6.11 | 0.151 | 0.126 | 1,783 | 2,223 | 642 |
| Dask Distributed 2026.11.0 | 3.66 | 0.159 | 0.106 | 690 | 1,031 | 488 |
| pipefunc 0.93.2 | 3.17 | 0.136 | 0.0868 | 658 | 998 | 488 |
| Parsl 2026.11.23 | 3.25 | 0.134 | 0.0852 | 652 | 1,001 | 488 |
| Prefect 3.9.5 | 13.8 | 0.223 | 0.17 | 977 | 1,326 | 488 |
| Dagster 1.13.31 | 6.2 | 0.376 | 5.17 | 1,520 | 1,918 | 510 |
| Kedro 1.8.0 | 3.22 | 0.157 | 0.101 | 648 | 987 | 488 |
| Metaflow 2.19.41 | 5.56 | 9.08 | 5.59 | 1,333 | 1,735 | 510 |
| Luigi 3.8.1 | 3.5 | 0.162 | 3.26 | 1,265 | 1,631 | 508 |
| Apache Airflow 3.4.0 | 20 | 9.05 | 8.86 | 2,010 | — | 508 |
| Joblib 1.6.0 | 3.12 | 0.144 | 0.0916 | 638 | 986 | 488 |

Executor choice matters. Dagster used an in-process sequential job (0.376 s) and multiprocess concurrent steps (5.17 s). With the **same multiprocess executor** limited to one active step, its repeat took 9.26 s. Luigi likewise moved from inline execution to child processes. Native, pipefunc, Kedro and Joblib moved from direct or serial execution to threads. Ray used reusable half-GPU tasks in both modes, with one model worker reused sequentially and two active together. These differences include worker startup, state reuse and scheduling. [Execution paths for all 13](architecture.md#sequential-and-concurrent-execution)

Host cgroup memory includes all charged memory, including file cache, for the driver, workers and services. Sampled proportional set size (PSS) apportions shared resident pages. Airflow protected some process maps, so its PSS is unavailable (—). GPU memory is NVML usage attributed to observed runtime PIDs, including CUDA contexts and allocator reserves. Sampling about every 150 ms can miss short peaks. Jayrun reservations and Ray GPU fractions govern admission. [Accounting boundaries](methodology.md#clocks-and-accounting) · [Raw process and device samples](evidence/primary/raw.zip)

All **860 primary fits** matched the native sequential final weights byte for byte. The linear model classified 893/1,024 examples correctly and the MLP 895/1,024. The qualified timings include a final weight-vector write. The public launcher computes full-weight hashes in memory and saves no checkpoints. [Numerical evidence and limitations](report.md#conditions-and-numerical-evidence)

## One optimizer update at a time

The framework sees each update while the model and optimizer stay with their owner. The same pair still performs 128 updates per model. Values below are median repeat times in **milliseconds**. The primary study used one training process for native and Jayrun, and two for Ray and Dask actors. A second five-block study kept both models in one process for every entry. A dash means that configuration was outside the indicated study. [Primary blocks](evidence/primary/tables/blocks.csv) · [Single-process measurements](evidence/single-process/tables/summary.md)

| Framework | Primary sequential | Primary concurrent | One-process sequential | One-process concurrent |
| --- | ---: | ---: | ---: | ---: |
| Native PyTorch | 153.8 | 88.5 | 127.1 | 83.9 |
| Jayrun | 235.6 | 146.6 | 192.9 | 156.9 |
| Ray Core | 193.3 | 124.7 | — | — |
| Dask Distributed | 215.9 | 137.4 | 162.8 | 216.5 |
| Parsl | — | — | 264.8 | 210.5 |

Ray actors finished sooner than Jayrun graph iteration in all five primary concurrent repeats. In the one-process study, native lanes finished sooner than Jayrun, and Jayrun finished sooner by median than Dask’s two local actors and Parsl’s chained futures. [Detailed report](report.md#per-update-execution)

## Did GPU kernels overlap?

All gated concurrent pairs had overlapping **host training intervals** on the same GPU. Nsight Systems measured simultaneous **device** execution in separate diagnostic runs. Each row is one capture. The percentage divides intersecting kernel time by the time at least one model had a labelled kernel executing. [Portable event records](evidence/traces/) · [Attribution and interleaving counts](report.md#gpu-concurrency-evidence)

| Diagnostic capture | Labelled update ranges, linear / MLP | Kernel overlap (ms) | Share of busy time |
| --- | ---: | ---: | ---: |
| Jayrun, independent streams | 128 / 128 | 1.305 | 9.04% |
| Native PyTorch, independent streams | 128 / 128 | 1.134 | 7.84% |
| Ray Core, fractional tasks | 108 / 122 | Inconclusive | — |
| Native PyTorch, shared stream | 128 / 128 | 0 | 0% |
| Native PyTorch, processes | 128 / 128 | 0 | 0% |
| Native PyTorch, processes, MPS | 128 / 128 | 0.735 | 4.75% |
| Ray Core, fractional tasks, flush | 109 / 112 | Inconclusive | — |
| Ray Core, one-call GPU workers, flush | 128 / 128 | 0 | 0% |

The reusable Ray workers produced host ranges but no device kernels in either capture, including the 25 ms flush attempt. The one-call Ray workers did produce kernels. Each conclusive capture attributed 1,790 linear and 2,940 MLP kernels. These are individual profiled observations.

## Implementing the workload

For whole fits, the public native adapter uses 29 lines, Joblib 14, pipefunc 19 and Jayrun 61. For individual updates, native uses 25 and Jayrun 68. Both Jayrun counts include the same 47 lines for graph construction, placement, submission and completion checks. The adapters expose different responsibilities. The counts exclude common numerics, comments and blank lines. [Complete authoring inventory](authoring.md) · [Architectural comparison](architecture.md) · [Methodology](methodology.md) · [Raw evidence and qualification history](evidence/README.md)

This comparison evaluates specific framework implementations and execution configurations on a small, reproducible computational workload. It is not a general ranking of the frameworks.

Corrections, alternative idiomatic implementations and reproducible performance improvements are welcome. We are particularly interested in configurations that reduce overhead while preserving equivalent computation and correctness.

## Reproduction

From the repository root, use Linux x86-64 and CPython 3.13 with pip 22.3 or newer. The measured machine ran Python 3.13.5, PyTorch 2.9.0+cu130 and NVIDIA driver 580.178.04. The optional `--check-source` flag requires the exact Jayrun 0.4.0 package tree used in the study. The installer creates isolated environments under `comparison/.envs/`. Run the evidence check with standard Python on a machine with or without a GPU.

```bash
python3 comparison/check_evidence.py
python3.13 comparison/requirements/install.py
python3.13 comparison/run.py --framework jayrun
python3.13 comparison/run.py --framework ray --granularity batch --mode both
python3.13 comparison/run.py --framework all --mode both --repetitions 5 --csv timings-local.csv
```

For the recorded 43 primary configurations or the matched single-process experiment, use the saved block order. On the reference laptop, add `--require-ac --min-gpu-limit-w 36` to reproduce its power guards. Select a ceiling appropriate to your own GPU.

```bash
python3.13 comparison/run.py --campaign primary --systemd-scope --csv primary-local.csv
python3.13 comparison/run.py --campaign single-process --systemd-scope --csv matched-local.csv
```

MNIST is downloaded and checksum-verified once. Pass `--mnist-source /path/to/MNIST/raw` to reuse the four compressed files, or `--device cpu` for a functional check. The launcher verifies both pairs against a fresh device-matched native reference. Its CSV includes timing, memory, validation losses and weight hashes. Use `--systemd-scope` for the full Linux accounting boundary. For a smaller installation use `comparison/requirements/install.py numeric` for native and Jayrun, or `compute` to add Ray and the other compute adapters. [Installation groups and locks](requirements/README.md) · [Rebuild the tables and plots](evidence/README.md#rebuild-the-evidence)
