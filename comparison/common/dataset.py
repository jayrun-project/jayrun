"""Prepare the official MNIST IDX files, verifying the compressed source bytes."""
import argparse
import gzip
import hashlib
import shutil
import struct
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "train-images-idx3-ubyte": "440fcabf73cc546fa21475e81ea370265605f56be210a4024d2ca8f203523609",
    "train-labels-idx1-ubyte": "3552534a0a558bbed6aed32b30c495cca23d567ec52cac8be1a0730e8010255c",
    "t10k-images-idx3-ubyte": "8d422c7b0a1c1c79245a5bcf07fe86e33eeafee792b84584aec276f5a2dbc4e6",
    "t10k-labels-idx1-ubyte": "f7ae60f92e00ec6debd23a6088c31dbd2371eca3ffa0defaefb259924204aec6",
}


def prepare(destination, source=None):
    destination.mkdir(exist_ok=True, parents=True)
    for name, expected in FILES.items():
        archive = destination / (name + ".gz")
        if not archive.exists():
            if source:
                shutil.copyfile(source / archive.name, archive)
            else:
                url = "https://storage.googleapis.com/cvdf-datasets/mnist/" + archive.name
                with urllib.request.urlopen(url, timeout=90) as remote:
                    archive.write_bytes(remote.read())
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise ValueError(f"MNIST checksum mismatch: {archive}")
        with gzip.open(archive) as f:
            dims = 3 if "images" in name else 1
            if struct.unpack(">I", f.read(4))[0] != 2048 + dims:
                raise ValueError(f"invalid IDX header: {name}")
            shape = struct.unpack(">" + "I"*dims, f.read(4*dims))
            array = np.frombuffer(f.read(), dtype=np.uint8).reshape(shape)
        np.save(destination / name, array, allow_pickle=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    parser.add_argument("--destination", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    prepare(args.destination, args.source)
