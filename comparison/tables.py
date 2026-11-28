"""Render Markdown tables from the verified independent-block summaries."""
import argparse
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from comparison.analyze import DISPLAY
from comparison.run import FRAMEWORKS


def fmt(v):
    if v is None:
        return "—"
    if v == 0:
        return "0"
    if abs(v) < .01:
        return f"{v:.4g}"
    if abs(v) >= 100:
        return f"{v:,.0f}"
    if abs(v) >= 10:
        return f"{v:.1f}"
    return f"{v:.3g}"


def table(headers, rows):
    return "\n".join(["| "+" | ".join(headers)+" |", "|"+"|".join([" --- "]*len(headers))+"|",
                      *["| "+" | ".join(str(x) for x in row)+" |" for row in rows]])


def render(campaign):
    with (campaign/"tables/metrics.csv").open() as f:
        metrics = {(r["framework"],r["variant"],r["mode"],r["granularity"],r["phase"],r["metric"]):r
                   for r in csv.DictReader(f)}
    with (campaign/"tables/outcomes.csv").open() as f:
        outcomes = list(csv.DictReader(f))
    passed = {(r["framework"], r["variant"], r["mode"], r["granularity"]): int(r["passed"])
              for r in outcomes}

    def get(framework, phase, name, mode="concurrent", grain="coarse", variant="primary", stat="median"):
        r = metrics.get((framework,variant,mode,grain,phase,name))
        if r and name == "peak_pss_mib" and int(r["n"]) != passed[framework,variant,mode,grain]:
            return None
        return float(r[stat]) if r else None

    def cell(f, p, n, **kw):
        return fmt(get(f,p,n,**kw))

    def spread(f, name, phase="repeat", **kw):
        center = get(f,phase,name,**kw)
        return "—" if center is None else fmt(center)+" ± "+cell(f,phase,name,stat="mad",**kw)

    text = ["# Measured results", "",
            "Seconds are wall-clock medians across fresh runtime blocks. The ± column reports median absolute deviation. "
            "Cold completion includes launching the runtime and receiving the first validated pair of model outputs. "
            "Repeat is the complete next pair in that runtime. Full-precision per-block values and descriptive p10/p90, minima "
            "and maxima for every metric are in [blocks.csv](blocks.csv) and [metrics.csv](metrics.csv). "
            "Outcome counts, including failures, are in [outcomes.csv](outcomes.csv). "
            "[Paired ratios](paired.csv) compare each case with its sequential or native control in the same block. "
            "A time ratio below one means the case completed sooner. Runtime ratios use launch to first completed pair."]
    coarse = [f for f in FRAMEWORKS if any(r["framework"] == f and r["variant"] == "primary" and
              r["granularity"] == "coarse" for r in outcomes)]
    concurrent = [f for f in coarse if (f, "primary", "concurrent", "coarse") in passed]
    if coarse:
        text.extend(["", "## Coarse workloads", ""])
        rows = []
        for f in coarse:
            rows.append([DISPLAY[f],cell(f,"runtime","cold_completion_s",mode="sequential"),cell(f,"runtime","cold_completion_s"),
                         cell(f,"repeat","call_s",mode="sequential"),spread(f,"call_s"),
                         cell(f,"repeat","train_span_s"),cell(f,"repeat","examples_per_call_s")])
        text.append(table(["Framework","Sequential cold s","Concurrent cold s","Sequential repeat s",
                           "Concurrent repeat s ± MAD","Repeat training span s","Repeat examples/s incl. delivery"],rows))
    if concurrent:
        text.extend(["", "## Stage timing", "",
                     "Coarse concurrent cases. First train and individual validated model times are measured from dispatch in the repeat. "
                     "An individual model time includes synchronized training and its validation computation. Pair delivery also includes writing the evidence. "
                     "The submission column sums time spent returning asynchronous handles on the calling thread. "
                     "A dash means the runner exposes a combined call. Startup accounts for lazy work at the point where it actually occurs. "
                     "CPU-model initialization, data setup and rendezvous waiting are separate fields in the machine-readable measurements.", ""])
        rows = []
        for f in concurrent:
            rows.append([DISPLAY[f],cell(f,"runtime","startup_s"),cell(f,"runtime","build_s"),cell(f,"repeat","prepare_s"),cell(f,"repeat","submit_calls_s"),
                         cell(f,"cold","first_train_from_launch_s"),cell(f,"repeat","first_train_s"),
                         cell(f,"repeat","linear_validated_s"),cell(f,"repeat","mlp_validated_s"),
                         cell(f,"runtime","shutdown_s")])
        text.append(table(["Framework","Startup s","Build s","Repeat preparation s","Repeat submission s","Launch to first train s",
                           "Repeat first train s","Linear validated s","MLP validated s","Shutdown s"],rows))
        text.extend(["", "## Process-tree resources", "",
                     "Coarse concurrent full-runtime medians, including startup, both executions and shutdown. "
                     "Cgroup memory is the Linux high-water mark for all charged memory in the isolated runtime, including file cache. "
                     "PSS is the largest complete sampled sum of proportional resident process pages. A dash marks insufficient "
                     "PSS coverage across the completed blocks. CPU uses cumulative cgroup time through the last scope reading, where "
                     "100% is one core. GPU utilization is the mean of board samples across the runtime. "
                     "The process and thread columns show peak simultaneous sampled counts. Memory units are MiB.", ""])
        fields = ["peak_cgroup_memory_mib","peak_pss_mib","peak_owned_gpu_mib","peak_board_mib","cgroup_cpu_percent","mean_sampled_gpu_util_percent",
                  "peak_processes","peak_threads","residual_owned_gpu_mib"]
        text.append(table(["Framework","Cgroup peak","Peak PSS","Peak owned GPU","Peak board","CPU %","GPU util %","Processes",
                           "Threads","Owned GPU after exit"], [[DISPLAY[f],*[cell(f,"runtime",n) for n in fields]] for f in concurrent]))
    batch = {(r["framework"], r["variant"]) for r in outcomes if r["granularity"] == "batch"}
    if batch:
        text.extend(["", "## One optimizer update per invocation", "",
                     "The model process column counts distinct training PIDs in a concurrent pair. "
                     "Native uses ordered executor lanes, Jayrun uses graph iteration, Ray and Dask use actors, "
                     "and the local Parsl alternative chains app futures.", ""])
        rows = []
        for f, variant in sorted(batch, key=lambda item: (FRAMEWORKS.index(item[0]), item[1])):
            kw = dict(grain="batch", variant=variant)
            rows.append([DISPLAY[f], variant, cell(f,"runtime","cold_completion_s",**kw),
                         cell(f,"repeat","call_s",mode="sequential",**kw), spread(f,"call_s",**kw),
                         cell(f,"repeat","train_span_s",**kw), cell(f,"cold","model_processes",**kw),
                         cell(f,"runtime","peak_pss_mib",**kw)])
        text.append(table(["Framework","Variant","Concurrent cold s","Sequential repeat s","Concurrent repeat s ± MAD",
                           "Repeat training span s","Model processes","Concurrent peak PSS MiB"], rows))
    alternatives = [r for r in outcomes if r["variant"] != "primary" and r["granularity"] == "coarse"]
    if alternatives:
        text.extend(["", "## Alternative worker and stream policies", "",
                     "Each row uses the workload specified in this campaign's plan. The native default-stream case uses "
                     "two threads sharing one stream. Dagster's sequential process control restricts the multiprocess "
                     "executor to one active step.", ""])
        rows = []
        for r in alternatives:
            f, v, mode = r["framework"], r["variant"], r["mode"]
            kw = dict(variant=v, mode=mode)
            rows.append([DISPLAY[f],v,mode,cell(f,"runtime","cold_completion_s",**kw),spread(f,"call_s",**kw),
                         cell(f,"runtime","peak_pss_mib",**kw),cell(f,"runtime","peak_owned_gpu_mib",**kw)])
        text.append(table(["Framework","Variant","Mode","Cold s","Repeat s ± MAD","Peak PSS MiB",
                           "Peak owned GPU MiB"], rows))
    return "\n".join(text)+"\n"


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign",type=Path)
    c=p.parse_args().campaign
    (c/"tables/summary.md").write_text(render(c))
