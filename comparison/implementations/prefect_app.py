from prefect import flow, task
from prefect.cache_policies import NO_CACHE
from prefect.task_runners import ProcessPoolTaskRunner, ThreadPoolTaskRunner
from comparison.common.jobs import train


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg

    def build(self):
        work = task(train, cache_policy=NO_CACHE, persist_result=False)
        cls = ProcessPoolTaskRunner if self.cfg["variant"] == "process" else ThreadPoolTaskRunner
        runner = cls(max_workers=2 if self.cfg["mode"] == "concurrent" else 1)

        @flow(task_runner=runner, persist_result=False)
        def training_flow(path):
            jobs = [work.submit(path, i) for i in range(2)]
            return [job.result() for job in jobs]

        self.flow = training_flow

    def run(self, path, submit):
        self.flow(path)

    def close(self):
        pass  # The ephemeral API's process-exit cleanup is inside the outer clock.
