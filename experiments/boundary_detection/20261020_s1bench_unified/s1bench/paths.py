"""Shared locations: the Robotable checkout, the feature cache and the Dataset repository."""
from __future__ import annotations

import os
from pathlib import Path

S1_METHODS = Path(__file__).resolve().parents[1]
ROBOTABLE = S1_METHODS.parent
CACHE = Path(os.environ.get("S1_CACHE_DIR", S1_METHODS / "cache"))


def default_dataset_repo() -> Path:
    """S1_DATASET_REPO, else the first parent holding Dataset/manifest.csv, else the usual checkout."""
    env = os.environ.get("S1_DATASET_REPO")
    if env:
        return Path(env)
    for parent in S1_METHODS.parents:
        if (parent / "Dataset" / "manifest.csv").exists():
            return parent
    return Path(r"C:\Users\SSAFY\projects\S15P31E109")
