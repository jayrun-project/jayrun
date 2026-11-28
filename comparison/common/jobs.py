"""Picklable entry points. Import Torch inside the worker that owns the model."""
import json
from pathlib import Path


def read_spec(path):
    return json.loads(Path(path).read_text())


def train(path, model):
    from .training import Training
    trial = Training(path, model)
    for _ in range(trial.steps):
        trial.step()
    return trial.finish()


class ModelWorker:
    """One process-local owner for frameworks with native actors."""
    def begin(self, path, model):
        from .training import Training
        self.trial = Training(path, model)

    def step(self):
        self.trial.step()

    def finish(self):
        try:
            return self.trial.finish()
        finally:
            self.trial = None

    def coarse(self, path, model):
        return train(path, model)
