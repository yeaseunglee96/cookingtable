"""Fixed budget TRAIN fitting, validation-only selection, CPU checkpoint replay.

Run evaluate.py separately only after selection.json has been durably written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import shutil
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

from model import (MASK_VERSION, TemporalBoundaryModel, atomic_json, fit_normalization,
                   interval_mask, load_features, mode_mask, restore_checkpoint, sha256, tensor_inputs)
from evaluate import baseline_raw, select_threshold

SEEDS = (104, 205)
MODES = ("difference", "embedding", "fusion")


def read_dataset(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if data["schema"] != "modular-ai50-v1" or data["reference_status"] != "unreviewed_ai_only":
        raise ValueError("unsupported dataset")
    if data["dataset_commit"] != "c19dd00720751f2aae3b950cce6f8ad67b04e1dd":
        raise ValueError("dataset commit changed")
    videos = data["videos"]
    originals, groups = {}, {}
    for v in videos:
        for mapping, key in ((originals, "original_sha256"), (groups, "source_group")):
            old = mapping.setdefault(v[key], v["split"])
            if old != v["split"]:
                raise ValueError("source/group leakage")
        if v["split"] not in ("train", "validation", "test"):
            raise ValueError("invalid split")
    if len({v["id"] for v in videos}) != len(videos):
        raise ValueError("duplicate clip")
    if len(originals) != 50 or len(groups) != 6:
        raise ValueError("frozen 50 originals / 6 groups required")
    if {s: sum(x == s for x in originals.values()) for s in ("train", "validation", "test")} != {"train": 30, "validation": 16, "test": 4}:
        raise ValueError("split counts changed")
    return data


def load_partition(root, dataset, split):
    return [(meta, load_features(root, meta)) for meta in dataset["videos"] if meta["split"] == split]


def loss_sampling_pool(items):
    """Empty masks supply no loss; preserve dataset/stats, exclude only from SGD draws."""
    eligible, excluded, counts = [], [], {}
    for meta, arrays in items:
        n = {mode: int(mode_mask(arrays, mode).sum()) for mode in MODES}
        counts[meta["id"]] = n
        if not all(n.values()):
            excluded.append({"id": meta["id"], "reason": "not in common nonempty-loss pool",
                             "empty_modes": [mode for mode, count in n.items() if count == 0]})
        else:
            eligible.append((meta, arrays))
    if not eligible:
        raise ValueError("no nonempty TRAIN loss clips")
    return eligible, {"eligible_clip_ids": [m["id"] for m, _ in eligible],
        "frozen_train_clip_count": len(items), "eligible_clip_count": len(eligible),
        "eligible_sample_counts": {mode: sum(counts[m["id"]][mode] for m, _ in eligible) for mode in MODES},
        "eligible_original_count": len({m["original_sha256"] for m, _ in eligible}),
        "excluded_from_sgd_only": excluded, "supervised_samples_per_clip": counts,
        "normalization_pool": "all frozen TRAIN clips, valid observed feature samples"}


def validate_ready(root, dataset_path, dataset):
    ready = root / "data" / "READY.json"
    if not ready.exists():
        raise FileNotFoundError("Worker1 complete data/READY.json is required")
    readiness = json.loads(ready.read_text(encoding="utf-8"))
    if readiness["schema"] != "modular-ai50-ready-v1" or readiness["dataset_sha256"] != sha256(dataset_path):
        raise ValueError("readiness marker does not match complete dataset")
    for key, path in (("feature_manifest_sha256", root / "features/manifest.json"),
                      ("extractor_config_sha256", root / "features/extractor.json")):
        if readiness[key] != sha256(path) or dataset[key] != sha256(path):
            raise ValueError(f"readiness fingerprint mismatch: {key}")
    manifest = json.loads((root / "features/manifest.json").read_text(encoding="utf-8"))
    cfg = json.loads((root / "features/extractor.json").read_text(encoding="utf-8"))
    if manifest["status"] != "READY" or manifest["clips"] != len(dataset["videos"]) or dataset["preparation_status"] != "READY":
        raise ValueError("features not complete")
    if cfg["code_sha256"] != sha256(root / "extract_features.py") or cfg["prepare_code_sha256"] != sha256(root / "prepare_data.py"):
        raise ValueError("extractor code changed after feature extraction")
    selection = json.loads((root / "coordination/input_selection.json").read_text(encoding="utf-8"))
    expected = {(clip, s["original_sha256"], s["source_group"], s["split"], s["source_identity"])
                for s in selection["sources"] for clip in s["clips"]}
    actual = {(m["id"], m["original_sha256"], m["source_group"], m["split"], m["source_identity"]) for m in dataset["videos"]}
    if actual != expected:
        raise ValueError("dataset differs from frozen independent source selection")
    for m in dataset["videos"]:
        digest = sha256(root / m["feature_path"])
        receipt = json.loads((root / m["feature_path"]).with_suffix(".json").read_text(encoding="utf-8"))
        fp = hashlib.sha256(json.dumps(receipt["fingerprint_inputs"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if receipt["fingerprint_inputs"]["extractor"] != cfg or receipt["fingerprint_inputs"]["media_sha256"] != m["id"]:
            raise ValueError("feature extractor/media fingerprint mismatch")
        entry = manifest["feature_manifest"][m["id"]]
        if (fp != receipt["fingerprint"] or fp != m["feature_fingerprint"] or fp != entry["fingerprint"]
                or digest != receipt["npz_sha256"] or digest != m["feature_sha256"] or digest != entry["npz_sha256"]
                or receipt["samples"] != entry["samples"] or receipt["samples"] != m["sample_count"]):
            raise ValueError("stale/mismatched feature cache")
        with np.load(root / m["feature_path"], allow_pickle=False) as z:
            if str(z["fingerprint"].item()) != fp:
                raise ValueError("NPZ fingerprint mismatch")
    return ready


def predict_ensemble(paths, items, device, replay=True):
    scores = {m["id"]: [] for m, _ in items}
    replay_errors = []
    started = time.perf_counter()
    for path in paths:
        model, ckpt = restore_checkpoint(path, device)
        cpu_model = None
        if replay:
            cpu_model, _ = restore_checkpoint(path, "cpu")
        with torch.inference_mode():
            for meta, arrays in items:
                inputs = tensor_inputs(arrays, ckpt["normalization"], device)
                result = torch.sigmoid(model(inputs)).cpu().numpy()
                scores[meta["id"]].append(result)
                if cpu_model is not None:
                    cpu = torch.sigmoid(cpu_model(tensor_inputs(arrays, ckpt["normalization"], "cpu"))).numpy()
                    replay_errors.append(float(np.max(np.abs(cpu - result))))
    error = max(replay_errors, default=0.)
    if error > 1e-5:
        raise AssertionError(f"CPU checkpoint replay error {error} exceeds 1e-5")
    return {k: np.mean(v, axis=0) for k, v in scores.items()}, {
        "inference_and_replay_s": time.perf_counter() - started,
        "cpu_replay_max_abs_error": error if replay else None, "cpu_replay_tolerance": 1e-5}


def fit_one(items, normalization, mode, seed, updates, device, path, fingerprints):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    dimensions = {k: items[0][1][k].shape[1] for k in ("difference", "embedding")}
    config = {"dimensions": dimensions, "mode": mode, "width": 32, "kernel": 3, "dilations": [1, 2, 4]}
    model = TemporalBoundaryModel(**config).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    # Same deterministic clip schedule for every branch/seed; no validation feedback.
    schedule = np.random.default_rng(seed).integers(0, len(items), size=updates)
    prepared = []
    for meta, a in items:
        mask = mode_mask(a, mode)
        if not mask.any():
            raise ValueError(f"no usable training targets {meta['id']} / {mode}")
        prepared.append((tensor_inputs(a, normalization, device),
                         torch.tensor(a["targets"], device=device), torch.tensor(mask, device=device)))
    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
    started = time.perf_counter()
    losses = []
    model.train()
    for index in schedule:
        inputs, target, mask = prepared[int(index)]
        optimizer.zero_grad(set_to_none=True)
        loss = F.binary_cross_entropy_with_logits(model(inputs)[mask], target[mask])
        if not torch.isfinite(loss):
            raise ValueError("nonfinite training loss")
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach().cpu()))
    if device.startswith("cuda"):
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    checkpoint = {"config": config, "normalization": normalization, "weights": model.cpu().state_dict(),
                  "optimizer": optimizer.state_dict(), "updates": updates, "seed": seed,
                  "optimizer_config": {"name": "Adam", "lr": 1e-3}, "fingerprints": fingerprints,
                  "mask_version": MASK_VERSION, "target": "triangular radius1.0s fractional",
                  "reference_status": "unreviewed_ai_only", "clip_schedule": schedule.tolist(),
                  "training_clip_ids": [meta["id"] for meta, _ in items],
                  "runtime": {"training_s": elapsed, "cuda_peak_allocated_bytes": torch.cuda.max_memory_allocated() if device.startswith("cuda") else None},
                  "versions": {"torch": torch.__version__, "numpy": np.__version__, "python": sys.version}}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    torch.save(checkpoint, temp)
    temp.replace(path)
    atomic_json(path.with_suffix(".json"), {"mode": mode, "seed": seed, "updates": updates,
        "losses": losses, "runtime": checkpoint["runtime"], "checkpoint_sha256": sha256(path)})
    del model, optimizer, prepared
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return checkpoint["runtime"]


def run(dataset_path, run_path, device):
    if run_path.exists():
        raise FileExistsError("new run directory required; never overwrite previous evidence")
    dataset = read_dataset(dataset_path)
    root = dataset_path.parent.parent
    # Verify complete marker + every cache/provenance fingerprint, never length alone.
    ready = validate_ready(root, dataset_path, dataset)
    train = load_partition(root, dataset, "train")
    validation = load_partition(root, dataset, "validation")
    normalization = fit_normalization(train)
    loss_train, loss_pool = loss_sampling_pool(train)
    fingerprints = {"dataset_sha256": sha256(dataset_path), "readiness_sha256": sha256(ready),
        "code_sha256": {name: sha256(Path(__file__).parent / name) for name in ("model.py", "train.py", "evaluate.py")},
        "features_sha256": {m["id"]: sha256(root / m["feature_path"]) for m in dataset["videos"]},
        "split_sha256": hashlib.sha256(json.dumps([(m["id"], m["original_sha256"], m["source_group"], m["split"]) for m in dataset["videos"]], sort_keys=True).encode()).hexdigest()}
    run_path.mkdir(parents=True)
    snapshot = run_path / "snapshot"
    snapshot.mkdir()
    for name in ("model.py", "train.py", "evaluate.py", "PROTOCOL.md", "prepare_data.py", "extract_features.py"):
        shutil.copyfile(root / name, snapshot / name)
    for relative in ("data/dataset.json", "data/READY.json", "features/manifest.json", "features/extractor.json", "coordination/input_selection.json"):
        shutil.copyfile(root / relative, snapshot / (relative.replace("/", "__")))
    fingerprints["protocol_sha256"] = sha256(root / "PROTOCOL.md")
    atomic_json(run_path / "preregistered.json", {"updates": 400, "seeds": SEEDS, "modes": MODES,
        "optimizer": "Adam lr0.001", "sampling": "one full train clip per update, seeded uniform clip selection",
        "architecture": "branch adapters16 -> concat ->32; residual noncausal conv kernel3 dilations1,2,4",
        "normalization": normalization, "fingerprints": fingerprints, "device": device,
        "loss_sampling_pool": loss_pool,
        "test_metrics_read": False, "selection": "validation micro F1@1s, lower FP, higher threshold"})
    result = {"dataset_path": str(dataset_path.resolve()), "dataset_sha256": sha256(dataset_path),
              "code_sha256": fingerprints["code_sha256"], "protocol_sha256": fingerprints["protocol_sha256"],
              "test_feature_sha256": {m["id"]: fingerprints["features_sha256"][m["id"]] for m in dataset["videos"] if m["split"] == "test"},
              "models": {}, "baselines": {}}
    validation_reports = {}
    for mode in MODES:
        paths = []
        for seed in SEEDS:
            path = run_path / mode / f"seed{seed}" / "checkpoint.pt"
            runtime = fit_one(loss_train, normalization, mode, seed, 400, device, path, fingerprints)
            paths.append(path)
            print(f"fitted {mode} seed{seed}: {runtime}", flush=True)
        scores, replay = predict_ensemble(paths, validation, device)
        best, sweep = select_threshold(validation, scores, mode)
        result["models"][mode] = {"threshold": best["threshold"], "checkpoints": [str(p.relative_to(run_path)) for p in paths],
                                  "checkpoint_sha256": [sha256(p) for p in paths], **replay}
        validation_reports[mode] = {"best": best, "sweep": sweep, **replay}
        np.savez_compressed(run_path / mode / "validation_scores.npz", **scores)
        print(f"validation {mode}: threshold={best['threshold']} metrics={best['micro']}", flush=True)
    for name in ("diff_peak", "embedding_change_peak"):
        train_values = []
        for _, a in train:
            raw, valid, *_ = baseline_raw(a, name)
            train_values.append(raw[valid])
        observed = np.concatenate(train_values)
        lo, hi = float(observed.min()), float(observed.max())
        items, scores = [], {}
        for meta, a in validation:
            raw, valid, *support = baseline_raw(a, name)
            b = dict(a)
            b["difference_valid"] = valid
            if support:
                b["supervision_valid"] = interval_mask(support[0], meta)
            items.append((meta, b))
            scores[meta["id"]] = np.clip((raw - lo) / max(hi - lo, 1e-12), 0, 1)
        best, sweep = select_threshold(items, scores, "difference")
        result["baselines"][name] = {"min": lo, "max": hi, "threshold": best["threshold"],
                                      "scale": "TRAIN min/max; scores not calibrated probabilities"}
        validation_reports[name] = {"best": best, "sweep": sweep}
    result["selected_model"] = max(MODES, key=lambda mode: (
        validation_reports[mode]["best"]["micro"]["1"]["f1"],
        -validation_reports[mode]["best"]["micro"]["1"]["fp"],
        result["models"][mode]["threshold"]))
    atomic_json(run_path / "validation_results.json", validation_reports)
    atomic_json(run_path / "selection.json", result)
    print(f"SELECTION FROZEN: {run_path / 'selection.json'} sha256={sha256(run_path / 'selection.json')}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if args.device.startswith("cuda"):
        import os
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable; refusing silent CPU fallback")
    run(args.dataset.resolve(), args.run.resolve(), args.device)
