"""Overlay the tested RewardApi class without changing unrelated deployed classes/dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument("base", type=Path)
parser.add_argument("classes", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--base-sha256", required=True)
args = parser.parse_args()
sha = lambda data: hashlib.sha256(data).hexdigest()
if sha(args.base.read_bytes()) != args.base_sha256:
    raise SystemExit("Deployed base changed; inspect and rebuild before proceeding")
entry = "BOOT-INF/classes/com/robotable/app/RewardApi.class"
replacement = (args.classes / "com/robotable/app/RewardApi.class").read_bytes()
if args.output.exists():
    raise SystemExit("Output already exists; preserve it and select a new output")
with zipfile.ZipFile(args.base) as old, zipfile.ZipFile(args.output, "w") as new:
    if entry not in old.namelist():
        raise SystemExit("Expected RewardApi entry is missing")
    for info in old.infolist():
        new.writestr(info, replacement if info.filename == entry else old.read(info))
with zipfile.ZipFile(args.base) as old, zipfile.ZipFile(args.output) as new:
    changed = [name for name in old.namelist() if old.read(name) != new.read(name)]
    if old.namelist() != new.namelist() or changed != [entry]:
        raise SystemExit("Unexpected artifact changes")
print(json.dumps({"base_sha256": args.base_sha256, "sha256": sha(args.output.read_bytes()),
                  "size": args.output.stat().st_size, "changed_entries": changed}))
