import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

from comparison.common.jobs import train


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.pool = None
        if cfg["variant"] == "process":
            self.pool = ProcessPoolExecutor(max_workers=2, mp_context=mp.get_context("spawn"))
        elif cfg["mode"] == "concurrent":
            self.pool = ThreadPoolExecutor(max_workers=2)

    def build(self):
        pass

    def run(self, path, submit):
        if self.pool is None:
            for i in range(2):
                train(path, i)
            return
        futures = []
        for i in range(2):
            future = submit(self.pool.submit, train, path, i)
            futures.append(future)
            if self.cfg["mode"] == "sequential":
                future.result()
        for future in futures:
            future.result()

    def close(self):
        if self.pool:
            self.pool.shutdown()
