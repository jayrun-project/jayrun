"""One graph execution per fit."""
from jayrun import Artifact, ArtifactField, BaseOperator

from comparison.common.jobs import train
from comparison.implementations.jayrun_app import GraphRuntime, reserve


class Fit(BaseOperator):
    def __init__(self, *, state: Artifact, outputs: tuple[Artifact, ...]):
        super().__init__()
        self.state = ArtifactField(required=True)
        self.outputs = (ArtifactField(required=True),)

    def execute(self):
        path, index = self.state.value
        reserve(self, path)
        return train(path, index)


class Runtime(GraphRuntime):
    operator = Fit
