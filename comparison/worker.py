"""One measured runtime process, including its framework-managed children."""
import importlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

from comparison.common.jobs import read_spec

now = time.monotonic_ns


def main(filename):
    cfg = read_spec(filename)
    home = Path(cfg["home"])
    data = {"driver_ns": now(), "pid": os.getpid(), "runs": []}
    runtime = None
    try:
        name = cfg["framework"]
        module = "native" if name == "native" else name + "_app"
        if name == "jayrun":
            module = "jayrun_" + cfg["granularity"]
        elif name == "native" and cfg["granularity"] == "batch":
            module = "native_batch"
        adapter = importlib.import_module("comparison.implementations." + module)
        data["imported_ns"] = now()
        runtime = adapter.Runtime(cfg)
        data["started_ns"] = now()
        runtime.build()
        data["built_ns"] = now()
        for period in range(cfg["warm"] + 1):
            folder = home / str(period)
            folder.mkdir()
            path = folder / "spec.json"
            path.write_text(json.dumps(cfg))
            record = {"period": period, "start_ns": now(), "submissions": 0, "submit_ns": 0}
            data["runs"].append(record)

            def submit(fn, *args, **kw):
                start = now()
                try:
                    return fn(*args, **kw)
                finally:
                    record["submit_ns"] += now() - start
                    record["submissions"] += 1

            runtime.run(str(path), submit)
            record["completed_ns"] = now()
        data["ok"] = True
    except BaseException:
        data["error"] = traceback.format_exc()
        raise
    finally:
        data["closing_ns"] = now()
        try:
            if runtime:
                runtime.close()
        finally:
            data["closed_ns"] = now()
            (home / "driver.json").write_text(json.dumps(data))


if __name__ == "__main__":
    main(sys.argv[1])
