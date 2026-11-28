"""One graph iteration per optimizer update."""
from jayrun import Artifact, ArtifactField, BaseOperator, Data

from comparison.implementations.jayrun_app import GraphRuntime, reserve


class Update(BaseOperator):
    def __init__(self, *, state: Artifact, outputs: tuple[Artifact, ...]):
        super().__init__()
        self.state = ArtifactField(required=True)
        self.outputs = (ArtifactField(required=True),)

    def execute(self):
        from comparison.common.training import Training

        value = self.state.value
        placement = self.state.placement
        if isinstance(value, tuple):
            path, index = value
            placement = reserve(self, path)
            value = Training(path, index)
        value.step()
        if value.step_index == value.steps:
            return value.finish()
        return Data(value=value, placement=placement)


class Runtime(GraphRuntime):
    operator = Update
