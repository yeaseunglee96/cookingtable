"""Copy committed app source into the existing task-owned native build directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[4]
commit = subprocess.check_output(["git", "rev-parse", sys.argv[1] + "^{commit}"], cwd=root, text=True).strip()
target = Path("C:/a").resolve()
if not (target / "android/gradlew.bat").is_file():
    raise RuntimeError("Prepared task build directory required")
prefix = "apps/cooking_app/"
paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", commit, "--", prefix + "src", prefix + "package.json"], cwd=root, text=True).splitlines()
records = []
for source in paths:
    relative = source.removeprefix(prefix)
    destination = (target / relative).resolve()
    if not destination.is_relative_to(target):
        raise RuntimeError("Source path outside build directory")
    raw = subprocess.check_output(["git", "show", f"{commit}:{source}"], cwd=root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
    records.append({"path": relative, "sha256": hashlib.sha256(raw).hexdigest()})
manifest = {"source_commit": commit, "files": records,
    "generated_native_overrides": ["debug.keystore signing", "minify disabled in generated gradle properties", "CMAKE_OBJECT_PATH_MAX=240"],
    "dependency_change": "Existing build dependencies retained; verify package-lock compatibility separately"}
(target / "robotable-source-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_commit": commit, "files": len(records), "target": str(target)}))
