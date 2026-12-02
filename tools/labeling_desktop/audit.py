"""Durable preprocessing receipts, independent of the three-column label CSV."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import uuid


def now():
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, directory, sha, filename=None):
        self.sha = sha
        self.path = Path(directory) / (filename or sha + '.jsonl')
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind, payload, run_id=None):
        event = dict(tool='robotable-preprocessing-audit', format_version=1,
                     event_id=str(uuid.uuid4()), run_id=run_id or str(uuid.uuid4()),
                     sha256=self.sha, occurred_at=now(), event_type=kind, payload=payload)
        # Persist before sending the request. A crash leaves an explicitly unknown attempt.
        with self.path.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n')
            stream.flush(); os.fsync(stream.fileno())
        return event

    def export(self, file):
        if not self.path.exists(): return
        file = Path(file); temporary = file.with_suffix(file.suffix + '.tmp')
        temporary.write_bytes(self.path.read_bytes()); os.replace(temporary, file)


def fingerprint(data):
    if isinstance(data, str): data = data.encode('utf-8')
    return hashlib.sha256(data).hexdigest()
