"""Derive tables from a complete randomized campaign. One runtime is one replicate."""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from comparison.receipts import records


DISPLAY = {
    "native": "Native PyTorch", "jayrun": "Jayrun", "ray": "Ray Core", "dask": "Dask Distributed",
    "pipefunc": "pipefunc", "parsl": "Parsl", "prefect": "Prefect", "dagster": "Dagster",
    "kedro": "Kedro", "metaflow": "Metaflow", "luigi": "Luigi", "airflow": "Apache Airflow", "joblib": "Joblib",
}


def percentile(ordered, q):
    x = (len(ordered) - 1)*q
    i = int(x)
    return ordered[i] + (ordered[min(i+1, len(ordered)-1)]-ordered[i])*(x-i)


def stats(values):
    values = sorted(values)
    center = median(values)
    return dict(n=len(values), median=center, mad=median(abs(x-center) for x in values),
                min=values[0], p10=percentile(values, .1), p90=percentile(values, .9), max=values[-1])


def runtime_samples(file):
    with file.open("rb") as stream, gzip.open(stream, "rt") as f:
        return [json.loads(line) for line in f][1:-1]


def owned_gpu_bytes(sample):
    ids = {p[0] for p in sample["p"]}
    values = [v for pid, v in sample["gpu_pids"].items() if int(pid) in ids]
    if all(isinstance(v, int) and 0 <= v <= sample["board"] for v in values):
        return sum(values)
    return None


def telemetry(record, samples):
    cpu = {}
    unreadable = Counter()
    readable = set()
    model_pids = {m["pid"] for run in record.get("driver", {}).get("runs", []) for m in run["models"]}
    scopes = [row["cgroup"] for row in samples if "memory.peak" in row.get("cgroup", {})]
    host, gpu, board, util, counts, threads = [], [], [], [], [], []
    for row in samples:
        processes = row["p"]
        counts.append(len(processes))
        threads.append(sum(p[1] for p in processes))
        if processes and all(p[2] is not None for p in processes):
            host.append(sum(p[2] for p in processes))
        if "gpu_pids" in row:
            owned = owned_gpu_bytes(row)
            if owned is not None:
                gpu.append(owned)
            board.append(row["board"])
            util.append(row["util"])
        for pid, _, pss, seconds in processes:
            cpu[pid] = max(seconds, cpu.get(pid, 0))
            if pss is None:
                unreadable[pid] += 1
            else:
                readable.add(pid)
    elapsed = (record["exited_ns"] - record["launch_ns"]) / 1e9
    ans = dict(tree_cpu_percent=100*sum(cpu.values())/elapsed, peak_processes=max(counts),
               peak_threads=max(threads), seen_processes=len(cpu), full_runtime_s=elapsed,
               residual_processes=len(record["after"]["p"]))
    residual = record["after"]["p"]
    if all(p[2] is not None for p in residual):
        ans["residual_pss_mib"] = sum(p[2] for p in residual)/2**20
    ans["unsampled_model_processes"] = len(model_pids.difference(cpu))
    ans["unreadable_pss_processes"] = len(unreadable)
    if scopes:
        ans["peak_cgroup_memory_mib"] = max(s["memory.peak"] for s in scopes)/2**20
        ans["cgroup_cpu_percent"] = 100 * max(s["cpu_usec"] for s in scopes) / (elapsed * 1e6)
    # A startup-only sample may be readable even when the training workers are protected.
    if host and model_pids <= readable and not any(n >= 2 for n in unreadable.values()):
        ans["peak_pss_mib"] = max(host)/2**20
    if gpu:
        if model_pids <= cpu.keys():
            ans["peak_owned_gpu_mib"] = max(gpu)/2**20
        ans["peak_board_mib"] = max(board)/2**20
        ans["mean_sampled_gpu_util_percent"] = sum(util)/len(util)
        ans["peak_sampled_gpu_util_percent"] = max(util)
        after = record["after"]
        ans["residual_owned_gpu_mib"] = sum(v for k,v in after["gpu_pids"].items() if int(k) in cpu)/2**20
        ans["after_board_mib"] = after["board"]/2**20
        ans["before_board_mib"] = record["before"]["board"]/2**20
    return ans


def runtime_measures(record, samples):
    ans = telemetry(record, samples)
    d = record["driver"]
    ans.update(startup_s=(d["started_ns"]-record["launch_ns"])/1e9,
               import_s=(d["imported_ns"]-d["driver_ns"])/1e9,
               build_s=(d["built_ns"]-d["started_ns"])/1e9,
               shutdown_s=(record["exited_ns"]-d["closing_ns"])/1e9,
               explicit_close_s=(d["closed_ns"]-d["closing_ns"])/1e9,
               cold_completion_s=(d["runs"][0]["completed_ns"]-record["launch_ns"])/1e9,
               cold_model_processes=len({m["pid"] for m in d["runs"][0]["models"]}))
    return ans


