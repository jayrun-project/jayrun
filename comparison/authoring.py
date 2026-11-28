"""Count the complete public adapter source, with shared Jayrun code in each mode."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Each row is directly executable through run.py. Include workflow definitions and drivers.
ADAPTERS = {
    "native coarse": ("native",), "native per-update": ("native_batch",),
    "Jayrun coarse": ("jayrun_app", "jayrun_coarse"), "Jayrun per-update": ("jayrun_app", "jayrun_batch"),
    "Ray": ("ray_app",), "Dask": ("dask_app",), "pipefunc": ("pipefunc_app",), "Parsl": ("parsl_app",),
    "Prefect": ("prefect_app",), "Dagster": ("dagster_app",), "Kedro": ("kedro_app",),
    "Metaflow": ("metaflow_app", "metaflow_flow"), "Luigi": ("luigi_app",),
    "Airflow": ("airflow_app", "airflow_dag"), "Joblib": ("joblib_app",),
}


def lines(path):
    text = path.read_text()
    omitted = set()
    for obj in ast.walk(ast.parse(text)):
        body = getattr(obj, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr):
            value = body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                omitted.update(range(value.lineno, value.end_lineno+1))
    return sum(i not in omitted and bool(line.strip()) and not line.lstrip().startswith("#")
               for i,line in enumerate(text.splitlines(), 1))


if __name__ == "__main__":
    for label, modules in ADAPTERS.items():
        size = sum(lines(ROOT / "implementations" / (name + ".py")) for name in modules)
        print(f"{label:<21} {size:>3}  {', '.join(modules)}")
