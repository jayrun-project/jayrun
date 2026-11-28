"""Bundle raw cells for publication or read them directly from a fresh run."""
import argparse
from contextlib import contextmanager
import hashlib
from pathlib import Path, PurePosixPath
import zipfile


@contextmanager
def records(campaign):
    archive = campaign / "raw.zip"
    if archive.is_file():
        with zipfile.ZipFile(archive) as z:
            yield zipfile.Path(z)
    else:
        yield campaign


def bundle(campaign):
    dest = campaign / "raw.zip"
    cells = sorted(p.parent for p in campaign.glob("*/result.json"))
    if not cells:
        raise ValueError("no individual raw records")
    temporary = dest.with_suffix(".partial")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for folder in cells:
            for p in sorted(folder.iterdir()):
                if p.is_file():
                    z.write(p, str(p.relative_to(campaign)))
    with zipfile.ZipFile(temporary) as z:
        for f in z.namelist():
            if hashlib.sha256(z.read(f)).digest() != hashlib.sha256((campaign / f).read_bytes()).digest():
                raise ValueError(f"archive mismatch for {f}")
    temporary.replace(dest)
    print(f"{dest}: {len(cells)} raw cells verified")


def unpack(campaign, dest):
    if dest.exists():
        raise ValueError("choose a new extraction directory")
    with zipfile.ZipFile(campaign / "raw.zip") as z:
        for name in z.namelist():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("unexpected archive path")
        z.extractall(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign", type=Path)
    p.add_argument("--unpack", type=Path)
    args = p.parse_args()
    if args.unpack:
        unpack(args.campaign, args.unpack)
    else:
        bundle(args.campaign)
