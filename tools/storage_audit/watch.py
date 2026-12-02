"""Incrementally update an existing report using native filesystem notifications.

Run on the host owning the repository. The web container receives only the report
through a read-only bind mount. No deletion or remote/provider operation exists.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import re
import shutil
import sys
import time

try:
    from . import scan as audit
except ImportError:
    import scan as audit


def now():
    return datetime.now(timezone.utc).isoformat()


def stat_signature(path):
    try:
        s = path.stat()
        return s.st_size, s.st_mtime_ns
    except OSError:
        return None


def summarize(data):
    files = data['files']
    sizes = {f['oid']: f['bytes'] for f in files}
    grouped = defaultdict(list)
    for f in files:
        grouped[f['oid']].append(f)
    duplicates = [{'oid': oid, 'bytes': rows[0]['bytes'], 'paths': [f['path'] for f in rows],
                   'extra_logical_bytes': (len(rows) - 1) * rows[0]['bytes']}
                  for oid, rows in grouped.items() if len(rows) > 1]
    duplicates.sort(key=lambda g: -g['extra_logical_bytes'])
    data['duplicates'] = duplicates
    summary = data['summary']
    summary.update(files=len(files), logical_bytes=sum(f['bytes'] for f in files),
                   unique_objects=len(sizes), unique_bytes=sum(sizes.values()),
                   working_bytes=sum(f['working_bytes'] for f in files),
                   hydrated_bytes=sum(f['working_bytes'] for f in files if f['state'] == 'hydrated'),
                   states=dict(Counter(f['state'] for f in files)),
                   duplicate_path_bytes=sum(g['extra_logical_bytes'] for g in duplicates))
    data['recommendations'] = audit.make_recommendations(files)


class IncrementalInventory:
    def __init__(self, root: Path, output: Path):
        self.root, self.output = root.resolve(), output.resolve()
        self.data = json.loads((self.output / 'data.json').read_text(encoding='utf-8'))
        if self.data.get('inventory_scope') != 'current index and working tree':
            raise ValueError('A complete scan.py report is required')
        self.files = {f['path']: f for f in self.data['files']}
        env = dict(line.split('=', 1) for line in audit.git(root, 'lfs', 'env').splitlines() if '=' in line)
        self.media = Path(env['LocalMediaDir']).resolve()
        self.gitdir = Path(audit.git(root, 'rev-parse', '--absolute-git-dir').strip()).resolve()
        self.index_signature = stat_signature(self.gitdir / 'index')
        self.cache = {}
        self.last_change = None
        self.revision = 0
        self.assets_dirty = False
        self.history_dirty = False

    def initialize(self):
        # One startup reconciliation closes the time while the watcher was off.
        # It does not enumerate Git/LFS history or read media content/hashes.
        self.refresh_index(force=True)
        if audit.git(self.root, 'rev-parse', 'HEAD').strip() != self.data['commit']:
            self.history_dirty = True
        for path in self.files:
            self.refresh_file(path)
        for directory, dirs, files in os.walk(self.media, followlinks=False):
            dirs[:] = [d for d in dirs if not (Path(directory) / d).is_symlink()]
            for name in files:
                if re.fullmatch('[0-9a-f]{64}', name):
                    self.refresh_cache(Path(directory) / name)
        self.data['assets_analysis'] = audit.read_archive_details(self.root, self.data.get('assets_analysis'))
        self.publish('startup-reconciliation')

    def refresh_file(self, relative):
        if relative not in self.files:
            return False
        file = self.files[relative]
        try:
            state, size = audit.working_state(audit.safe_working_path(self.root, relative), file['bytes'])
        except ValueError:
            state, size = 'outside-root', 0
        changed = (state, size) != (file['state'], file['working_bytes'])
        file.update(state=state, working_bytes=size)
        return changed

    def refresh_cache(self, path):
        try:
            relative = path.relative_to(self.media).as_posix()
        except ValueError:
            return False
        oid = path.name
        if not re.fullmatch('[0-9a-f]{64}', oid):
            return False
        old = self.cache.get(relative)
        try:
            size = path.stat().st_size if path.is_file() and not path.is_symlink() else None
        except FileNotFoundError:
            size = None
        if size is None:
            self.cache.pop(relative, None)
        else:
            self.cache[relative] = {'oid': oid, 'bytes': size}
        return old != self.cache.get(relative)

    def apply_paths(self, paths):
        changed = 0
        for source, is_directory in paths:
            path = Path(os.path.abspath(source))
            if path == self.output or self.output in path.parents:
                continue
            if path == self.media or self.media in path.parents:
                if is_directory or not re.fullmatch('[0-9a-f]{64}', path.name):
                    relative = path.relative_to(self.media).as_posix().rstrip('/')
                    # Directory removal invalidates only cached descendants.
                    affected = [p for p in self.cache if relative == '.' or p.startswith(relative + '/')]
                    for p in affected:
                        changed += self.refresh_cache(self.media / p)
                else:
                    changed += self.refresh_cache(path)
                continue
            if path == self.gitdir or self.gitdir in path.parents:
                relative = path.relative_to(self.gitdir).as_posix()
                if relative in {'index', 'HEAD', 'packed-refs'} or relative.startswith('refs/'):
                    self.history_dirty = True
                continue
            try:
                relative = path.relative_to(self.root).as_posix()
            except ValueError:
                continue
            # Windows can report a renamed/deleted directory as a file event
            # once its old path no longer exists. Infer descendants from the
            # existing inventory instead of relying on the OS event flag.
            if is_directory or relative not in self.files:
                for p in self.files:
                    if p.startswith(relative.rstrip('/') + '/'):
                        changed += self.refresh_file(p)
            else:
                changed += self.refresh_file(relative)
            if relative == 'research/asset_index.json' or relative.startswith('research/assets/'):
                self.assets_dirty = True
        return changed

    def refresh_index(self, force=False):
        signature = stat_signature(self.gitdir / 'index')
        if not force and signature == self.index_signature:
            return False
        # Only current index pointer blobs. No history enumeration or media reads.
        raw = audit.current_index_lfs(self.root)
        updated = {}
        for entry in raw:
            path = entry['name']
            existing = self.files.get(path)
            if existing and (existing['oid'], existing['bytes']) == (entry['oid'], entry['size']):
                updated[path] = existing
            else:
                updated[path] = {'path': path, 'oid': entry['oid'], 'bytes': int(entry['size']),
                                 'category': audit.classify(path), 'state': 'missing', 'working_bytes': 0}
        catalog_changed = {(p, f['oid'], f['bytes']) for p, f in self.files.items()} != {
            (p, f['oid'], f['bytes']) for p, f in updated.items()}
        self.files = updated
        for path, f in updated.items():
            if f['state'] == 'missing':
                self.refresh_file(path)
        self.data['files'] = list(updated.values())
        self.index_signature = stat_signature(self.gitdir / 'index')
        self.data['manifest'] = audit.read_manifest(self.root, self.data['files'])
        self.history_dirty = self.history_dirty or catalog_changed
        return True

    def publish(self, reason='filesystem-event'):
        self.data['files'] = list(self.files.values())
        summarize(self.data)
        current = {f['oid']: f['bytes'] for f in self.files.values()}
        cache = {entry['oid']: entry['bytes'] for entry in self.cache.values()}
        self.data['cache'].update(bytes=sum(cache.values()), objects=len(cache),
            current_bytes=sum(size for oid, size in cache.items() if oid in current),
            outside_current_bytes=sum(size for oid, size in cache.items() if oid not in current),
            outside_current_objects=len(set(cache) - set(current)),
            missing_current_objects=len(set(current) - set(cache)),
            size_mismatch_objects=sum(cache[oid] != size for oid, size in current.items() if oid in cache),
            not_in_scanned_refs_bytes=None)
        drive = shutil.disk_usage(self.root)
        self.data['disk'] = dict(total=drive.total, used=drive.used, free=drive.free)
        if self.history_dirty:
            self.data['history']['stale'] = True
            self.data['commit'] = audit.git(self.root, 'rev-parse', 'HEAD').strip()
            self.data['branch'] = audit.git(self.root, 'rev-parse', '--abbrev-ref', 'HEAD').strip()
            self.history_dirty = False
        if self.assets_dirty:
            self.data['assets_analysis'] = audit.read_archive_details(self.root, self.data.get('assets_analysis'))
            self.assets_dirty = False
        self.last_change = now()
        self.revision += 1
        self.data['updated_at'] = self.last_change
        self.data['tracked_changes_present'] = self.data.get('tracked_changes_present', False) or any(
            f['state'] in {'missing', 'size-mismatch'} for f in self.files.values())
        self.data['live_update'] = {'reason': reason, 'revision': self.revision,
                                   'mode': 'filesystem-events', 'full_history_rescanned': False}
        audit.write_report(self.data, self.output, copy_assets=False)
        self.heartbeat()

    def heartbeat(self, state='watching', error=None):
        audit.atomic_text(self.output / 'live.json', json.dumps({'state': state, 'heartbeat_at': now(),
            'last_change_at': self.last_change, 'mode': 'filesystem-events', 'error': error,
            'revision': self.revision}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=audit.HERE.parents[1])
    parser.add_argument('--output', type=Path, default=audit.HERE / 'output')
    args = parser.parse_args()
    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
    except ImportError:
        parser.error('Install tools/storage_audit/requirements.txt in the host watcher environment')
    root = Path(audit.git(args.repo, 'rev-parse', '--show-toplevel').strip()).resolve()
    output = args.output.resolve()
    # Hold an OS lock for the watcher lifetime; stale files do not retain locks.
    lock = (output / '.watch.lock').open('a+b')
    lock.seek(0)
    if lock.read(1) == b'':
        lock.write(b'0')
        lock.flush()
    lock.seek(0)
    try:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        parser.error('A watcher already owns this report directory')
    inventory = IncrementalInventory(root, output)
    events = queue.Queue()

    class Handler(FileSystemEventHandler):
        def on_any_event(self, event):
            if event.event_type not in {'created', 'modified', 'deleted', 'moved'}:
                return
            if event.is_directory and event.event_type == 'modified':
                return
            source = Path(os.path.abspath(event.src_path))
            if source == output or output in source.parents:
                return
            if '.venv' in source.parts or '__pycache__' in source.parts:
                return
            events.put((str(source), event.is_directory))
            destination = getattr(event, 'dest_path', '')
            if destination:
                events.put((destination, event.is_directory))

    observer = Observer()
    handler = Handler()
    observer.schedule(handler, str(root), recursive=True)
    if not inventory.media.is_relative_to(root):
        observer.schedule(handler, str(inventory.media), recursive=True)
    observer.start()
    try:
        inventory.initialize()
        print('Watching filesystem changes; existing inventory retained. No history rescan.', flush=True)
        heartbeat = time.monotonic()
        last_error = None
        while True:
            pending = set()
            try:
                pending.add(events.get(timeout=1))
                # Coalesce bursts without allowing a busy writer to starve updates.
                deadline = time.monotonic() + .75
                while time.monotonic() < deadline:
                    try:
                        pending.add(events.get(timeout=.1))
                    except queue.Empty:
                        break
            except queue.Empty:
                pass
            try:
                changed = inventory.apply_paths(pending)
                index_changed = inventory.refresh_index() if inventory.history_dirty else False
                if changed or index_changed or inventory.assets_dirty or inventory.history_dirty:
                    inventory.publish()
                    last_error = None
                if time.monotonic() - heartbeat >= 5:
                    inventory.heartbeat('error' if last_error else 'watching', last_error)
                    heartbeat = time.monotonic()
            except (OSError, RuntimeError, ValueError) as error:
                # Preserve the last report and indicate stale data; never discard errors silently.
                last_error = type(error).__name__
                inventory.heartbeat('error', last_error)
                for item in pending:
                    events.put(item)
                time.sleep(.2)
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        inventory.heartbeat('stopped')
        lock.close()


if __name__ == '__main__':
    main()
