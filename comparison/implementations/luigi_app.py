from pathlib import Path
import luigi
from comparison.common.jobs import train


class TrainTask(luigi.Task):
    spec_path = luigi.Parameter()
    model = luigi.IntParameter()
    resources = {"gpu_slot": 1}

    def output(self):
        return luigi.LocalTarget(str(Path(self.spec_path).parent / f"luigi-{self.model}.done"))

    def run(self):
        train(self.spec_path, self.model)
        with self.output().open("w") as target:
            target.write("finished")


class Runtime:
    def __init__(self, cfg):
        self.workers = 2 if cfg["mode"] == "concurrent" else 1
        luigi.configuration.get_config().set("resources", "gpu_slot", "2")

    def build(self):
        pass

    def run(self, path, submit):
        tasks = [TrainTask(spec_path=path, model=i) for i in range(2)]
        result = luigi.build(tasks, workers=self.workers, local_scheduler=True, detailed_summary=True)
        if result.status != luigi.execution_summary.LuigiStatusCode.SUCCESS:
            raise RuntimeError(str(result.summary_text))

    def close(self):
        pass
