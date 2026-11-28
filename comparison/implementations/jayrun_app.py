from jayrun import Artifact, ArtifactContext, ArtifactFlow, Engine, GraphDefinition
from jayrun.context import ContextState
from jayrun.placement import Backend, Device
from jayrun.settings import ArtifactPolicy, ContextSettings, EngineSettings, RuntimeDevice

from comparison.common.jobs import read_spec


def reserve(operator, path):
    placement = operator.state.placement
    if read_spec(path)["device"] == "cuda":
        placement = operator.placement.cuda(memory_gb=0.25)
        if placement.device_id != 0:
            raise ValueError("unexpected CUDA placement")
    return placement


class GraphRuntime:
    def __init__(self, cfg):
        self.cfg = cfg
        devices = (RuntimeDevice(device=Device.GPU, backends=(Backend.CUDA,), device_id=0,
                                 memory_limit_gb=0.5),) if cfg["device"] == "cuda" else ()
        self.engine = Engine(EngineSettings(max_workers=2, max_tasks=2, runtime_devices=devices))
        self.engine.__enter__()

    def build(self):
        self.state = Artifact(name="training state")
        op = self.operator(state=self.state, outputs=(self.state,))
        flow = ArtifactFlow(op, artifact=self.state)
        self.graph = GraphDefinition(flow, entry_flows=(flow,))
        self.graph.confirm()
        self.settings = ContextSettings(
            max_iterations=self.cfg["steps"] if self.cfg["granularity"] == "batch" else 1,
            artifact_policy=ArtifactPolicy(retained_artifacts=(self.state,)))

    def run(self, path, submit):
        runs = []
        def finish(context, index):
            context.wait(timeout=150)
            if context.state is not ContextState.FINISHED:
                raise RuntimeError(str(context.report.data.failure))
            if context.artifact(self.state).value != index:
                raise ValueError("unexpected training result")

        for i in range(2):
            artifacts = ArtifactContext()
            artifacts.set({self.state: (path, i)})
            run = submit(self.engine.submit, self.graph, artifacts, settings=self.settings)
            runs.append(run)
            if self.cfg["mode"] == "sequential":
                finish(run, i)
        for i, run in enumerate(runs):
            finish(run, i)

    def close(self):
        self.engine.__exit__(None, None, None)
