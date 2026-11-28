# Measured results

Seconds are wall-clock medians across fresh runtime blocks. The ± column reports median absolute deviation. Cold completion includes launching the runtime and receiving the first validated pair of model outputs. Repeat is the complete next pair in that runtime. Full-precision per-block values and descriptive p10/p90, minima and maxima for every metric are in [blocks.csv](blocks.csv) and [metrics.csv](metrics.csv). Outcome counts, including failures, are in [outcomes.csv](outcomes.csv). [Paired ratios](paired.csv) compare each case with its sequential or native control in the same block. A time ratio below one means the case completed sooner. Runtime ratios use launch to first completed pair.

## Coarse workloads

| Framework | Sequential cold s | Concurrent cold s | Sequential repeat s | Concurrent repeat s ± MAD | Repeat training span s | Repeat examples/s incl. delivery |
| --- | --- | --- | --- | --- | --- | --- |
| Native PyTorch | 3.11 | 3.06 | 0.135 | 0.0853 ± 0.004596 | 0.0814 | 192,000 |
| Jayrun | 3.32 | 3.2 | 0.139 | 0.0859 ± 0.002467 | 0.0802 | 190,644 |
| Ray Core | 6.08 | 6.11 | 0.151 | 0.126 ± 0.005346 | 0.11 | 129,808 |
| Dask Distributed | 3.72 | 3.66 | 0.159 | 0.106 ± 0.001931 | 0.0846 | 154,017 |
| pipefunc | 3.25 | 3.17 | 0.136 | 0.0868 ± 5.467e-05 | 0.0825 | 188,831 |
| Parsl | 3.42 | 3.25 | 0.134 | 0.0852 ± 0.001566 | 0.0806 | 192,406 |
| Prefect | 13.7 | 13.8 | 0.223 | 0.17 ± 0.008448 | 0.0886 | 96,165 |
| Dagster | 4.57 | 6.2 | 0.376 | 5.17 ± 0.0382 | 0.123 | 3,171 |
| Kedro | 3.26 | 3.22 | 0.157 | 0.101 ± 0.002466 | 0.09 | 161,726 |
| Metaflow | 9.24 | 5.56 | 9.08 | 5.59 ± 0.0294 | 0.147 | 2,931 |
| Luigi | 3.29 | 3.5 | 0.162 | 3.26 ± 0.0554 | 0.138 | 5,032 |
| Apache Airflow | 23.3 | 20.0 | 9.05 | 8.86 ± 0.0102 | 0.144 | 1,850 |
| Joblib | 3.19 | 3.12 | 0.144 | 0.0916 ± 0.0003517 | 0.0858 | 178,961 |

## Stage timing

Coarse concurrent cases. First train and individual validated model times are measured from dispatch in the repeat. An individual model time includes synchronized training and its validation computation. Pair delivery also includes writing the evidence. The submission column sums time spent returning asynchronous handles on the calling thread. A dash means the runner exposes a combined call. Startup accounts for lazy work at the point where it actually occurs. CPU-model initialization, data setup and rendezvous waiting are separate fields in the machine-readable measurements.

| Framework | Startup s | Build s | Repeat preparation s | Repeat submission s | Launch to first train s | Repeat first train s | Linear validated s | MLP validated s | Shutdown s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Native PyTorch | 0.0569 | 3.4e-07 | 0.000113 | 1.524e-05 | 2.92 | 0.002364 | 0.0598 | 0.0847 | 0.416 |
| Jayrun | 0.194 | 0.0141 | 0.0001105 | 0.0003936 | 3.06 | 0.003643 | 0.0821 | 0.085 | 0.424 |
| Ray Core | 2.87 | 0.0002019 | 0.0001552 | 0.0002936 | 5.97 | 0.0134 | 0.0676 | 0.124 | 1.19 |
| Dask Distributed | 0.563 | 1.702e-06 | 0.0003798 | 0.0002428 | 3.53 | 0.0189 | 0.102 | 0.104 | 0.508 |
| pipefunc | 0.176 | 0.0007811 | 0.0001137 | — | 3.04 | 0.002604 | 0.0818 | 0.0862 | 0.427 |
| Parsl | 0.312 | 0.001727 | 0.0001187 | 0.0003761 | 3.11 | 0.002894 | 0.0841 | 0.0845 | 0.458 |
| Prefect | 1.37 | 0.053 | 0.0002748 | — | 13.6 | 0.0488 | 0.135 | 0.139 | 1.12 |
| Dagster | 1.01 | 0.003673 | 0.0001491 | — | 5.26 | 4.19 | 4.31 | 4.35 | 0.213 |
| Kedro | 0.157 | 0.0002062 | 0.000102 | — | 3.08 | 0.007333 | 0.0925 | 0.096 | 0.438 |
| Metaflow | 0.0398 | 2.025e-05 | 0.0002338 | — | 4.16 | 4.13 | 4.26 | 4.3 | 0.0351 |
| Luigi | 0.21 | 3.63e-07 | 0.0002449 | — | 3.33 | 3.09 | 3.2 | 3.25 | 0.132 |
| Apache Airflow | 9.33 | 3.72 | 0.0001747 | 0.0152 | 19.5 | 8.55 | 8.67 | 8.7 | 5.51 |
| Joblib | 0.152 | 5.663e-06 | 0.0001995 | — | 2.99 | 0.002546 | 0.0852 | 0.0884 | 0.416 |

