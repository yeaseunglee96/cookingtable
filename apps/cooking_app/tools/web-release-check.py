"""Check an Expo web export before and after it goes to /var/www/cooking_app (S15P31E109-863).

S15P31E109-827: a release once lost 29 fonts and images because long Windows paths were skipped while packing.
This tool makes that kind of loss visible before anything is uploaded:

  python tools/web-release-check.py manifest dist > new.json
      every file of the export with its size and SHA-256 (read with Windows long paths, nothing skipped)
  python tools/web-release-check.py refs dist
      every /app/... file that index.html and the JS bundles point to must exist in the export,
      and no file may be a Git LFS pointer instead of the real picture/font/video
  python tools/web-release-check.py compare live.json new.json
      what an overlay upload (files are added or replaced, never deleted) does to the live folder:
      added, replaced (same path, new bytes) and kept-but-no-longer-used files. Exit 1 if a file under _expo/
      or assets/ would change its bytes under the same name (those names carry a content hash and are cached for a year).

live.json comes from the server: `find /var/www/cooking_app -type f -exec sha256sum {} +` turned into the same format
with `manifest-from-sha256sum`. Nothing here uploads, deletes or restarts anything.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

LFS = b"version https://git-lfs.github.com/spec/"
REF = re.compile(r"""["'(=](/app/(?:_expo|assets)/[^"'()\s?#]+)""")


def long_path(path):
    absolute = str(Path(path).resolve())
    if os.name != "nt" or absolute.startswith("\\\\?\\"):
        return Path(absolute)
    return Path("\\\\?\\" + absolute)


def walk(root):
    root = long_path(root)
    def fail(error):
        raise error
    for directory, _, names in os.walk(root, onerror=fail):
        for name in names:
            file = Path(directory) / name
            yield file.relative_to(root).as_posix(), file


def manifest(root):
    out = {}
    for rel, file in walk(root):
        data = file.read_bytes()
        out[rel] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return dict(sorted(out.items()))


def refs(root):
    files = {rel: file for rel, file in walk(root)}
    missing, pointers, seen = [], [], set()
    for rel, file in files.items():
        data = file.read_bytes()
        if data.startswith(LFS):
            pointers.append(rel)
        if rel == "index.html" or rel.endswith((".js", ".css", ".html")):
            for ref in REF.findall(data.decode("utf8", "replace")):
                path = ref[len("/app/"):]
                seen.add(path)
                if path not in files:
                    missing.append({"in": rel, "ref": ref})
    index = (long_path(root) / "index.html").read_text("utf8")
    entry = re.findall(r'src="/app/(_expo/[^"]+)"', index)
    return {"files": len(files), "referenced": len(seen), "index_scripts": entry,
            "missing": missing, "lfs_pointers": pointers, "ok": not missing and not pointers and bool(entry)}


def compare(live, new):
    added = sorted(set(new) - set(live))
    replaced = sorted(p for p in set(new) & set(live) if new[p]["sha256"] != live[p]["sha256"])
    unchanged = sorted(p for p in set(new) & set(live) if new[p]["sha256"] == live[p]["sha256"])
    kept_unused = sorted(set(live) - set(new))
    hashed_changed = [p for p in replaced if p.startswith(("_expo/", "assets/"))]
    return {"live_files": len(live), "new_files": len(new), "added": added, "replaced": replaced,
            "unchanged": len(unchanged), "kept_not_in_new_export": kept_unused,
            "removed_by_overlay": [], "hashed_name_bytes_changed": hashed_changed, "ok": not hashed_changed}


def from_sha256sum(text, prefix):
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, path = line.split(None, 1)
        path = path.lstrip("*")
        if path.startswith(prefix):
            path = path[len(prefix):].lstrip("/")
        out[path] = {"sha256": digest}
    return dict(sorted(out.items()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("manifest").add_argument("root")
    sub.add_parser("refs").add_argument("root")
    c = sub.add_parser("compare"); c.add_argument("live"); c.add_argument("new")
    s = sub.add_parser("manifest-from-sha256sum"); s.add_argument("file"); s.add_argument("--prefix", default="/var/www/cooking_app/")
    a = p.parse_args()
    if a.cmd == "manifest":
        result = manifest(a.root)
    elif a.cmd == "refs":
        result = refs(a.root)
    elif a.cmd == "compare":
        result = compare(json.loads(Path(a.live).read_text("utf8")), json.loads(Path(a.new).read_text("utf8")))
    else:
        result = from_sha256sum(Path(a.file).read_text("utf8"), a.prefix)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=1)
    print()
    sys.exit(0 if result.get("ok", True) else 1)
