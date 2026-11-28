"""Create comparison-only environments from release pins. Run with CPython 3.13."""
import argparse
from pathlib import Path
import subprocess
import sys
import venv

HERE = Path(__file__).resolve().parent
ENVS = HERE.parent / ".envs"


def pins(group):
    return dict(line.split("==") for line in (HERE / (group + ".txt")).read_text().splitlines())


def create(group):
    directory = ENVS / group
    if not (directory / "bin/python").exists():
        venv.EnvBuilder(with_pip=False).create(directory)
    return directory / "bin/python"


def pip(py, *args):
    subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", "--python", str(py), *args],
                   check=True)


def install(py, requirements, *options):
    if requirements:
        pip(py, "install", "--no-deps", *options, *(f"{n}=={v}" for n, v in requirements.items()))


def main(groups):
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("Use CPython 3.13 on Linux x86_64 for the measured environment.")
    base = pins("numeric")
    numeric = create("numeric")
    install(numeric, {"torch": base["torch"]}, "--index-url", "https://download.pytorch.org/whl/cu130")
    install(numeric, {n: v for n, v in base.items() if n != "torch"})
    pip(numeric, "check")
    site = "lib/python3.13/site-packages"
    for group in dict.fromkeys(groups):
        if group == "numeric":
            continue
        python = create(group)
        (ENVS / group / site / "study-numeric.pth").write_text(str(ENVS / "numeric" / site) + "\n")
        install(python, {n: v for n, v in pins(group).items() if base.get(n) != v})
        pip(python, "check")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("groups", nargs="*", default=["compute", "prefect", "dagster", "airflow"],
                   help="numeric, compute, prefect, dagster or airflow (default: all groups)")
    args = p.parse_args()
    if not set(args.groups) <= {"numeric", "compute", "prefect", "dagster", "airflow"}:
        p.error("groups are numeric, compute, prefect, dagster or airflow")
    main(args.groups)
