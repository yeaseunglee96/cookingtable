"""Experiment entry point (team folder convention); delegates to the s1bench CLI.

    python run.py evaluate --out runs/20261019_unified --tolerances 0.5,1,3,5
    python run.py list

See README.md for which commands need the Robotable checkout (feature extraction).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from s1bench.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
