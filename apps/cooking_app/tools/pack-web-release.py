"""Pack an Expo web export without silently dropping Windows long-path assets.

Run: python tools/pack-web-release.py dist web.tar
Only publishes a new archive after every exported file's bytes round-trip.
"""
import argparse
import hashlib
import os
from pathlib import Path
import tarfile


def long_path(path):
    absolute = str(Path(path).resolve())
    if os.name != "nt" or absolute.startswith("\\\\?\\"):
        return Path(absolute)
    return Path("\\\\?\\UNC\\" + absolute[2:] if absolute.startswith("\\\\") else "\\\\?\\" + absolute)


def pack(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if target.is_relative_to(source) or long_path(target).exists():
        raise ValueError("Choose a new archive path outside the export")
    root = long_path(source)
    if not (root / "index.html").is_file():
        raise ValueError("Expo export index.html is missing")
    files = {}
    def walk_error(error):
        raise error
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
        parent = Path(directory)
        for name in dirs + names:
            if (parent / name).is_symlink():
                raise ValueError("Export must contain actual files, not symbolic links")
        for name in names:
            file = parent / name
            files[file.relative_to(root).as_posix()] = (file, hashlib.sha256(file.read_bytes()).hexdigest())
    staging = long_path(str(target) + ".partial")
    with tarfile.open(staging, "x") as archive:
        for name, (file, _) in sorted(files.items()):
            archive.add(file, arcname=name, recursive=False)
    with tarfile.open(staging, "r") as archive:
        members = archive.getmembers()
        if len(members) != len(files) or {m.name for m in members} != set(files):
            raise ValueError("Archive lost an exported file")
        for member in members:
            if not member.isfile() or hashlib.sha256(archive.extractfile(member).read()).hexdigest() != files[member.name][1]:
                raise ValueError("Archive bytes differ: " + member.name)
    os.replace(staging, long_path(target))
    return {"files": len(files), "sha256": hashlib.sha256(long_path(target).read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    import json
    print(json.dumps(pack(args.source, args.target)))
