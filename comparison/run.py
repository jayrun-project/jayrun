#!/usr/bin/env python3
"""Compare two deterministic MNIST fits using a selected Python framework."""
import argparse
import csv
import json
import os
from pathlib import Path
import random
from statistics import median
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

FRAMEWORKS = ("native", "jayrun", "ray", "dask", "pipefunc", "parsl", "prefect", "dagster",
              "kedro", "metaflow", "luigi", "airflow", "joblib")
BATCH = {"native", "jayrun", "ray", "dask", "parsl"}
COARSE_VARIANTS = {
    "native": ("process", "default-stream"), "ray": ("actors", "one-shot"),
    "dask": ("process",), "pipefunc": ("process",), "parsl": ("process",), "prefect": ("process",),
    "dagster": ("process",), "kedro": ("process",), "joblib": ("process",),
}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    select = p.add_mutually_exclusive_group()
    select.add_argument("--campaign", choices=("primary", "single-process"),
                        help="use all five published blocks in their recorded order")
    select.add_argument("--framework", choices=(*FRAMEWORKS, "all"), default="jayrun", help="framework to run")
    p.add_argument("--mode", choices=("concurrent", "sequential", "both"), default="concurrent")
    p.add_argument("--granularity", choices=("coarse", "batch"), default="coarse",
                   help="schedule a whole fit or each update (native, jayrun, ray, dask, parsl)")
    p.add_argument("--variant", choices=("primary", "actors", "process", "default-stream", "one-shot", "thread-actors"),
                   default="primary", help="alternative worker policy for a selected framework")
    p.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    p.add_argument("--gpu-index", type=int, default=0, help="physical NVIDIA device index")
    p.add_argument("--repetitions", type=int, default=1, help="fresh runtimes per configuration")
    p.add_argument("--samples", type=int, default=4096, help="training examples per epoch")
    p.add_argument("--validation", type=int, default=1024, help="held-out examples")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch", type=int, default=64, help="images per optimizer update")
    p.add_argument("--width", type=int, default=64, help="MLP hidden units")
    p.add_argument("--data", type=Path, default=ROOT / "data", help="local MNIST cache")
    p.add_argument("--mnist-source", type=Path, help="reuse the four compressed IDX files in this directory")
    p.add_argument("--csv", type=Path, help="save per-block timings and outcomes to a new file")
    p.add_argument("--timeout", type=int, default=240, help="seconds per runtime")
    p.add_argument("--require-ac", action="store_true", help="check mains power throughout each run")
    p.add_argument("--min-gpu-limit-w", type=float, help="minimum enforced GPU power ceiling, in watts")
    p.add_argument("--systemd-scope", action="store_true", help="monitor a dedicated Linux user scope")
    return p


def cases(args, p):
    names = FRAMEWORKS if args.framework == "all" else (args.framework,)
    if args.framework == "all" and args.variant != "primary":
        p.error("--variant requires a single framework")
    if args.granularity == "batch":
        if args.framework != "all" and args.framework not in BATCH:
            p.error(f"{args.framework} has a whole-fit implementation; use --granularity coarse")
        names = [name for name in names if name in BATCH]
    for name in names:
        variants = COARSE_VARIANTS.get(name, ()) if args.granularity == "coarse" else ()
        if args.granularity == "batch" and name == "dask":
            variants = ("thread-actors",)
        if args.variant not in ("primary", *variants):
            p.error(f"{args.variant} is unavailable for {name} at {args.granularity} granularity")
    modes = ("sequential", "concurrent") if args.mode == "both" else (args.mode,)
    if "sequential" in modes and args.variant == "process" and args.framework in {"kedro", "joblib", "pipefunc"}:
        p.error(f"{args.framework}'s process-pool alternative needs --mode concurrent")
    return [(name, mode) for name in names for mode in modes]


def interpreter(name):
    group = name if name in {"prefect", "dagster", "airflow"} else "compute"
    if name in {"native", "jayrun"}:
        group = "numeric"
    candidate = ROOT / ".envs" / group / "bin/python"
    return str(candidate) if candidate.is_file() else sys.executable


