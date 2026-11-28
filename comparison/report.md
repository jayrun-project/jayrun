# Two MNIST training jobs on one GPU

## Workload and framework selection

The experiment asks two questions. How much time and memory does it take to start and finish two independent fits on one local GPU? What changes when the author exposes every optimizer update to the execution framework? The native controls use direct sequential PyTorch, two threads on a shared CUDA stream, two threads with independent streams and a spawned two-process pool. Each framework runs the same numerical functions. A long-lived runtime can reuse its scheduler, workers, immutable dataset and CUDA allocator across fits. Each new fit creates fresh model and optimizer state.

The thirteen entries cover local function calls (Python and Joblib), mapped function pipelines (pipefunc), artifact graphs (Jayrun), task/actor scheduling (Ray Core and Dask Distributed), scientific workflow execution (Parsl), and workflow, data or asset orchestration (Prefect, Dagster, Kedro, Metaflow, Luigi and Airflow). Joblib provides a small local parallel-call control. The earlier Ray Serve inference study addressed request serving and model reuse. The MNIST classifier and local data were a closer match for an experiment about training. Hamilton, Lightning and Flyte were reviewed during selection. [Architectural mechanisms and sources](architecture.md) · [Installed versions](requirements/sources.json) · [Implementations and authoring responsibilities](authoring.md)

## Conditions and numerical evidence

Ubuntu 24.04.5 LTS, kernel 6.8.0-85-generic, one 4 GiB RTX 2050, an i7-12700H and 15.35 GiB of system RAM. The effective Python environments share CPython 3.13.5, PyTorch 2.9.0+cu130, deterministic FP32 numerics and NumPy 2.3.3. The NVIDIA driver is 580.178.04. Nsight Systems 2025.3.2.474 supplied the profiler. The scoped preflights use systemd 255 and cgroup v2. The tested Jayrun source is tree `1b919f8d726e415a9d945e97e9c9a4b5287cc781` from checkout `51292a2090bf6145028ee0eddd0efcdf7425c806`. The public 0.4.0 tag resolves to `f5e43b068d9b275d8c8f34dafdd1ca92c94a4a61` and has the same package tree. All 241 package files from the tested checkout were compared against both published distributions. [Provenance](evidence/version.json) [Qualified reference and matrix](evidence/primary/plan.json) · [Workload and acceptance criteria](methodology.md)

The models use the first 4,096 MNIST training images in the same seeded order, fixed at 64 images per batch. Each performs 128 SGD updates over two epochs, using a learning rate of 0.08 and momentum of 0.9. We measured completion after CUDA stream synchronization, validation, writing the full final FP32 vector and delivery of the model ID to the caller. The loss probe uses a fixed set of 512 training images. Validation uses a separate 1,024 images from the test split.

| Model | Parameters | Training probe loss, initial → final | Validation cross entropy | Correct / 1,024 |
| --- | ---: | ---: | ---: | ---: |
| Linear 784 → 10 | 7,850 | 2.339825 → 0.291751 | 0.421715 | 893 (87.21%) |
| ReLU MLP 784 → 64 → 10 | 50,890 | 2.314923 → 0.226693 | 0.381078 | 895 (87.40%) |

The original qualification compared every final FP32 vector with the device-matched native reference, checked its digest and recorded the maximum absolute parameter difference. The public evidence contains the resulting digests, steps, validation outcomes, timestamps and physical GPU identities. The offline checker compares each receipt with its campaign reference and recomputes the tables from raw samples. The public training launcher also computes the digest of every final parameter in memory. This removes the historical vector-write cost from a fresh reproduction. [Evidence checker](check_evidence.py) · [Qualification receipts](evidence/qualification.json) · [Exact measured source](evidence/primary/source.zip)

## Whole-model fits

