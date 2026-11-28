import subprocess
import sys
from pathlib import Path


class Runtime:
    def __init__(self, cfg):
        self.workers = 2 if cfg["mode"] == "concurrent" else 1

    def build(self):
        self.program = str(Path(__file__).with_name("metaflow_flow.py"))

    def run(self, path, submit):
        subprocess.run([sys.executable, self.program, "--no-pylint", "run",
                        "--max-workers", str(self.workers), "--spec-path", path], check=True)

    def close(self):
        pass
