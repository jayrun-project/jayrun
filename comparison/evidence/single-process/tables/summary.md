# Measured results

Seconds are wall-clock medians across fresh runtime blocks. The ± column reports median absolute deviation. Cold completion includes launching the runtime and receiving the first validated pair of model outputs. Repeat is the complete next pair in that runtime. Full-precision per-block values and descriptive p10/p90, minima and maxima for every metric are in [blocks.csv](blocks.csv) and [metrics.csv](metrics.csv). Outcome counts, including failures, are in [outcomes.csv](outcomes.csv). [Paired ratios](paired.csv) compare each case with its sequential or native control in the same block. A time ratio below one means the case completed sooner. Runtime ratios use launch to first completed pair.

## One optimizer update per invocation

The model process column counts distinct training PIDs in a concurrent pair. Native uses ordered executor lanes, Jayrun uses graph iteration, Ray and Dask use actors, and the local Parsl alternative chains app futures.

| Framework | Variant | Concurrent cold s | Sequential repeat s | Concurrent repeat s ± MAD | Repeat training span s | Model processes | Concurrent peak PSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Native PyTorch | primary | 3.04 | 0.127 | 0.0839 ± 0.00126 | 0.0786 | 1 | 973 |
| Jayrun | primary | 3.25 | 0.193 | 0.157 ± 0.0142 | 0.151 | 1 | 982 |
| Dask Distributed | thread-actors | 3.69 | 0.163 | 0.216 ± 0.003667 | 0.194 | 1 | 1,040 |
| Parsl | primary | 3.38 | 0.265 | 0.21 ± 0.002022 | 0.177 | 1 | 995 |
