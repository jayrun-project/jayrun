"""Export Nsight records to portable gzip text and measure cross-model GPU overlap."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sqlite3
import subprocess

ROOT = Path(__file__).resolve().parent


def export(source, archive):
    db = source.with_suffix(".sqlite")
    if not db.exists():
        subprocess.run(["nsys", "export", "--type", "sqlite", "--output", str(db), str(source)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    queries = {
        "range": ("NVTX_EVENTS", "globalTid,start,end,text", "WHERE text LIKE 'mnist-model-%'"),
        "api": ("CUPTI_ACTIVITY_KIND_RUNTIME", "globalTid,correlationId,start,end", ""),
        "driver_api": ("CUPTI_ACTIVITY_KIND_DRIVER", "globalTid,correlationId,start,end", ""),
        "kernel": ("CUPTI_ACTIVITY_KIND_KERNEL",
                   "globalPid,correlationId,start,end,deviceId,contextId,streamId", ""),
    }
    with sqlite3.connect(db) as conn, gzip.open(archive, "wt") as out:
        tables = {name for name, in conn.execute("select name from sqlite_master where type='table'")}
        for label, (table, columns, where) in queries.items():
            if table in tables:
                for row in conn.execute(f"select {columns} from {table} {where}"):
                    out.write(json.dumps([label, *row], separators=(",", ":")) + "\n")


def duration(intervals):
    total = 0
    last = 0
    for start, end in sorted(intervals):
        total += max(0, end - max(start, last))
        last = max(end, last)
    return total


def analyze(archive):
    ranges = defaultdict(list)
    apis, kernels = [], []
    with gzip.open(archive, "rt") as f:
        for line in f:
            kind, *row = json.loads(line)
            if kind == "range":
                tid, start, end, text = row
                ranges[tid].append((start, end, int(text.split("-")[-1])))
            elif kind == "kernel":
                kernels.append(row)
            else:
                apis.append(row)
    starts = {}
    for tid, span in ranges.items():
        span.sort()
        starts[tid] = [s for s, _, _ in span]
    launch_owner = {}
    for tid, correlation, start, end in apis:
        if tid not in ranges:
            continue
        ix = bisect_right(starts[tid], start) - 1
        if ix >= 0:
            _, stop, index = ranges[tid][ix]
            if end <= stop:
                key = (tid >> 24, correlation)
                if key in launch_owner and launch_owner[key] != index:
                    raise ValueError("ambiguous model identity in trace")
                launch_owner[key] = index
    events = [[], []]
    devices, contexts, streams = set(), set(), set()
    for pid, corr, start, end, dev, context, stream in kernels:
        owner = launch_owner.get((pid >> 24, corr))
        if owner is not None:
            events[owner].append((start, end))
            devices.add(dev)
            contexts.add((pid, context))
            streams.add((pid, context, stream))
    counts = [len(ev) for ev in events]
    result = dict(total_device_kernels=len(kernels), attributed_kernels=counts,
                  model_ranges=[sum(model == i for r in ranges.values() for _, _, model in r) for i in (0, 1)],
                  devices=len(devices), contexts=len(contexts), streams=len(streams))
    if not all(counts) or len(devices) != 1:
        return dict(result, status="INCONCLUSIVE", overlap_ns=None)
    busy = list(map(duration, events))
    union = duration(events[0] + events[1])
    overlap = sum(busy) - union
    ordered = sorted((start, i) for i, ev in enumerate(events) for start, _ in ev)
    switches = sum(a[1] != b[1] for a, b in zip(ordered, ordered[1:]))
    return dict(result, status="OBSERVED", busy_ns=busy, union_ns=union, overlap_ns=overlap,
                overlap_percent_of_busy_union=100*overlap/union, chronological_model_switches=switches)


def draw(observations, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 2.0 + .46*len(observations)))
    labels = []
    for index, (label, stats) in enumerate(observations):
        labels.append(label)
        if stats["status"] != "OBSERVED":
            ax.text(.15, index, "Inconclusive capture", va="center", color="#555555", fontsize=9)
            continue
        overlap = stats["overlap_ns"] / 1e6
        a, b = [v / 1e6 - overlap for v in stats["busy_ns"]]
        left = 0
        for value, color, part in [(a, "#315878", "Linear only"), (overlap, "#cd6b28", "Both models"),
                                   (b, "#8db5b0", "MLP only")]:
            ax.barh(index, value, left=left, color=color, height=.55, label=part)
            left += value
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_xlabel("Union of labelled training kernel intervals (ms)")
    ax.set_title("Measured GPU kernel overlap on one RTX 2050", loc="left", weight="bold")
    ax.spines[["top", "right", "left"]].set_visible(False)
    handles, names = ax.get_legend_handles_labels()
    by_name = dict(zip(names, handles))
    ax.legend(by_name.values(), by_name.keys(), loc="upper center", bbox_to_anchor=(.5, -.26),
              ncol=3, frameon=False)
    fig.tight_layout()
    fig.savefig(output, dpi=165, bbox_inches="tight")
    plt.close(fig)


CAPTURES = (
    ("Jayrun, independent streams", "trace/01-jayrun-primary-concurrent-coarse"),
    ("Native PyTorch, independent streams", "trace/01-native-primary-concurrent-coarse"),
    ("Ray Core, fractional tasks", "trace/01-ray-primary-concurrent-coarse"),
    ("Native PyTorch, shared stream", "trace-default/01-native-default-stream-concurrent-coarse"),
    ("Native PyTorch, processes", "trace-process/01-native-process-concurrent-coarse"),
    ("Native PyTorch, processes, MPS", "trace-mps/01-native-process-concurrent-coarse"),
    ("Ray Core, fractional tasks, flush", "trace-ray-flush/01-ray-primary-concurrent-coarse"),
    ("Ray Core, one-call GPU workers, flush", "trace-ray-one-shot/01-ray-one-shot-concurrent-coarse"),
)


def observations():
    for label, key in CAPTURES:
        directory = ROOT / "evidence/traces" / key
        measured = analyze(directory / "cuda-events.jsonl.gz")
        if measured != json.loads((directory / "kernels.json").read_text()):
            raise ValueError(f"{label}: event intervals disagree with the published capture")
        yield label, measured


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plot", type=Path, help="write a figure from the eight published captures")
    args = p.parse_args()
    results = list(observations())
    for label, result in results:
        print(label, result["status"], result["overlap_ns"], "ns")
    if args.plot:
        draw(results, args.plot)