All 215 primary runtimes passed, comprising 43 configurations in five independently shuffled blocks. Each executed a cold pair and a repeat on the same runtime. All 860 final model vectors matched their respective sequential reference byte for byte. All gated concurrent pairs had overlapping host training intervals and both models reported the same physical device UUID. All 12,251 power readings in the primary runtime cells showed AC connected and a 36 W enforced ceiling. Sampled GPU temperature ranged from 59 to 70 °C and SM clocks from 210 to 1,770 MHz, including idle periods. The guard controlled the power ceiling. Clock frequency and instantaneous power still varied with load. Independent references and diagnostics are counted separately. [Raw results](evidence/primary/raw.zip) · [Machine-checked qualification](evidence/qualification.json) · [Power reconciliation](evidence/power-recovery.json)

| Primary strategy | Sequential cold (s) | Concurrent cold (s) | Sequential repeat (s) | Concurrent repeat (s), median ± MAD |
| --- | ---: | ---: | ---: | ---: |
| Native PyTorch | 3.107 | 3.058 | 0.1345 | 0.0853 ± 0.0046 |
| Jayrun | 3.325 | 3.202 | 0.1388 | 0.0859 ± 0.0025 |
| Ray Core | 6.080 | 6.111 | 0.1510 | 0.1262 ± 0.0053 |
| Dask Distributed | 3.724 | 3.660 | 0.1591 | 0.1064 ± 0.0019 |
| pipefunc | 3.255 | 3.171 | 0.1360 | 0.0868 ± 0.0001 |
| Parsl | 3.417 | 3.254 | 0.1335 | 0.0852 ± 0.0016 |
| Prefect | 13.678 | 13.800 | 0.2233 | 0.1704 ± 0.0084 |
| Dagster | 4.567 | 6.196 | 0.3759 | 5.1661 ± 0.0382 |
| Kedro | 3.262 | 3.221 | 0.1574 | 0.1013 ± 0.0025 |
| Metaflow | 9.241 | 5.563 | 9.0797 | 5.5901 ± 0.0294 |
| Luigi | 3.292 | 3.499 | 0.1620 | 3.2561 ± 0.0554 |
| Apache Airflow | 23.338 | 20.049 | 9.0501 | 8.8568 ± 0.0102 |
| Joblib | 3.192 | 3.122 | 0.1445 | 0.0916 ± 0.0004 |

Each cold measurement starts at process launch. Each repeat includes both new fits, validation, writing their output weights and return through the framework. The median within-block time ratio for Jayrun versus native threaded concurrent repeats was 1.007. Jayrun finished sooner in two of five blocks. Parsl, native and Jayrun returned that pair within one millisecond of each other by median. For a topology-matched comparison, Ray's two fractional-GPU tasks took 0.126 s against 0.100 s for the native process pool, with a median paired ratio of 1.168. Ray's persistent actor variant delivered the same coarse pair in 97.2 ms, closer to native processes than its reusable task variant. Five blocks support descriptive differences on this host. [Paired controls](evidence/primary/tables/paired.csv) · [All stage times, throughputs, alternatives and variability](evidence/primary/tables/summary.md)

![Cold and repeated completion time for two concurrent fits across all frameworks](evidence/primary/tables/coarse-latency.png)

