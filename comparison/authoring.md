# Authoring and integration

Each public adapter implements the same runtime interface, supports serial and concurrent pairs, and calls the shared numerical implementation. Counts include imports, declarations, resource setup, framework-level error checks and cleanup. The rule counts physical lines except blanks, full-line comments and docstrings. Run `python3 comparison/authoring.py` to reproduce the counts. [Counting script](authoring.py)

## Equivalent units of work

| Public implementation | Whole fit | One update per invocation | Responsibilities counted |
| --- | ---: | ---: | --- |
| Native Python | 29 | 25 | Choose the thread or process pool or direct calls, order futures, join and close. In iterative mode one executor lane owns each model. [Whole fit](implementations/native.py) · [Per-update](implementations/native_batch.py) |
| Jayrun | 61 | 68 | Both include the same 47 lines for graph construction, capacity, contexts, terminal-state and output checks. A 14-line whole-fit module calls the common training loop. A 21-line iterative module advances and returns the retained state. [Shared runtime](implementations/jayrun_app.py) · [Whole fit](implementations/jayrun_coarse.py) · [Per-update](implementations/jayrun_batch.py) |
| Joblib | 14 | — | Configure threading or loky, dispatch delayed whole-fit calls and close the pool. [Implementation](implementations/joblib_app.py) |

The public native and Jayrun adapters have separately executable mode-specific modules. The source used for timing combined both modes into a single file for each framework (47 lines for native and 62 for Jayrun). A dash means the study implemented only whole fits for that framework. [Measured adapter sources](evidence/primary/source.zip)

## Other complete adapters

Each count below covers every configuration in the named file or files. Ray, Dask and Parsl include whole-fit and iterative paths. The other rows cover whole fits with their measured worker options. Counting all configurations gives an inventory of the integration code. Comparisons of individual strategies require matching the implemented work.

| Framework | Adapter lines | Responsibilities in this implementation |
| --- | ---: | --- |
| ray | 36 | Define a remote task or actor and resource share. Submit refs and retrieve them. Ray owns worker placement and object transport. [ray_app](implementations/ray_app.py) |
| dask | 43 | Configure a local cluster, worker processes or threads and resource slots. Submit futures or ordered phases of actor calls. Close client and cluster. [dask_app](implementations/dask_app.py) |
| parsl | 50 | Choose an executor and provider, load the data-flow kernel and declare Python apps. Join coarse futures or chain per-update app futures. Shut down the kernel. [parsl_app](implementations/parsl_app.py) |
| prefect | 20 | Define flow, task and runner and join task states. An ephemeral API supplies local orchestration and exits with the program. [prefect_app](implementations/prefect_app.py) |
| dagster | 34 | Define two ops and a reconstructable job. Supply run config, persistent instance and executor. Check the job outcome. [dagster_app](implementations/dagster_app.py) |
| kedro | 23 | Define nodes, pipeline, runner and a matching catalog. Inputs are small references to the work specification. [kedro_app](implementations/kedro_app.py) |
| metaflow | 35 | Write a parameterized FlowSpec, foreach, join and end. Invoke its CLI and check the process exit. [metaflow_app](implementations/metaflow_app.py) · [metaflow_flow](implementations/metaflow_flow.py) |
| luigi | 26 | Define task parameters, output completeness, resource slots and a successful target. Build with the local scheduler. [luigi_app](implementations/luigi_app.py) |
| airflow | 108 | Declare two tasks and manage a real local API, database, parser and scheduler. Service startup, readiness, API submission and shutdown account for most integration code. [airflow_app](implementations/airflow_app.py) · [airflow_dag](implementations/airflow_dag.py) |

## Shared and operational code

The numerical training loop, model definitions, dataset preparation, observation and verification are common to the adapters. The small worker entry points and generic actor owner in [jobs.py](common/jobs.py) are shared by the native and framework adapters. The full fitted tensors stay inside their owning thread or process. Each adapter returns a completion ID. The public launcher verifies full-vector hashes in memory. The timed study additionally saved vectors for offline comparison.

The harness sets a visible GPU and CPU thread environment for every runtime. It also isolates framework homes, disables service analytics where configured and supplies a local experiment identity. This framework-aware environment setup lives in [run.py](run.py). Timekeeping, the two-job rendezvous, reference checks, external telemetry and numerical code are common benchmark responsibilities. The counts are implementation inventory. They do not measure API learning time, infrastructure value or maintenance effort.
