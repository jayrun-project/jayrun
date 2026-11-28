"""Verify both fresh fits from scalar measurements and in-memory parameter digests."""
import json
import math
from pathlib import Path


def verify_pair(folder: Path, cfg: dict, gpu_uuid: str | None, reference: list[dict] | None) -> list[dict]:
    models = [json.loads((folder / f"model-{i}.json").read_text()) for i in range(2)]
    return verify_models(models, cfg, gpu_uuid, reference)


def verify_models(models: list[dict], cfg: dict, gpu_uuid: str | None,
                  reference: list[dict] | None) -> list[dict]:
    if len(models) != 2:
        raise ValueError("a fit pair must contain exactly two models")
    expected_uuid = str(gpu_uuid).lower().removeprefix("gpu-")
    for index, model in enumerate(models):
        size = 7850 if index == 0 else 795 * cfg["width"] + 10
        checks = {
            "model identity": model["model"] == index and model["parameters"] == size,
            "training steps": model["steps"] == cfg["steps"],
            "examples visited": model["train_examples"] == cfg["samples"] * cfg["epochs"],
            "learning": model["final_loss"] < model["initial_loss"] and model["initial"] != model["final"],
            "validation": model["validation_examples"] == cfg["validation"] and math.isfinite(model["validation_loss"]),
            "device": model["device"].split(":")[0] == cfg["device"]
                and str(model["gpu_uuid"]).lower().removeprefix("gpu-") == expected_uuid,
        }
        if reference is not None:
            ref = reference[index]
            checks.update({
                "initial weights": model["initial"] == ref["initial"],
                "final weights": model["final"] == ref["final"],
                "predictions": model["validation_correct"] == ref["validation_correct"],
                "validation loss": math.isclose(model["validation_loss"], ref["validation_loss"],
                                                rel_tol=1e-5, abs_tol=1e-6),
            })
        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            raise ValueError(f"model {index} failed checks: {', '.join(failed)}")
    overlap = min(m["train_end_ns"] for m in models) - max(m["train_start_ns"] for m in models)
    if (overlap > 0) != (cfg["mode"] == "concurrent"):
        raise ValueError(f"unexpected training intervals for {cfg['mode']} execution")
    return models
