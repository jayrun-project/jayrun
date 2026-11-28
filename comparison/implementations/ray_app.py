import ray

from comparison.common.jobs import ModelWorker, train


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        ray.init(num_cpus=2, num_gpus=int(cfg["device"] == "cuda"),
                 include_dashboard=False, object_store_memory=100 * 1024**2,
                 log_to_driver=False)
        self.resources = dict(num_cpus=1, num_gpus=0.5 if cfg["device"] == "cuda" else 0)

    def build(self):
        self.actors = []
        if self.cfg["variant"] == "actors" or self.cfg["granularity"] == "batch":
            actor = ray.remote(**self.resources)(ModelWorker)
            self.actors = [actor.remote() for _ in range(2)]
        else:
            # The primary retains workers. Ray's ordinary GPU task lifetime is one call.
            calls = 1 if self.cfg["variant"] == "one-shot" else 0
            self.job = ray.remote(max_calls=calls, **self.resources)(train)

    def run(self, path, submit):
        refs = []
        for i in range(2):
            if self.cfg["granularity"] == "batch":
                actor = self.actors[i]
                chain = [submit(actor.begin.remote, path, i)]
                for _ in range(self.cfg["steps"]):
                    chain.append(submit(actor.step.remote))
                chain.append(submit(actor.finish.remote))
            elif self.actors:
                chain = [submit(self.actors[i].coarse.remote, path, i)]
            else:
                chain = [submit(self.job.remote, path, i)]
            refs.extend(chain)
            if self.cfg["mode"] == "sequential":
                ray.get(chain)
        ray.get(refs)

    def close(self):
        ray.shutdown()