## Process-tree resources

Coarse concurrent full-runtime medians, including startup, both executions and shutdown. Cgroup memory is the Linux high-water mark for all charged memory in the isolated runtime, including file cache. PSS is the largest complete sampled sum of proportional resident process pages. A dash marks insufficient PSS coverage across the completed blocks. CPU uses cumulative cgroup time through the last scope reading, where 100% is one core. GPU utilization is the mean of board samples across the runtime. The process and thread columns show peak simultaneous sampled counts. Memory units are MiB.

| Framework | Cgroup peak | Peak PSS | Peak owned GPU | Peak board | CPU % | GPU util % | Processes | Threads | Owned GPU after exit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Native PyTorch | 634 | 973 | 488 | 834 | 98.4 | 0.217 | 1 | 7 | 0 |
| Jayrun | 643 | 983 | 488 | 834 | 98.6 | 0 | 1 | 8 | 0 |
| Ray Core | 1,783 | 2,223 | 642 | 996 | 152 | 1.6 | 10.0 | 399 | 0 |
| Dask Distributed | 690 | 1,031 | 488 | 834 | 101 | 2.57 | 1 | 10.0 | 0 |
| pipefunc | 658 | 998 | 488 | 834 | 99.7 | 1 | 1 | 7 | 0 |
| Parsl | 652 | 1,001 | 488 | 834 | 97.3 | 0 | 1 | 9 | 0 |
| Prefect | 977 | 1,326 | 488 | 834 | 100 | 1.31 | 2 | 43.0 | 0 |
| Dagster | 1,520 | 1,918 | 510 | 862 | 175 | 1.48 | 12.0 | 24.0 | 0 |
| Kedro | 648 | 987 | 488 | 834 | 98.7 | 0.167 | 1 | 7 | 0 |
| Metaflow | 1,333 | 1,735 | 510 | 862 | 167 | 5.14 | 4 | 12.0 | 0 |
| Luigi | 1,265 | 1,631 | 508 | 860 | 187 | 4 | 3 | 12.0 | 0 |
| Apache Airflow | 2,010 | — | 508 | 860 | 105 | 0.252 | 9 | 31.0 | 0 |
| Joblib | 638 | 986 | 488 | 834 | 98.5 | 0.84 | 1 | 10.0 | 0 |

## One optimizer update per invocation

The model process column counts distinct training PIDs in a concurrent pair. Native uses ordered executor lanes, Jayrun uses graph iteration, Ray and Dask use actors, and the local Parsl alternative chains app futures.

| Framework | Variant | Concurrent cold s | Sequential repeat s | Concurrent repeat s ± MAD | Repeat training span s | Model processes | Concurrent peak PSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Native PyTorch | primary | 3.05 | 0.154 | 0.0885 ± 0.002565 | 0.0828 | 1 | 973 |
| Jayrun | primary | 3.26 | 0.236 | 0.147 ± 0.0001335 | 0.141 | 1 | 983 |
| Ray Core | primary | 6.12 | 0.193 | 0.125 ± 0.001351 | 0.112 | 2 | 2,210 |
| Dask Distributed | primary | 4.74 | 0.216 | 0.137 ± 0.00607 | 0.111 | 2 | 1,826 |

## Alternative worker and stream policies

Each row uses the workload specified in this campaign's plan. The native default-stream case uses two threads sharing one stream. Dagster's sequential process control restricts the multiprocess executor to one active step.

| Framework | Variant | Mode | Cold s | Repeat s ± MAD | Peak PSS MiB | Peak owned GPU MiB |
| --- | --- | --- | --- | --- | --- | --- |
| Dagster | process | sequential | 10.2 | 9.26 ± 0.11 | 1,171 | 256 |
| Dask Distributed | process | concurrent | 4.58 | 0.107 ± 0.001928 | 1,823 | 644 |
| Joblib | process | concurrent | 3.47 | 0.142 ± 0.0005063 | 1,731 | 644 |
| Kedro | process | concurrent | 4.31 | 4.1 ± 0.0263 | 1,775 | 510 |
| Native PyTorch | default-stream | concurrent | 3.03 | 0.085 ± 0.001654 | 971 | 298 |
| Native PyTorch | process | concurrent | 3.22 | 0.1 ± 0.0119 | 1,682 | 644 |
| Parsl | process | concurrent | 9.43 | 0.102 ± 0.005584 | 1,876 | 642 |
| Prefect | process | concurrent | 23.1 | 13.1 ± 0.25 | 2,625 | 510 |
| Ray Core | actors | concurrent | 6.11 | 0.0972 ± 0.00677 | 2,192 | 644 |
