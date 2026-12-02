"""Copy app sources; exclude generated Android output only at the app root."""
import argparse
import importlib.util
from pathlib import Path
import shutil

def prepare(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if target.exists() or target.is_relative_to(source):
        raise ValueError("Select a new destination outside the source tree")
    spec = importlib.util.spec_from_file_location("release_guard", Path(__file__).with_name("verify-native-release.py"))
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    guard.check_source(source)
    def root_only(path, names):
        return set(names) & {"android", "node_modules", ".expo", "dist", "dist-native"} if Path(path).resolve() == source else set()
    shutil.copytree(source, target, ignore=root_only)
    guard.check_source(target)
    return target

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        print(prepare(args.source, args.target))
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + "\n")