def sampled_phase(samples, start, end):
    inside = [s for s in samples if start <= s["ns"] <= end]
    metrics = {"telemetry_samples": len(inside)}
    if not inside:
        return metrics
    if "gpu_pids" in inside[0]:
        metrics["sampled_board_peak_mib"] = max(s["board"] for s in inside)/2**20
        metrics["sampled_board_util_percent"] = sum(s["util"] for s in inside)/len(inside)
        owned = [owned_gpu_bytes(s) for s in inside]
        if all(v is not None for v in owned):
            metrics["sampled_owned_gpu_peak_mib"] = max(owned)/2**20
    scope = [s for s in inside if "memory.current" in s.get("cgroup", {})]
    if scope:
        metrics["sampled_cgroup_peak_mib"] = max(s["cgroup"]["memory.current"] for s in scope)/2**20
    if len(scope) >= 2:
        seconds = (scope[-1]["ns"] - scope[0]["ns"])/1e9
        cpu_seconds = (scope[-1]["cgroup"]["cpu_usec"] - scope[0]["cgroup"]["cpu_usec"])/1e6
        metrics["sampled_cpu_span_s"] = seconds
        metrics["sampled_cpu_percent"] = 100*cpu_seconds/seconds
    return metrics


def call_measures(record, run, samples):
    models = sorted(run["models"], key=lambda m: m["model"])
    start = run["start_ns"]
    driver = record["driver"]
    previous = driver["runs"][run["period"]-1]["completed_ns"] if run["period"] else driver["built_ns"]
    call_s = (run["completed_ns"]-start)/1e9
    first = min(m["train_start_ns"] for m in models)
    last = max(m["train_end_ns"] for m in models)
    visits = sum(m["train_examples"] for m in models)
    ans = dict(prepare_s=(start-previous)/1e9, call_s=call_s, first_train_s=(first-start)/1e9, train_span_s=(last-first)/1e9,
               last_train_from_dispatch_s=(last-start)/1e9, examples_per_call_s=visits/call_s,
               examples_per_train_span_s=visits*1e9/(last-first),
               host_training_overlap_ms=run["host_training_overlap_ns"]/1e6,
               max_weight_error=max(m["max_weight_error"] for m in models),
               model_processes=len({m["pid"] for m in models}),
               model_finishing_threads=len({(m["pid"], m["tid"]) for m in models}))
    ans.update(sampled_phase(samples, start, run["completed_ns"]))
    owner_pids = {p[0] for sample in samples for p in sample["p"]}
    if any(model["pid"] not in owner_pids for model in models):
        ans.pop("sampled_owned_gpu_peak_mib", None)
    if run["submissions"]:
        ans["submit_calls_s"] = run["submit_ns"]/1e9
    if run["period"] == 0:
        ans["first_train_from_launch_s"] = (first-record["launch_ns"])/1e9
    for m in models:
        prefix = "mlp_" if m["model"] else "linear_"
        metrics = dict(steps=m["steps"], validation_loss=m["validation_loss"],
                       validation_accuracy=m["validation_accuracy"], initial_loss=m["initial_loss"],
                       final_loss=m["final_loss"], init_s=(m["ready_ns"]-m["entry_ns"])/1e9,
                       ready_wait_s=(m["train_start_ns"]-m["ready_ns"])/1e9,
                       training_s=(m["train_end_ns"]-m["train_start_ns"])/1e9,
                       train_done_s=(m["train_end_ns"]-start)/1e9,
                       validated_s=(m["validated_ns"]-start)/1e9)
        if "event_ms" in m:
            metrics["stream_event_ms"] = m["event_ms"]
        ans.update({prefix+k:v for k,v in metrics.items()})
    return ans


