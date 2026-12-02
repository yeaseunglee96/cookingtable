"""Fetch the five shared videos, prepare Docker PostgreSQL, and open the player."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
MEDIA = ','.join(v['repo_path'] for v in json.loads((ROOT / 'manifest.json').read_text(encoding='utf8'))['videos'])


def run(command):
    subprocess.run(command, cwd=REPO, check=True)


def prepare(skip_fetch=False):
    if sys.version_info < (3, 12):
        raise RuntimeError('Install Python 3.12 or later.')
    for command in ('docker', 'git', 'node'):
        if not shutil.which(command):
            raise RuntimeError(f'{command} is missing. See tools/manual_labeling/README.md.')
    import server
    def missing_assets():
        return [video['id'] for video in server.VIDEOS.values()
                if not (REPO / video['repo_path']).is_file()
                or server.video_digest(REPO / video['repo_path']) != video['sha256']]
    # Avoid rescanning a large Git history or contacting the network when all
    # five current assets are already present. Always verify their exact bytes.
    missing = missing_assets()
    if missing and not skip_fetch:
        run(['git', 'lfs', 'version'])
        run(['git', 'lfs', 'pull', '--include=' + MEDIA, '--exclude='])
        missing = missing_assets()
    if missing:
        raise RuntimeError(f"Missing/different video: {missing[0]}. Run git lfs pull --include={MEDIA}")
    run(['node', str(REPO / 'db/scripts/local-db.mjs'), 'up'])
    def admin(query):
        result = subprocess.run(server.COMPOSE + ['exec', '-T', 'db', 'psql', '-X', '-q', '-At',
                                '-v', 'ON_ERROR_STOP=1', '-U', 'robotable', '-d', 'postgres'],
                                input=query, encoding='utf8', capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError('Cannot prepare PostgreSQL. Start Docker Desktop in Linux-container mode.')
        return result.stdout.strip()
    database = server.DATABASE
    if admin(f"SELECT 1 FROM pg_database WHERE datname={server.literal(database)};") != '1':
        # Validated in server.py; create only a missing DB and never reset one.
        try:
            admin(f'CREATE DATABASE "{database}" OWNER robotable;')
        except RuntimeError:
            if admin(f"SELECT 1 FROM pg_database WHERE datname={server.literal(database)};") != '1':
                raise
    server.initialize()
    from checkpoint import restore_checkpoint
    try:
        data = restore_checkpoint()
    except Exception as error:
        raise RuntimeError('Shared checkpoint conflicts with local DB history. Export local history first; '
                           'resolve the differing revisions before importing. Nothing was overwritten.') from error
    print(f"Ready: five 1080p videos, {len(data['annotation_revisions'])} shared revisions, DB {database}.", flush=True)


def open_player(port, no_open):
    import server
    url = f'http://127.0.0.1:{port}/'
    def health():
        with urllib.request.urlopen(url + 'api/health', timeout=3) as response:
            data = json.load(response)
        if (not data.get('connected') or data.get('collection_id') != server.MANIFEST['collection_id']
                or Path(data.get('repository', '')).resolve() != REPO
                or data.get('database') != server.DATABASE):
            raise RuntimeError(f'Port {port} belongs to another player/service. Use --port with a free port.')
        return data
    try:
        health()
    except (OSError, urllib.error.URLError):
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        with (ROOT / 'server.log').open('ab') as stdout, (ROOT / 'server-error.log').open('ab') as stderr:
            process = subprocess.Popen([sys.executable, str(ROOT / 'server.py'), '--port', str(port)],
                                       cwd=ROOT, stdout=stdout, stderr=stderr,
                                       creationflags=flags, start_new_session=os.name != 'nt')
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('Player failed to start. See tools/manual_labeling/server-error.log.')
            try:
                health()
                break
            except (OSError, urllib.error.URLError):
                time.sleep(.5)
        else:
            process.terminate()
            raise RuntimeError('Player did not become ready in 60 seconds.')
    print('Labeling: ' + url, flush=True)
    if not no_open:
        webbrowser.open(url)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true', help='Prepare assets/DB without starting the player')
    parser.add_argument('--no-open', action='store_true', help='Start the server without opening a browser')
    parser.add_argument('--skip-fetch', action='store_true', help='Use already hydrated and hash-verified LFS videos')
    parser.add_argument('--port', type=int, default=18766)
    args = parser.parse_args()
    try:
        if not 1 <= args.port <= 65535:
            raise ValueError('Port must be between 1 and 65535.')
        prepare(args.skip_fetch)
        if not args.prepare_only:
            open_player(args.port, args.no_open)
    except Exception as error:
        print(f'Startup failed: {error}', file=sys.stderr)
        raise SystemExit(1)
