from distributed import Client, LocalCluster

from comparison.common.jobs import ModelWorker, train


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        actors = cfg["granularity"] == "batch"
        processes = cfg["variant"] == "process" or (actors and cfg["variant"] != "thread-actors")
        workers = 2 if actors or processes else 1
        threads = 2 // workers
        self.cluster = LocalCluster(n_workers=workers, threads_per_worker=threads,
                                    processes=processes, resources={"slot": threads},
                                    memory_limit=0, dashboard_address=None)
        self.client = Client(self.cluster)

    def build(self):
        self.actors = []
        if self.cfg["granularity"] == "batch":
            workers = sorted(self.client.scheduler_info()["workers"])
            self.actors = [self.client.submit(ModelWorker, actor=True, workers=[w], pure=False).result()
                           for w in workers]

    def run(self, path, submit):
        if self.actors:
            groups = [[0], [1]] if self.cfg["mode"] == "sequential" else [[0, 1]]
            for group in groups:
                # Actor RPCs can arrive out of order. Complete initialization before
                # queuing identical updates, then await every update before releasing state.
                begins = [submit(self.actors[i].begin, path, i) for i in group]
                for future in begins:
                    future.result()
                steps = [submit(self.actors[i].step) for _ in range(self.cfg["steps"]) for i in group]
                for future in steps:
                    future.result()
                finishes = [submit(self.actors[i].finish) for i in group]
                for future in finishes:
                    future.result()
            return
        futures = []
        for i in range(2):
            future = submit(self.client.submit, train, path, i, pure=False, resources={"slot": 1})
            futures.append(future)
            if self.cfg["mode"] == "sequential":
                future.result()
        self.client.gather(futures)

    def close(self):
        self.client.close()
        self.cluster.close()
