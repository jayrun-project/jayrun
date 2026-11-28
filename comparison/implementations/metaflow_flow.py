from metaflow import FlowSpec, Parameter, step
from comparison.common.jobs import train


class MnistTraining(FlowSpec):
    spec_path = Parameter("spec-path", required=True)

    @step
    def start(self):
        self.models = [0, 1]
        self.next(self.fit, foreach="models")

    @step
    def fit(self):
        self.finished = train(self.spec_path, self.input)
        self.next(self.join)

    @step
    def join(self, inputs):
        self.finished = sorted(branch.finished for branch in inputs)
        self.next(self.end)

    @step
    def end(self):
        if self.finished != [0, 1]:
            raise ValueError("missing model")


if __name__ == "__main__":
    MnistTraining()
