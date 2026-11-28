import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

from pipefunc import PipeFunc, Pipeline
from comparison.common.jobs import train


class Runtime:
    def __init__(self, cfg):
        self.workers = 2 if cfg["mode"] == "concurrent" else 1
        if cfg["variant"] == "process":
            self.executor = ProcessPoolExecutor(max_workers=self.workers, mp_context=mp.get_context("spawn"))
        else:
            self.executor = ThreadPoolExecutor(max_workers=self.workers)

    def build(self):
        self.pipeline = Pipeline([PipeFunc(train, output_name="done", mapspec="model[i] -> done[i]")])

    def run(self, path, submit):
        self.pipeline.map({"path": path, "model": [0, 1]}, parallel=self.workers > 1,
                          executor=self.executor if self.workers > 1 else None, storage="dict",
                          chunksizes=1, persist_memory=False, show_progress=False)

    def close(self):
        self.executor.shutdown()
