"""MNIST models used for every framework: a linear classifier and a one-hidden-layer MLP."""
import math

import torch
from torch import nn


def make_model(index: int, width: int) -> nn.Sequential:
    dims = [784, 10] if index == 0 else [784, width, 10]
    generator = torch.Generator(device="cpu").manual_seed(7100 + index)
    layers = []
    for a, b in zip(dims, dims[1:]):
        # Initialize from a private CPU generator regardless of thread scheduling.
        layer = nn.Linear(a, b, device="meta").to_empty(device="cpu")
        with torch.no_grad():
            for p in layer.parameters():
                p.uniform_(-1/math.sqrt(a), 1/math.sqrt(a), generator=generator)
        if layers:
            layers.append(nn.ReLU())
        layers.append(layer)
    return nn.Sequential(*layers)
