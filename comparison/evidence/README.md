# Benchmark evidence

The performance tables use five complete randomized blocks on AC. Each new runtime executed a cold pair, a repeat pair and cleanup. A separate native reference established the numerical target. The one-process study used another five blocks. Each profiled observation came from an individual diagnostic run.

| Evidence | What it contains |
| --- | --- |
| Primary, 215 runtimes and 860 fitted models | [Plan and hardware](primary/plan.json) · [Raw results, process samples and logs](primary/raw.zip) · [Exact measured Python sources](primary/source.zip) · [Detailed timing and memory tables](primary/tables/summary.md) |
| Matched one-process, 40 runtimes and 160 fitted models | [Plan](single-process/plan.json) · [Raw observations](single-process/raw.zip) · [Measured sources](single-process/source.zip) · [Tables](single-process/tables/summary.md) |
| Eight Nsight Systems captures | [Portable CUDA and NVTX event records and individual summaries](traces/) · [Kernel-time figure](kernel-time.png) · [Attribution algorithm](../traces.py) |
| Qualification and controls | [Original qualification counts and failures](qualification.json) · [Controls archive](controls.zip) · [AC interruption](pause.json) · [Reconnection](power-preflight.json) · [Successful replacements for all 64 affected cells](power-recovery.json) |
| Public launcher | [Clean-export verification, code hashes and fresh results checked against the original GPU reference](launcher-check.json) |
| Software and publication | [Package source and distribution hashes](version.json) · [Five dependency locks and framework source references](../requirements/README.md) |

In either main raw ZIP, `reference/result.json` is the direct sequential reference. Each runtime directory holds `result.json`, `samples.jsonl.gz` and `console.log.gz`. Results contain per-model initial/final SHA-256, updates, loss, validation, GPU UUID, process and thread IDs, CUDA event spans and host timestamps. The first and last process samples bracket the runtime. The records between them cover the systemd scope, cgroup and physical GPU. The original full-vector qualification is preserved in the scalar receipts. The public data contain no model weights.

`controls.zip` preserves the other measured configurations with their original filenames and directory structure. It includes the mixed-power campaign (`measured/`), post-reboot controls, pilot failures and fixes, ungated runs, the failed and corrected MPS series, pipefunc’s process pool and the initial public replay. Diagnostic plans and original logs for the eight captures are also there. Within a campaign, `source.zip` holds the measured code and `raw.zip` holds per-runtime records where present. The [detailed report](../report.md#qualification-history) explains which measurements enter each comparison.

## Rebuild the evidence

From the repository root the following command checks the qualified numerical receipts and power samples, derives both sets of tables from raw records, verifies the compact timing CSV and README values, and recomputes all eight Nsight summaries. It uses the Python standard library and needs no GPU. Add `--check-source` to verify that the local Jayrun tree matches the 241 package files tested from release 0.4.0.

```bash
python3 comparison/check_evidence.py
```

To regenerate the detailed tables or figures, use the following commands. Plotting needs the separate [plotting environment](../requirements/plot.lock). The first two commands write the tables under the selected campaign. Replace `primary` with `single-process` for the topology-matched study.

```bash
python3 comparison/analyze.py comparison/evidence/primary --plot
python3 comparison/tables.py comparison/evidence/primary
python3 comparison/traces.py --plot comparison/evidence/kernel-time.png
```

To repeat the workload on another machine, follow the [installation and training commands](../README.md#reproduction). For the original instrumentation, the two measured source ZIPs preserve the exact driver, scheduler adapters, numerical functions and profiler options used at measurement time.
