"""Check the published measurements from raw records with the Python standard library."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from comparison import analyze, tables, traces
from comparison.common.verify import verify_models
from comparison.run import FRAMEWORKS


def require(condition, message):
    if not condition:
        raise ValueError(message)


def raw_checks(campaign, plan):
    workload = plan["workload"]
    uuid = plan["hardware"]["uuid"]
    total = pairs = samples_count = 0
    with ZipFile(campaign / "raw.zip") as archive:
        reference = None
        for block, name, variant, mode, grain in [(0, "native", "primary", "sequential", "coarse"), *plan["order"]]:
            key = f"{block:02}-{name}-{variant}-{mode}-{grain}" if block else "reference"
            record = json.loads(archive.read(f"{key}/result.json"))
            require(record["status"] == "PASS" and record["returncode"] == 0 and not record["failures"]
                    and not record["timed_out"] and not record["after"]["p"], key)
            data = gzip.decompress(archive.read(f"{key}/samples.jsonl.gz"))
            samples = [json.loads(line) for line in data.splitlines()]
            require(len(samples) == record["samples"] + 2 and samples[0] == record["before"]
                    and samples[-1] == record["after"], f"{key}: sampling boundary")
            require(all(s["ac_online"] and s["gpu_limit_mw"] == 36000 for s in samples), f"{key}: power")
            runs = record["driver"]["runs"]
            require(len(runs) == (2 if block else 1), f"{key}: missing fit pair")
            for run in runs:
                models = sorted(run["models"], key=lambda m: m["model"])
                require(not run["failures"], key)
                verify_models(models, dict(workload, mode=mode), uuid, reference)
                if block:
                    require(all(m["max_weight_error"] == 0 for m in models), f"{key}: vector receipt")
                    if grain == "batch":
                        submissions = 2 if name == "jayrun" else 2 * (workload["steps"] + 2)
                        require(run["submissions"] == submissions, f"{key}: incomplete updates")
                    if campaign.name == "single-process":
                        require(all(m["pid"] == record["driver"]["pid"] for m in models), f"{key}: topology")
                    pairs += 1
                else:
                    reference = models
            if block:
                total += 1
                samples_count += len(samples)
    return total, pairs, samples_count


def check_tables(campaign):
    plan = json.loads((campaign / "plan.json").read_text())
    for name, digest in plan["locks"].items():
        require(hashlib.sha256((ROOT / "requirements" / name).read_bytes()).hexdigest() == digest, name)
    digest = hashlib.sha256()
    with ZipFile(campaign / "source.zip") as archive:
        for name in sorted(archive.namelist()):
            digest.update(name.encode() + bytes(1) + archive.read(name))
    require(digest.hexdigest() == plan["code_sha256"], f"{campaign}: measured source")
    counts = raw_checks(campaign, plan)
    metrics, outcomes, blocks = analyze.collect(campaign)
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for name, rows in (("blocks", blocks), ("metrics", metrics), ("outcomes", outcomes),
                           ("paired", analyze.paired_ratios(blocks))):
            filename = f"{name}.csv"
            analyze.write_csv(directory / filename, rows)
            require((directory / filename).read_bytes() == (campaign / "tables" / filename).read_bytes(), filename)
    require(tables.render(campaign) == (campaign / "tables/summary.md").read_text(), "detailed tables")
    if campaign.name == "primary":
        with (ROOT / "timings.csv").open() as f:
            timings = list(csv.DictReader(f))
        clocks = {}
        for row in blocks:
            key = tuple(str(row[k]) for k in ("block", "framework", "variant", "mode", "granularity"))
            if row["phase"] == "runtime":
                clocks.setdefault(key, {})["cold_s"] = row["cold_completion_s"]
            if row["phase"] == "repeat":
                clocks.setdefault(key, {})["repeat_s"] = row["call_s"]
        for row in timings:
            key = tuple(row[k] for k in ("block", "framework", "variant", "mode", "granularity"))
            require(clocks.pop(key) == {k: float(row[k]) for k in ("cold_s", "repeat_s")}, str(key))
        require(not clocks, "missing block timings")
    print(f"{campaign.name}: {counts[0]} runtimes, {counts[1]*2} matching fits, {counts[2]:,} AC readings")
    return {(r["framework"], r["variant"], r["mode"], r["granularity"], r["phase"], r["metric"]): r for r in metrics}


def readme_rows(primary, local):
    inventory = json.loads((ROOT / "requirements/sources.json").read_text())["frameworks"]
    for name in FRAMEWORKS:
        def value(mode, phase, metric, number_format):
            row = primary.get((name, "primary", mode, "coarse", phase, metric))
            return format(row["median"], number_format) if row and row["n"] == 5 else "—"
        version = inventory[name]["torch"] if name == "native" else inventory[name]["version"]
        label = f"{analyze.DISPLAY[name]} {version}"
        times = [value("concurrent", "runtime", "cold_completion_s", ".3g"),
                 value("sequential", "repeat", "call_s", ".3g"), value("concurrent", "repeat", "call_s", ".3g")]
        memory = [value("concurrent", "runtime", metric, ",.0f")
                  for metric in ("peak_cgroup_memory_mib", "peak_pss_mib", "peak_owned_gpu_mib")]
        yield [label, *times, *memory]
    for name in ("native", "jayrun", "ray", "dask", "parsl"):
        cells = []
        for data in (primary, local):
            variant = "thread-actors" if name == "dask" and data is local else "primary"
            for mode in ("sequential", "concurrent"):
                row = data.get((name, variant, mode, "batch", "repeat", "call_s"))
                cells.append(f"{1000*row['median']:.1f}" if row else "—")
        yield [analyze.DISPLAY[name], *cells]


def capture_rows(results):
    for label, r in results:
        if r["status"] == "OBSERVED":
            overlap = f"{r['overlap_ns'] / 1e6:.3f}" if r["overlap_ns"] else "0"
            share = f"{r['overlap_percent_of_busy_union']:.2f}%" if r["overlap_ns"] else "0%"
        else:
            overlap, share = "Inconclusive", "—"
        yield [label, " / ".join(map(str, r["model_ranges"])), overlap, share]


def verify_source():
    receipt = json.loads((ROOT / "evidence/version.json").read_text())
    package = ROOT.parent / "jayrun"
    hashes = {}
    for file in package.rglob("*"):
        if file.is_file() and "__pycache__" not in file.parts and file.suffix not in {".pyc", ".pyo"}:
            hashes[file.relative_to(ROOT.parent).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    payload = "".join(f"{hashes[name]}  {name}\n" for name in sorted(hashes)).encode()
    require(len(hashes) == receipt["package_files"] and
            hashlib.sha256(payload).hexdigest() == receipt["package_files_digest"],
            "the local Jayrun package differs from the qualified 0.4.0 source")
    print(f"Jayrun {receipt['version']}: {len(hashes)} package files match the release receipt")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-source", action="store_true", help="also compare this checkout with published Jayrun 0.4.0")
    parser.add_argument("--show-rows", action="store_true", help="print the numerical tables as Markdown")
    args = parser.parse_args()
    if args.check_source:
        verify_source()
    primary, local = (check_tables(ROOT / "evidence" / campaign) for campaign in ("primary", "single-process"))
    view = (ROOT / "README.md").read_text().splitlines()
    results = list(traces.observations())
    for cells in [*readme_rows(primary, local), *capture_rows(results)]:
        line = "| " + " | ".join(cells) + " |"
        if args.show_rows:
            print(line)
        else:
            require(view.count(line) == 1, f"README disagrees with evidence: {line}")
    print(f"{len(results)} individual Nsight captures checked against exported events")


if __name__ == "__main__":
    main()