def environment(cfg, python, hw):
    home = Path(cfg["home"])
    env = dict(os.environ)
    for k in ["PREFECT_API_URL", "DASK_SCHEDULER_ADDRESS", "RAY_ADDRESS", "AIRFLOW_HOME"]:
        env.pop(k, None)
    env.update(PYTHONPATH=str(ROOT.parent), PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               PATH=str(Path(python).parent) + os.pathsep + env["PATH"],
               VIRTUAL_ENV=str(Path(python).parent.parent), HOME=str(home),
               XDG_CACHE_HOME=str(home / "cache"), XDG_CONFIG_HOME=str(home / "config"),
               PYTHONHASHSEED="0", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", CUBLAS_WORKSPACE_CONFIG=":4096:8",
               CUDA_VISIBLE_DEVICES=hw.get("uuid", ""), METAFLOW_USER="benchmark",
               METAFLOW_USER_NAME="benchmark", METAFLOW_DEFAULT_METADATA="local",
               METAFLOW_DATASTORE_SYSROOT_LOCAL=str(home / "metaflow"), DISABLE_TRACING="1",
               PREFECT_HOME=str(home / "prefect"), PREFECT_SERVER_ANALYTICS_ENABLED="false",
               PREFECT_SERVER_EPHEMERAL_ENABLED="true", PREFECT_UI_ENABLED="false",
               KEDRO_DISABLE_TELEMETRY="1",
               KEDRO_MP_CONTEXT="spawn",
               RAY_USAGE_STATS_ENABLED="0", RAY_DEDUP_LOGS="0",
               NO_PROXY="127.0.0.1,localhost," + env.get("NO_PROXY", ""),
               no_proxy="127.0.0.1,localhost," + env.get("no_proxy", ""))
    # All control traffic is local; no proxy or usage reporting is needed during execution.
    for key in list(env):
        if key.lower() in ("http_proxy", "https_proxy", "all_proxy", "ftp_proxy"):
            env.pop(key)
    return env


def fit_pair(home, framework, mode, variant, granularity, args, observer, hardware, reference=None):
    from comparison.analyze import runtime_measures
    from comparison.common.measurement import measure
    from comparison.common.verify import verify_pair

    home.mkdir()
    cfg = dict(framework=framework, mode=mode, variant=variant, granularity=granularity,
               samples=args.samples, validation=args.validation, epochs=args.epochs, width=args.width,
               batch=args.batch, steps=args.samples // args.batch * args.epochs, device=args.device,
               data=str(args.data.resolve()), home=str(home), gate=mode == "concurrent",
               streams="default" if variant == "default-stream" else "independent",
               warm=int(reference is not None))
    spec = home / "cell.json"
    spec.write_text(json.dumps(cfg))
    py = interpreter(framework)
    command = [py, "-m", "comparison.worker", str(spec)]
    result = measure(command, environment(cfg, py, hardware), home, observer, args.timeout)
    if not result["power_verified"]:
        raise RuntimeError("power conditions changed during the run")
    if args.systemd_scope and not result["scope_observed"]:
        raise RuntimeError("requested systemd scope was unavailable")
    if result["returncode"] or result["timed_out"] or result["residual_processes"]:
        log = (home / "console.log").read_text(errors="replace").splitlines()
        raise RuntimeError(f"worker exit={result['returncode']}, timeout={result['timed_out']}, "
                           f"residual processes={result['residual_processes']}\n" + "\n".join(log[-12:]))
    result["driver"] = json.loads((home / "driver.json").read_text())
    runs = result["driver"]["runs"]
    if len(runs) != 1 + cfg["warm"]:
        raise ValueError("the worker did not finish the expected number of pairs")
    for period in range(len(runs)):
        models = verify_pair(home / str(period), cfg, hardware.get("uuid"), reference)
        runs[period]["models"] = models
    metrics = runtime_measures(result, result["observations"])
    times = {key: metrics.get(key) for key in (
        "startup_s", "build_s", "shutdown_s", "peak_cgroup_memory_mib", "peak_pss_mib", "peak_owned_gpu_mib",
        "peak_board_mib", "peak_processes", "peak_threads", "cgroup_cpu_percent", "mean_sampled_gpu_util_percent",
        "residual_processes", "residual_owned_gpu_mib")}
    times["cold_s"] = metrics["cold_completion_s"]
    if reference is not None:
        times["repeat_s"] = (runs[1]["completed_ns"] - runs[1]["start_ns"]) / 1e9
    return models, times


