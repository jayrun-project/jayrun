from pathlib import Path
from dagster import DagsterInstance, execute_job, job, multiprocess_executor, op, reconstructable
from comparison.common.jobs import train


@op(config_schema={"path": str})
def linear(context):
    return train(context.op_config["path"], 0)


@op(config_schema={"path": str})
def mlp(context):
    return train(context.op_config["path"], 1)


@job(executor_def=multiprocess_executor)
def training_job():
    linear()
    mlp()


def job_factory():
    return training_job


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.instance = DagsterInstance.local_temp(tempdir=cfg["home"], overrides={"telemetry": {"enabled": False}})

    def build(self):
        self.graph = reconstructable(job_factory)

    def run(self, path, submit):
        config = {"ops": {name: {"config": {"path": path}} for name in ["linear", "mlp"]}}
        if self.cfg["mode"] == "sequential" and self.cfg["variant"] != "process":
            result = training_job.execute_in_process(instance=self.instance, run_config=config)
            if not result.success:
                raise RuntimeError("Dagster in-process job failed")
        else:
            config["execution"] = {"config": {"max_concurrent": 2 if self.cfg["mode"] == "concurrent" else 1}}
            with execute_job(self.graph, instance=self.instance, run_config=config) as result:
                if not result.success:
                    raise RuntimeError("Dagster multiprocess job failed")

    def close(self):
        self.instance.dispose()
