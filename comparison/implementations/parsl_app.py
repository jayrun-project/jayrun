from pathlib import Path
import parsl
from parsl import python_app
from parsl.config import Config
from parsl.executors import HighThroughputExecutor, ThreadPoolExecutor
from parsl.providers import LocalProvider

from comparison.common.jobs import train


def begin(path, index):
    from comparison.common.training import Training
    return Training(path, index)


def update(state):
    state.step()
    return state


def finish(state):
    return state.finish()


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        if cfg["variant"] == "process":
            exe = HighThroughputExecutor(max_workers_per_node=2, cores_per_worker=1,
                address="127.0.0.1", provider=LocalProvider(init_blocks=1, min_blocks=1, max_blocks=1))
        else:
            exe = ThreadPoolExecutor(max_threads=2)
        self.dfk = parsl.load(Config(executors=[exe], strategy="none",
                                     run_dir=str(Path(cfg["home"]) / "parsl")))

    def build(self):
        if self.cfg["granularity"] == "batch":
            self.begin = python_app(begin, data_flow_kernel=self.dfk)
            self.update = python_app(update, data_flow_kernel=self.dfk)
            self.finish = python_app(finish, data_flow_kernel=self.dfk)
        else:
            self.app = python_app(train, data_flow_kernel=self.dfk)

    def run(self, path, submit):
        tasks = []
        for i in range(2):
            if self.cfg["granularity"] == "batch":
                state = submit(self.begin, path, i)
                for _ in range(self.cfg["steps"]):
                    state = submit(self.update, state)
                task = submit(self.finish, state)
            else:
                task = submit(self.app, path, i)
            tasks.append(task)
            if self.cfg["mode"] == "sequential":
                task.result()
        for task in tasks:
            task.result()

    def close(self):
        self.dfk.cleanup()
        parsl.clear()
