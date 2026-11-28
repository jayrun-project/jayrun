"""The identical FP32 numerical payload for every adapter, including native."""
import hashlib
import json
import os
import threading
import time
from contextlib import nullcontext
from pathlib import Path

import numpy as np
import torch
from torch import nn

from comparison.models import make_model
from .jobs import read_spec

_lock = threading.Lock()
_datasets = {}
_configured_pid = None
now = time.monotonic_ns


def flat_weights(module):
    return torch.cat([p.detach().flatten() for p in module.parameters()]).cpu().numpy()


def dataset(spec):
    global _configured_pid
    key = (os.getpid(), spec["data"], spec["samples"], spec["validation"], spec["device"])
    with _lock:
        if _configured_pid != os.getpid():
            torch.set_num_threads(1)
            torch.use_deterministic_algorithms(True)
            torch.backends.cuda.matmul.fp32_precision = "ieee"
            torch.backends.cudnn.conv.fp32_precision = "ieee"
            torch.backends.cudnn.benchmark = False
            # Resolve lazy optimizer dependencies once before two threads construct SGD.
            import torch._dynamo as _dynamo  # noqa: F401
            _configured_pid = os.getpid()
        if key not in _datasets:
            arrays = []
            for split, count in [("train", spec["samples"]), ("t10k", spec["validation"])]:
                for field in ["images-idx3", "labels-idx1"]:
                    raw = np.load(Path(spec["data"]) / f"{split}-{field}-ubyte.npy", mmap_mode="r")
                    tensor = torch.from_numpy(raw[:count].copy()).to(spec["device"])
                    arrays.append(tensor.flatten(1).float().div_(255) if "images" in field else tensor.long())
            if spec["device"] == "cuda":
                torch.cuda.synchronize()
            _datasets[key] = arrays
        return _datasets[key]


class Training:
    def __init__(self, path, index):
        self.entry = now()
        spec = self.spec = read_spec(path)
        self.index = index
        self.directory = Path(path).parent
        self.cuda = spec["device"] == "cuda"
        self.x, self.y, self.vx, self.vy = dataset(spec)
        self.stream = None
        if self.cuda:
            self.stream = (torch.cuda.Stream() if spec["streams"] == "independent"
                           else torch.cuda.default_stream())
        self.step_index = 0
        self.batch = spec["batch"]
        self.steps_per_epoch = spec["samples"] // self.batch
        self.steps = self.steps_per_epoch * spec["epochs"]
        self.model = make_model(index, spec["width"])
        self.initial = hashlib.sha256(flat_weights(self.model).tobytes()).hexdigest()
        with self.scope():
            self.model.to(spec["device"])
            self.opt = torch.optim.SGD(self.model.parameters(), lr=0.08, momentum=0.9, foreach=False)
            self.orders = [torch.randperm(len(self.y), generator=torch.Generator().manual_seed(812 + e))
                           .to(spec["device"]).reshape(-1, self.batch) for e in range(spec["epochs"])]
            self.loss_before = self.probe_loss()
            self.loss_sums = torch.zeros(spec["epochs"], device=spec["device"])
            if self.cuda:
                self.events = (torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True))
                self.stream.synchronize()
        self.ready = now()
        self.begin = self.end = None

    def scope(self):
        return torch.cuda.stream(self.stream) if self.cuda else nullcontext()

    def probe_loss(self):
        with torch.no_grad():
            n = min(len(self.y), 512)
            return nn.functional.cross_entropy(self.model(self.x[:n]), self.y[:n]).item()

    def rendezvous(self):
        if self.spec["gate"]:
            (self.directory / f"ready-{self.index}").touch(exist_ok=False)
            peer = self.directory / f"ready-{1-self.index}"
            deadline = time.monotonic() + self.spec.get("gate_timeout", 75)
            while not peer.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("second training job did not reach the concurrent start gate")
                time.sleep(.002)

    def step(self):
        if self.step_index >= self.steps:
            raise ValueError("too many optimizer updates")
        if self.step_index == 0:
            self.rendezvous()
        with self.scope():
            if self.begin is None:
                self.begin = now()
                if self.cuda:
                    self.events[0].record()
            epoch, offset = divmod(self.step_index, self.steps_per_epoch)
            indices = self.orders[epoch][offset]
            self.opt.zero_grad(set_to_none=True)
            loss = nn.functional.cross_entropy(self.model(self.x[indices]), self.y[indices])
            loss.backward()
            self.opt.step()
            self.loss_sums[epoch].add_(loss.detach())
            self.step_index += 1
            if self.step_index == self.steps:
                if self.cuda:
                    self.events[1].record()
                    self.stream.synchronize()
                self.end = now()

    def finish(self):
        if self.step_index != self.steps:
            raise ValueError("missing optimizer updates")
        with self.scope(), torch.inference_mode():
            self.model.eval()
            logits = self.model(self.vx)
            loss = nn.functional.cross_entropy(logits, self.vy).item()
            correct = int((logits.argmax(1) == self.vy).sum().item())
            after = self.probe_loss()
            weights = flat_weights(self.model)
            epoch_loss = (self.loss_sums / self.steps_per_epoch).cpu().tolist()
        params = sum(p.numel() for p in self.model.parameters())
        result = dict(model=self.index, pid=os.getpid(), tid=threading.get_native_id(),
                      device=str(next(self.model.parameters()).device), gpu_uuid=None,
                      initial=self.initial, final=hashlib.sha256(weights.tobytes()).hexdigest(),
                      parameters=params, parameter_bytes=4*params, optimizer_bytes=4*params,
                      steps=self.step_index, train_examples=self.step_index*self.batch,
                      initial_loss=self.loss_before, final_loss=after, epoch_losses=epoch_loss,
                      validation_loss=loss, validation_correct=correct, validation_examples=len(self.vy),
                      validation_accuracy=correct/len(self.vy), entry_ns=self.entry, ready_ns=self.ready,
                      train_start_ns=self.begin, train_end_ns=self.end, validated_ns=now())
        if self.cuda:
            result.update(gpu_uuid=str(torch.cuda.get_device_properties(0).uuid),
                          stream=self.stream.cuda_stream, event_ms=self.events[0].elapsed_time(self.events[1]),
                          process_allocator_peak=torch.cuda.max_memory_allocated(),
                          process_reserved_peak=torch.cuda.max_memory_reserved())
        (self.directory / f"model-{self.index}.json").write_text(json.dumps(result))
        return self.index
