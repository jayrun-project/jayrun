from joblib import Parallel, delayed
from comparison.common.jobs import train


class Runtime:
    def __init__(self, cfg):
        self.pool = Parallel(n_jobs=2 if cfg["mode"] == "concurrent" else 1,
                             backend="loky" if cfg["variant"] == "process" else "threading",
                             batch_size=1)
        self.pool.__enter__()

    def build(self):
        self.job = delayed(train)

    def run(self, path, submit):
        self.pool(self.job(path, i) for i in range(2))

    def close(self):
        self.pool.__exit__(None, None, None)