Dagster illustrates why the executor matters. A repeat using its in-process sequential path took 0.376 s. The multiprocess executor took 9.263 s when restricted to one active step and 5.166 s with two concurrent steps. Using two processes helped relative to serializing those same process steps. Launching a fresh step process still costs time on this small fit. Metaflow also benefited from concurrent step execution. Cases with workflow history or service-backed scheduling provide capabilities outside the numerical job. [Alternative worker policies](evidence/primary/tables/summary.md#alternative-worker-and-stream-policies) · [Architecture](architecture.md)

A separate five-runtime pipefunc control placed the same two mapped elements in a reusable spawned process pool. Its concurrent median was 3.415 s cold and 84.4 ms on repeat. The main threaded map took 3.171 s and 86.8 ms respectively. These are separate campaigns, so the small repeat difference has no within-block pairing. Both backends qualified. [Process map results](evidence/controls.zip) · [Mapped implementation](implementations/pipefunc_app.py)

### Stage timing and resources

For Jayrun's concurrent whole fits the median startup was 0.194 s, explicit graph construction 0.014 s and shutdown 0.424 s. On the repeat the first model started training 3.6 ms after dispatch. The linear and MLP validation computations finished at 82.1 and 85.0 ms. The pair delivered about 191,000 example visits per second including validation and output. Native threads took 0.057 s to start and 0.416 s to shut down. Ray Core took 2.865 s and 1.194 s respectively. Airflow's local services took 9.329 s to start, 3.724 s for the build phase and 5.513 s to shut down. Lazy worker and Torch initialization falls in the first call when the runtime defers that work. [Stage clocks](methodology.md#clocks-and-accounting) · [Measurements by stage](evidence/primary/tables/summary.md#stage-timing)

Median full-runtime peaks for native threads, Jayrun, native processes and Ray were respectively 634, 643, 1,280 and 1,783 MiB of charged cgroup memory. The corresponding process PSS estimates were 973, 983, 1,682 and 2,223 MiB. Their sampled peaks in process-owned GPU memory were 488, 488, 644 and 642 MiB. Ray's peak included ten processes and 399 OS threads across the local runtime. Average CPU use over that lifetime was 152% of one core, versus 99% for Jayrun. Airflow's cgroup reached 2,010 MiB. Protected process memory maps prevented a complete Airflow PSS estimate. PSS apportions shared resident pages, whereas cgroup memory follows Linux charge ownership. All primary runtimes exited with zero surviving measured processes and zero residual owned GPU memory at the final check. [Process and device measurements](evidence/primary/tables/summary.md#process-tree-resources) · [Raw process samples](evidence/primary/raw.zip)

The median of the sampled full-runtime GPU utilization averages was 0% for the Jayrun coarse case. A separate device trace recorded thousands of its labelled kernels. The short bursts, the board's own reporting interval and periods of startup and cleanup limit the meaning of utilization for this workload. Per-call metrics include their observation counts. [Sampling boundaries](methodology.md#clocks-and-accounting) · [Full-precision metrics](evidence/primary/tables/metrics.csv)

## Per-update execution

The primary concurrent repeats took 88.5 ms for native executor lanes, 124.7 ms for Ray actors, 137.4 ms for Dask process actors and 146.6 ms for the Jayrun artifact graph. The corresponding sequential repeats took 153.8, 193.3, 215.9 and 235.6 ms. A graph iteration gave the application per-update lifecycle visibility at a measurable cost. Relative to native lanes, Jayrun's median paired time ratio was 1.656. Ray completed sooner than Jayrun in all five paired concurrent repeats, even though the Ray cold start cost 6.123 s versus 3.264 s for Jayrun. Each fit completed the same 128 updates. [Per-update summaries](evidence/primary/tables/summary.md#one-optimizer-update-per-invocation) · [Individual blocks](evidence/primary/tables/blocks.csv)

### Holding the training process count constant

A further 40 runtimes compared four choices for dispatching one optimizer update at a time inside a single OS process. The receipts confirm both models stayed in the driver process in all 80 cold and repeat pairs. Native lanes, Dask worker-local actors and Parsl's future chains made 260 instrumented submissions per pair, including initialization and finalization. Jayrun made two context submissions and executed 128 graph iterations per context. All 160 fitted models matched the reference weights exactly.

| One-process strategy | Concurrent cold (s) | Sequential repeat (ms) | Concurrent repeat (ms) |
| --- | ---: | ---: | ---: |
| Native, two executor lanes | 3.045 | 127.1 | 83.9 |
| Jayrun, two artifact contexts | 3.250 | 192.9 | 156.9 |
| Dask, one actor on each of two local workers | 3.693 | 162.8 | 216.5 |
| Parsl, chained app futures on a thread executor | 3.380 | 264.8 | 210.5 |

Jayrun delivered the concurrent pair sooner by median than Dask and Parsl under this topology. Native was still faster. Dask's sequential median was lower than its concurrent median here. Its primary two-process actor row also completed sooner than this one-process actor row, in a different campaign. Worker topology and update granularity both materially affected the measured result. [Matched one-process results and variability](evidence/single-process/tables/summary.md) · [Batch latency plot](evidence/single-process/tables/batch-latency.png) · [Local-batch plan](evidence/single-process/plan.json)

## Scheduling without the ready gate

All 13 frameworks also completed both whole fits without waiting for the other model to reach its first update. In this diagnostic every cold and repeat pair still had intersecting host training intervals. Across the 13 repeat pairs, the intersection ranged from 47 ms for pipefunc to 97 ms for Dagster. The result establishes concurrent activity on this host in these 26 pairs. Which GPU kernels occupied the device at the same instant requires a device trace. This diagnostic has one runtime per framework. [Ungated raw records and summaries in the controls archive](evidence/controls.zip)

## GPU concurrency evidence

In a gated concurrent run both trainers signal readiness at the first update. Their host training intervals must intersect and each trainer synchronizes its final stream event. A granted resource, two Python intervals or high board utilization alone cannot establish simultaneous device execution. The diagnostic below uses Nsight Systems, NVTX ranges around the actual optimizer steps and CUPTI launch correlations. Each event is matched by process, thread and correlation ID. Percentages use the union of labelled kernel intervals as the denominator.

| Diagnostic | Contexts / streams | Labelled linear / MLP kernels | Cross-model kernel overlap | Chronological switches of model |
| --- | ---: | ---: | ---: | ---: |
| Native threads, independent streams | 1 / 2 | 1,790 / 2,940 | 1.134 ms (7.84%) | 1,669 |
| Jayrun local workers, independent streams | 1 / 2 | 1,790 / 2,940 | 1.305 ms (9.04%) | 1,654 |
| Native threads, shared default stream | 1 / 1 | 1,790 / 2,940 | 0 ms | 1,272 |
| Native processes, ordinary CUDA | 2 / 2 | 1,790 / 2,940 | 0 ms | 352 |
| Native processes, NVIDIA MPS | 2 client contexts / 2 streams | 1,790 / 2,940 | 0.735 ms (4.75%) | 1,076 |
| Ray Core fractional tasks, reusable workers | No device events | No attributed kernels (108 / 122 host update ranges) | Inconclusive | — |
| Ray Core fractional tasks, reusable workers with 25 ms flushing | No device events | No attributed kernels (109 / 112 host update ranges) | Inconclusive | — |
| Ray Core fractional tasks, one call per worker | 2 / 2 | 1,790 / 2,940 | 0 ms | 304 |

Each row with a measured overlap value is one diagnostic pair with all 128 labelled iterations per model. Both two-stream thread cases and the MPS process case show actual overlap. The shared-stream case and the two ordinary process captures show interleaving. Profiler overhead affects these numbers. In the unprofiled native timing rows, the shared-stream and independent-stream repeats took 85.0 and 85.3 ms respectively. On this workload, the measured kernel overlap gave no clear end-to-end speed difference between those stream policies. The overlap percentages describe the individual captures. [Portable event records](evidence/README.md) · [Attribution and analysis](traces.py)

Two Ray traces with reusable GPU workers recorded host annotations and zero device kernels, including a capture with 25 ms buffer flushing. A third used Ray's normal one-call GPU task lifetime and the same fractional GPU requests and flush interval. This produced all 4,730 labelled kernels. The two models alternated 304 times with zero recorded intersection. The reusable-worker kernel timeline remains undetermined. Ray also supports integrating Nsight at the individual worker boundary. [One-call worker capture](evidence/traces/trace-ray-one-shot/01-ray-one-shot-concurrent-coarse/kernels.json) · [Ray profiling documentation](https://docs.ray.io/en/latest/ray-observability/user-guides/profiling.html)

On AC, all five initial MPS runtimes finished the cold pair and failed during the repeat. Each worker queried the private MPS control daemon to verify membership. Simultaneous status requests could return an error or an empty listing, leaving the other worker waiting at the start gate. The full cold pairs in those failed runtimes passed offline numerical checks. An advisory lock around the short status command resolved the measurement fault in five fresh runtimes. The lock is released before either model trains. The corrected median cold and repeat completions were 3.447 s and 103.3 ms, versus 3.220 s and 100.1 ms for ordinary native processes in the primary campaign. All 20 corrected model fits recorded their own client PID in the MPS listing. Sampled peak owned GPU memory was 674 MiB with MPS and 644 MiB in the ordinary process control. The trace demonstrates a positive MPS kernel intersection. The two independent five-runtime timing series gave similar repeat times on this workload. [Failed MPS series](evidence/controls.zip) · [Corrected MPS measurements](evidence/controls.zip) · [Profiled MPS kernels](evidence/traces/trace-mps/01-native-process-concurrent-coarse/kernels.json)

![Labelled GPU kernel time, including intervals in which both models were active](evidence/kernel-time.png)

## Qualification history

The first five-block experiment crossed an AC disconnect at 15:01:39 local time. Of 215 runtime cells, 151 finished before the event, one crossed it and 63 began after it. Every completed pair in this campaign passed the numerical checks. The full mixed-power archive is retained. Its timings are excluded from the public comparison. The subsequent ungated runs also used battery power. The initial repeated MPS campaign was interrupted during its first runtime, after its cold pair and before the repeat completed. Four planned cells never started. [Power chronology](evidence/pause.json) · [Original raw records](evidence/controls.zip) · [MPS partial evidence](evidence/controls.zip)

The replacement observer tracks the entire dedicated cgroup, including Parsl HighThroughputExecutor workers that reparent themselves. The original ancestry-only memory and CPU readings missed those workers. Airflow restricts access to some process memory maps. The summary uses cgroup memory for the complete host comparison and suppresses PSS when the worker or service readings are incomplete. Total board usage can include the desktop. Process-owned GPU memory can include CUDA contexts and reserved allocator blocks in addition to parameters, gradients and activations.

On initial reconnect, the operating system detected mains and charging while NVIDIA still reported a 5 W enforced power ceiling against a 36 W default. The Parsl two-worker preflight timed out at 240 s and a native spawned two-process control timed out at 80 s. Their sampled GPU clocks stayed at 210 MHz. The pre-disconnect Parsl run had reached 1,590 MHz. The cause of the observed ceiling is undetermined. These attempts are recorded as failed machine-condition preflights. [Power readings and run IDs](evidence/power-preflight.json)

A fresh native two-process control without the systemd scope also timed out at 40 s. Every sample of that control reported mains connected and a 5 W enforced ceiling. This reproduces the symptom independently of Parsl and the new cgroup measurement boundary. NVIDIA defines the enforced limit as the ceiling applied by its power management algorithm. [Unscoped control](evidence/controls.zip) · [NVIDIA System Management Interface](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

A CPU control then used the same two Parsl process workers and loopback RPC. Both workers appeared in the scope, performed 128 updates and matched the CPU reference. That control exercises local worker communication and process scheduling independently of CUDA. [Parsl CPU control](evidence/controls.zip)

After a normal reboot with AC connected, NVIDIA reported the 36 W default ceiling again. Both two-process controls reached 1,770 MHz under load. Native completed the full runtime in 3.77 s and Parsl in 9.53 s, including startup, a cold pair, a repeat and shutdown. Both matched their reference. Those controls ran before the replacement matrix. The five original blocks, all 13 ungated cases and the MPS series were repeated. The reconciliation matches the original treatment order, numerical source, dependency locks, device and dataset hashes, and lists the successful replacement for each of the 64 affected primary cells. [Power reconciliation](evidence/power-recovery.json). [Post-reboot plan and controls](evidence/controls.zip)

The smaller rollout exposed an ordering assumption in the Dask actor adapter and a catalog mismatch in the Kedro process adapter. The corrected Dask adapter waits for initialization and all update futures before finishing. The Kedro process runner uses its process-compatible catalog. The original failures, corrected sources and qualifying reruns are retained. [Rollout and correction receipts](evidence/README.md)

## Interpretation limits

Two small resident models emphasize Python scheduling, import and service startup, CPU launch work and CUDA context costs. The model parameters occupy 31,400 and 203,560 bytes and SGD allocates equally sized momentum buffers. This workload cannot establish how many arbitrary models fit in GPU memory. Jayrun's placement budget and Ray's half-GPU requests control admission. CUDA and PyTorch determine the actual allocations. Applications must size the logical requests against the workload they run.

The graph-iteration run measures a materially different unit from two coarse fits. Native dispatches one ordered callback per update, Jayrun advances an artifact graph, Ray sends ordered actor methods, Dask dispatches worker-local actor calls in phases and Parsl chains Python apps through futures. The frameworks assume different responsibilities for the same optimizer update. Joblib and pipefunc have particularly compact coarse local implementations. The service-backed systems also provide deployment, monitoring and durable run histories for which this small test supplies no performance or reliability estimate. The study uses a single laptop with ordinary OS caches. The sample size does not support production tail-latency or distributed-scaling claims. [Framework-by-framework details](architecture.md) · [Stage, memory and statistical definitions](methodology.md)

## Reproduction

Use the installation and execution commands in the study guide. The separate lock files describe the effective environments. The plans, per-runtime sources, raw process and device samples, numerical outputs and logs allow offline inspection. User systemd scopes and cgroup v2 are needed to reproduce the full process accounting on Linux. Profiling and MPS are separate optional configurations. [Run and inspect the study](README.md)

The original qualification also ran all 13 concurrent coarse implementations from a clean source export on AC. It regenerated the MNIST arrays from the local, checksum-verified compressed files and created a fresh sequential GPU reference. Its 241 Jayrun source files matched the qualified Git tree. The replay reused the five installed, lock-verified environments. All 26 pairs completed and all 52 final vectors matched exactly. This independent run is outside the five-block timing estimates. Six sets of tables, the latency plots, eight kernel summaries and the kernel-overlap figure also reproduced byte for byte from the exported raw records. [Original public replay provenance and observations in the controls archive](evidence/controls.zip)

The current checkpoint-free launcher passed all 26 whole-fit framework/mode combinations, the five concurrent per-update implementations, two sequential per-update controls and the native process control. A further export of its CSV fields matched the original native weight digests and validation losses. These functional checks use the same locked dependencies and add no samples to the performance medians. [Public launcher verification](evidence/launcher-check.json)

## Architectural interpretation

Joblib and pipefunc express the two whole fits as delayed calls or mapped elements with an explicit executor. Jayrun adds graph and placement declarations and two observable context lifecycles. Holding the model and optimizer in a live artifact allows framework-visible iteration with two context submissions. It cost more wall time per update than native lanes and the measured process-actor implementations in the primary experiment. A Ray actor offers a persistent, addressable model owner. Dask makes a different trade-off between task scheduling and actor-local work. The single-process controls show that selecting worker topology changes even the ordering of the medians.

The public whole-fit Jayrun adapter has 61 lines and its per-update adapter 68, each including 47 shared lines. The equivalent native adapters have 29 and 25 respectively. The original measured Jayrun source combined both paths in one 62-line file. Workflow systems can also provide step isolation, run history and deployments. The performance measurements here cover local training and service costs. [Source and counting method](authoring.md) · [Architecture and integrations](architecture.md)
