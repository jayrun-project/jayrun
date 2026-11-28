from kedro.io import DataCatalog, MemoryDataset, SharedMemoryDataCatalog
from kedro.pipeline import node, pipeline
from kedro.runner import ParallelRunner, SequentialRunner, ThreadRunner

from comparison.common.jobs import train


def linear(path):
    return train(path, 0)


def mlp(path):
    return train(path, 1)


class Runtime:
    def __init__(self, cfg):
        if cfg["mode"] == "sequential":
            self.runner = SequentialRunner()
        elif cfg["variant"] == "process":
            self.runner = ParallelRunner(max_workers=2)
        else:
            self.runner = ThreadRunner(max_workers=2)

    def build(self):
        self.pipeline = pipeline([node(linear, "path", "linear_done"), node(mlp, "path", "mlp_done")])

    def run(self, path, submit):
        catalog = SharedMemoryDataCatalog if isinstance(self.runner, ParallelRunner) else DataCatalog
        self.runner.run(self.pipeline, catalog({"path": MemoryDataset(data=path)}))

    def close(self):
        pass
