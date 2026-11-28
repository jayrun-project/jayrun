# Tested software

The benchmark ran on Linux x86-64 with CPython 3.13.5, NumPy 2.3.3 and PyTorch 2.9.0+cu130. Jayrun is imported from this repository. Its tested package files match the published 0.4.0 distributions. [Version and SHA-256 receipt](../evidence/version.json) · [Versioned distributions, installed source hashes and official documentation](sources.json)

| Installation group | Tested framework versions | Effective environment |
| --- | --- | --- |
| Numeric | Native Python/PyTorch and Jayrun 0.4.0 | [numeric.txt](numeric.txt) |
| Compute | Ray 2.60.1, Dask and Distributed 2026.11.0, pipefunc 0.93.2, Parsl 2026.11.23, Kedro 1.8.0, Metaflow 2.19.41, Luigi 3.8.1, Joblib 1.6.0 | [compute.txt](compute.txt) |
| Prefect | Prefect 3.9.5 | [prefect.txt](prefect.txt) |
| Dagster | Dagster 1.13.31 | [dagster.txt](dagster.txt) |
| Airflow | Apache Airflow 3.4.0, LocalExecutor and SQLite | [airflow.txt](airflow.txt) |

From the repository root, run `python3.13 comparison/requirements/install.py` to install all five environments, or append group names such as `numeric` or `compute prefect`. The installer uses pip 22.3+ and the PyTorch CUDA wheel index. Each group can see the shared numeric libraries. Framework-specific packages take precedence in that group. Dataset preparation and installation happen before timing. The pinned installation targets a CUDA 13-compatible driver. [Installer](install.py) · [Recorded software and hardware](../evidence/primary/plan.json)

Plotting is optional and uses a separate environment. Install [plot.lock](plot.lock) in a plotting virtual environment to reproduce the published figures.
