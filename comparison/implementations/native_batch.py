from concurrent.futures import ThreadPoolExecutor

from comparison.common.jobs import ModelWorker


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lanes = [ThreadPoolExecutor(max_workers=1) for _ in range(2)]

    def build(self):
        pass

    def run(self, path, submit):
        finished = []
        for i, lane in enumerate(self.lanes):
            owner = ModelWorker()
            futures = [submit(lane.submit, owner.begin, path, i)]
            for _ in range(self.cfg["steps"]):
                futures.append(submit(lane.submit, owner.step))
            futures.append(submit(lane.submit, owner.finish))
            if self.cfg["mode"] == "sequential":
                for future in futures:
                    future.result()
            finished.extend(futures)
        for future in finished:
            future.result()

    def close(self):
        for lane in self.lanes:
            lane.shutdown()