def run(args, selections, observer, scratch):
    from comparison.common.dataset import prepare

    prepare(args.data, args.mnist_source)
    hardware = observer.hardware()
    print(f"Device: {hardware.get('gpu', hardware['cpu'])}. Computing the native sequential reference.",
          flush=True)
    reference, _ = fit_pair(scratch / "reference", "native", "sequential", "primary", "coarse",
                            args, observer, hardware)
    rows = []
    for block, name, variant, mode, grain in selections:
        row = dict(block=block, framework=name, mode=mode, variant=variant,
                   granularity=grain, device=args.device)
        cell = f"{block}-{name}-{variant}-{mode}-{grain}"
        try:
            models, times = fit_pair(scratch / cell, name, mode, variant, grain,
                                     args, observer, hardware, reference)
            row.update(status="PASS", **times, steps_per_model=models[0]["steps"],
                       linear_accuracy=models[0]["validation_accuracy"], mlp_accuracy=models[1]["validation_accuracy"])
            for label, model in zip(("linear", "mlp"), models, strict=True):
                row[f"{label}_initial_sha256"] = model["initial"]
                row[f"{label}_final_sha256"] = model["final"]
                row[f"{label}_validation_loss"] = model["validation_loss"]
            row["gpu_uuid"] = models[0]["gpu_uuid"]
            print(f"PASS {cell}   cold {times['cold_s']:.3f} s   repeat {times['repeat_s']:.4f} s", flush=True)
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            row.update(status="FAIL", error=str(error))
            print(f"FAIL {cell}: {error}", file=sys.stderr, flush=True)
        rows.append(row)
    if args.csv:
        with args.csv.open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
                                    lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("\nConfiguration                             Passed    Median cold (s)    Median repeat (s)")
    for name, variant, mode, grain in dict.fromkeys(cell[1:] for cell in selections):
        group = [r for r in rows if (r["framework"], r["variant"], r["mode"], r["granularity"]) ==
                 (name, variant, mode, grain)]
        passed = [r for r in group if r["status"] == "PASS"]
        counts = f"{len(passed)}/{len(group)}"
        times = (f"{median(r['cold_s'] for r in passed):15.3f}   {median(r['repeat_s'] for r in passed):18.4f}"
                 if passed else "              —                    —")
        print(f"{' '.join((name, variant, mode, grain)):<40} {counts:<8} {times}")
    print(f"Reference validation: linear {reference[0]['validation_accuracy']:.2%}, "
          f"MLP {reference[1]['validation_accuracy']:.2%}.")
    return int(any(row["status"] == "FAIL" for row in rows))


def schedule(args, cli):
    if args.campaign:
        if (args.mode, args.granularity, args.variant, args.repetitions) != ("concurrent", "coarse", "primary", 1):
            cli.error("--campaign supplies its own modes, granularity, variants and repetition count")
        plan = json.loads((ROOT / "evidence" / args.campaign / "plan.json").read_text())
        return [tuple(cell) for cell in plan["order"]]
    choices = cases(args, cli)
    randomizer = random.Random(401)
    order = []
    for block in range(1, args.repetitions + 1):
        group = choices.copy()
        randomizer.shuffle(group)
        order.extend((block, name, args.variant, mode, args.granularity) for name, mode in group)
    return order


def main():
    p = parser()
    args = p.parse_args()
    selections = schedule(args, p)
    if not sys.platform.startswith("linux"):
        p.error("this benchmark uses Linux process accounting")
    import fcntl
    if min(args.samples, args.validation, args.epochs, args.batch, args.width, args.repetitions, args.timeout) < 1:
        p.error("workload sizes, repetitions and timeout must be positive")
    if args.samples % args.batch or args.samples > 60000 or args.validation > 10000:
        p.error("batch must divide samples; MNIST has 60,000 training and 10,000 validation candidates")
    if args.gpu_index < 0 or (args.min_gpu_limit_w is not None and
                              (args.device != "cuda" or not args.min_gpu_limit_w > 0)):
        p.error("use a nonnegative GPU index and a positive power ceiling with CUDA")
    if args.csv and (args.csv.exists() or not args.csv.parent.is_dir()):
        p.error("--csv needs a new file in an existing directory")
    numeric = ROOT / ".envs/numeric/bin/python"
    if numeric.exists() and Path(sys.prefix).resolve() != numeric.parent.parent.resolve():
        os.execv(str(numeric), [str(numeric), str(ROOT / "run.py"), *sys.argv[1:]])
    from comparison.common.measurement import Observer
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    with (work / "benchmark.lock").open("a") as lock, TemporaryDirectory(dir=work) as scratch:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            p.error("another comparison is running in this checkout")
        observer = Observer(args.device, args.gpu_index, require_ac=args.require_ac,
                            min_gpu_limit_w=args.min_gpu_limit_w, systemd_scope=args.systemd_scope)
        try:
            return run(args, selections, observer, Path(scratch))
        finally:
            observer.close()


if __name__ == "__main__":
    sys.exit(main())