def write_csv(file, rows):
    with file.open("w", newline="") as stream:
        keys = list(dict.fromkeys(key for row in rows for key in row))
        writer = csv.DictWriter(stream, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def paired_ratios(rows):
    observations = {}
    worker_counts = {}
    for r in rows:
        metric = "cold_completion_s" if r["phase"] == "runtime" else "call_s"
        key = (r["framework"], r["variant"], r["mode"], r["granularity"], r["phase"], r["block"])
        observations[key] = r[metric]
        worker_counts[key] = r.get("cold_model_processes" if r["phase"] == "runtime" else "model_processes")
    grouped = {}
    for (f, v, mode, grain, phase, block), value in observations.items():
        controls = []
        if mode == "concurrent":
            controls.append(("sequential", f, v, "sequential"))
        if (f, v) != ("native", "primary"):
            controls.append(("native_primary", "native", "primary", mode))
        if (mode == "concurrent" and grain == "coarse" and (f, v) != ("native", "process")
                and worker_counts[f, v, mode, grain, phase, block] == 2):
            controls.append(("native_process", "native", "process", mode))
        for label, other, variant, other_mode in controls:
            baseline = observations.get((other, variant, other_mode, grain, phase, block))
            if baseline is not None:
                grouped.setdefault((f, v, mode, grain, phase, label), []).append(value / baseline)
    return [dict(framework=f, variant=v, mode=m, granularity=g, phase=p, baseline=b,
                 case_faster_blocks=sum(x < 1 for x in ratios), **stats(ratios))
            for (f,v,m,g,p,b), ratios in sorted(grouped.items())]


def collect(campaign):
    with records(campaign) as raw:
        return collect_records(raw, json.loads((campaign / "plan.json").read_text()))


def collect_records(raw, plan):
    groups, counts = {}, {}
    rows = []
    for block, framework, variant, mode, grain in plan["order"]:
        folder = raw / f"{block:02}-{framework}-{variant}-{mode}-{grain}"
        r = json.loads((folder / "result.json").read_text())
        key = (framework, variant, mode, grain)
        if tuple(r[k] for k in ("block","framework","variant","mode","granularity")) != (block,*key):
            raise ValueError(f"result identity mismatch: {folder}")
        counts.setdefault(key, []).append(r["status"])
        if r["status"] != "PASS":
            continue
        observed = runtime_samples(folder / "samples.jsonl.gz")
        values = {"runtime": [runtime_measures(r, observed)], "cold": [], "repeat": []}
        for run in r["driver"]["runs"]:
            values["repeat" if run["period"] else "cold"].append(call_measures(r, run, observed))
        for phase, samples in values.items():
            if not samples:
                continue
            summary = {m: median(x[m] for x in samples if m in x)
                       for m in dict.fromkeys(m for x in samples for m in x)}
            for m, v in summary.items():
                groups.setdefault((*key,phase,m), []).append(v)
            rows.append(dict(block=block,framework=framework,variant=variant,mode=mode,
                             granularity=grain,phase=phase,**summary))
    metrics = [dict(framework=f,variant=v,mode=m,granularity=g,phase=p,metric=k,**stats(vals))
               for (f,v,m,g,p,k),vals in sorted(groups.items())]
    outcomes = [dict(framework=f,variant=v,mode=m,granularity=g,planned=len(st),passed=st.count("PASS"),
                     failed=st.count("FAIL")) for (f,v,m,g),st in sorted(counts.items())]
    return metrics, outcomes, rows


def draw(metrics, out, plan):
    from comparison.run import FRAMEWORKS
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import ticker

    if not metrics:
        return
    mode = "concurrent" if any(r["mode"] == "concurrent" for r in metrics) else "sequential"
    selected = [r for r in metrics if r["mode"] == mode]
    grain = "coarse" if any(r["granularity"] == "coarse" for r in selected) else "batch"
    selected = [r for r in selected if r["granularity"] == grain]
    if grain == "coarse" and any(r["variant"] == "primary" for r in selected):
        selected = [r for r in selected if r["variant"] == "primary"]
    lookup = {(r["framework"], r["variant"], r["phase"], r["metric"]): r for r in selected}
    cases = sorted({(r["framework"], r["variant"]) for r in selected},
                   key=lambda x: (FRAMEWORKS.index(x[0]), x[1]))
    panels = [("runtime", "cold_completion_s", "Fresh process to first completed pair", "#166451")]
    if any((f, v, "repeat", "call_s") in lookup for f, v in cases):
        panels.append(("repeat", "call_s", "Next pair on the same runtime", "#263d87"))
    fig, axes = plt.subplots(1, len(panels), figsize=(3.8*len(panels)+1.7, max(3, 1.8+.27*len(cases))),
                             sharey=True, squeeze=False)
    for ax, (phase, metric, title, color) in zip(axes[0], panels):
        for y, (name, variant) in enumerate(cases):
            row = lookup.get((name, variant, phase, metric))
            if row is None:
                continue
            ax.plot([row["min"], row["max"]], [y, y], color=color, lw=1.5)
            ax.scatter(row["median"], y, s=26, color=color)
        ax.set_xscale("log")
        low, high = ax.get_xlim()
        if high / low < 2:
            ticks = ticker.MaxNLocator(nbins=4).tick_values(low, high)
            ax.set_xticks([tick for tick in ticks if low <= tick <= high])
        else:
            ax.xaxis.set_major_locator(ticker.LogLocator(base=10, subs=(1, 2, 3, 5)))
        ax.xaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))
        ax.xaxis.set_minor_formatter(ticker.NullFormatter())
        ax.set_xlabel("Wall time (seconds, log scale)")
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", alpha=.23, which="both")
    names = [DISPLAY[f] if v == "primary" else f"{DISPLAY[f]} ({v})" for f, v in cases]
    axes[0, 0].set_yticks(range(len(cases)), names)
    axes[0, 0].invert_yaxis()
    hardware = plan["hardware"]
    device = hardware.get("gpu", hardware["cpu"])
    fig.suptitle(f"Two {mode} MNIST fits on {device}", fontweight="bold")
    fig.text(.5, .015, "Dots show medians. Lines span independent runtime minima and maxima.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .05, 1, .96))
    fig.savefig(out / f"{grain}-latency.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--plot",action="store_true")
    a=p.parse_args()
    out=a.output or a.campaign/"tables"
    out.mkdir(exist_ok=True,parents=True)
    metrics,outcomes,blocks=collect(a.campaign)
    write_csv(out/"metrics.csv",metrics)
    write_csv(out/"outcomes.csv",outcomes)
    write_csv(out/"blocks.csv",blocks)
    write_csv(out/"paired.csv",paired_ratios(blocks))
    if a.plot:
        draw(metrics, out, json.loads((a.campaign / "plan.json").read_text()))
