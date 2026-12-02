"""Reuse the reviewed existing-console controller for the separately bound TRAIN run."""
import hashlib
import json
import os
from pathlib import Path
import sys

from prepare_context import OLD, ROOT, WS


def main():
    pins = json.loads((ROOT.parent.parent / 'controller-dependencies.json').read_text(encoding='utf-8'))
    for filename, expected in pins.items():
        assert hashlib.sha256((OLD / filename).read_bytes()).hexdigest() == expected, filename
    sys.path.insert(0, str(OLD))
    import context_driver as context
    context.ROOT = ROOT
    import continue_labeling as controller
    controller.ROOT = ROOT
    controller.WORKSPACE = WS
    controller.REPO = WS / 'S15P31E109'
    # Additional session-level guard across new research runs; never remove a live owner's lock.
    guard = ROOT.parent / 'existing-agy-session.lock'
    fd = os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump({'pid':os.getpid(),'session_id':context.SESSION,'run_id':ROOT.name}, f)
        controller.run()
    finally:
        guard.unlink()


if __name__ == '__main__':
    main()
