"""Read-only, loopback live coordination dashboard. Python standard library only."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESEARCH = ROOT / 'experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume'
SPRING = ROOT / 'docs/handoffs/20261026_S15P31E109-194_spring_db_contracts'
STRATEGY = ROOT / 'docs/handoffs/20261026_S15P31E109-198_coordination_v2'
DOCS = {'spring': SPRING / 'body.html', 'strategy': STRATEGY / 'body.html',
        'research': RESEARCH / 'method_report.html', 'launch': SPRING / 'launch_minimum.html'}
ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css'),
          '/font.woff2': ('PretendardVariable.woff2', 'font/woff2')}
RUN_FILES = ('completion.json', 'failure.json', 'progress.json', 'process_receipt.json',
             'external_failure_receipt.json', 'protocol.json', 'training_protocol.json', 'cuda_replay.json')


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def read_bytes_bounded(path, limit=8_000_000):
    """Read once and close before parsing; concurrent Windows replace may still fail."""
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('source exceeds size limit')
    return raw


def read_json(path, default=None):
    """A partial atomic-writer transition must not become fabricated success."""
    try:
        return json.loads(read_bytes_bounded(path).decode('utf-8-sig'))
    except (OSError, ValueError) as exc:
        return default if default is not None else {'read_error': str(exc), 'available': False}


def stamp(path):
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


def role_status(path, role):
    data = read_json(path)
    return {'role': role, 'data': data, 'file_modified_at': stamp(path),
            'source': str(path.relative_to(ROOT)).replace('\\', '/')}


def research_sources():
    config = read_json(HERE / 'sources.json', {})
    sources = []
    for entry in config.get('research', []):
        candidate = ROOT / str(entry.get('path', ''))
        allowed = (ROOT / 'experiments/boundary_detection').resolve()
        if not re.fullmatch(r'[A-Za-z0-9_-]+', str(entry.get('id', ''))):
            continue
        if not candidate.resolve().is_relative_to(allowed) or candidate.is_symlink():
            continue
        sources.append({**entry, 'root': candidate})
    if not sources:
        sources = [{'id': 'reviewed', 'root': RESEARCH, 'label': '검수 개발16 / 원본8',
                    'task': 'S15P31E109-193', 'active': True}]
    return sources


def collect_runs(root=None):
    results = []
    runs = (root or RESEARCH) / 'runs'
    if not runs.is_dir():
        return results
    for folder in runs.iterdir():
        if not folder.is_dir() or folder.is_symlink() or not re.fullmatch(r'[\w.-]+', folder.name):
            continue
        completion = read_json(folder / 'completion.json', {})
        failure = read_json(folder / 'failure.json', {})
        progress = read_json(folder / 'progress.json', {})
        receipt = read_json(folder / 'process_receipt.json', {})
        external_failure = read_json(folder / 'external_failure_receipt.json', {})
        candidates = [folder / f for f in RUN_FILES if (folder / f).is_file()]
        updated = max((stamp(p) for p in candidates), default=None)
        # Completion/failure take precedence over an old progress file.
        status = completion.get('status') or failure.get('status')
        if not status and failure:
            status = 'FAILED'
        if not status and external_failure.get('exit_code') not in (None, 0):
            status = 'FAILED'
        status = status or progress.get('status') or 'UNKNOWN'
        results.append({'id': folder.name, 'status': status,
                        'phase': completion.get('phase') or progress.get('phase'),
                        'updated_at': updated, 'event_at': completion.get('at') or failure.get('at'),
                        'progress': progress, 'failure_stage': failure.get('stage') or external_failure.get('stage'),
                        'posthoc_failure_receipt': bool(external_failure),
                        'promotion_allowed': completion.get('promotion_allowed'),
                        'research_complete': completion.get('research_complete'),
                        'process_exit': receipt.get('exit_code', receipt.get('returncode')),
                        'evidence': [p.name for p in candidates]})
    return sorted(results, key=lambda x: x['updated_at'] or '', reverse=True)


def metrics(root=None):
    root = root or RESEARCH
    rows = []
    def add(label, obj, scope, run):
        metric = (obj.get('micro') or {}).get('3')
        if metric:
            rows.append({'label': label, 'scope': scope, 'run': run, **metric})
    replay = read_json(root / 'runs/diagnostic_v3/baseline_replay.json', {})
    for key, obj in replay.items():
        if isinstance(obj, dict):
            add('고정 MobileNet' if 'mobile' in key.lower() else '고정 차분 TCN', obj, '고정 모델 · 개발16', 'diagnostic_v3')
    trained = read_json(root / 'runs/trained_v1/trained_comparison.json', {})
    for key, obj in trained.items():
        if isinstance(obj, dict):
            add('새 학습 σ' + str(key), obj, '그룹 제외 학습 · 개발16', 'trained_v1')
    rescue = read_json(root / 'runs/paper_rescue_v1/results.json', {})
    add('문맥 후보 보완', rescue, '논문 응용 · 개발16 · 독립평가 아님', 'paper_rescue_v1')
    # New methods can publish the same metric shape without editing this UI.
    runs_dir = root / 'runs'
    if runs_dir.is_dir():
        for folder in sorted(runs_dir.iterdir()):
            if not folder.is_dir() or folder.is_symlink() or folder.name in ('paper_rescue_v1', 'trained_v1', 'diagnostic_v3'):
                continue
            results = read_json(folder / 'results.json', {})
            if not isinstance(results, dict):
                continue
            if 'micro' in results:
                add(folder.name, results, '개발 결과 · 원본 조건 확인', folder.name)
            else:
                for name, candidate in results.items():
                    if isinstance(candidate, dict) and 'micro' in candidate:
                        add(folder.name + ' / ' + name, candidate, '개발 결과 · 원본 조건 확인', folder.name)
    return rows


class Collector:
    def __init__(self):
        self.git = {}
        self.git_at = 0
        self.lock = threading.Lock()

    def git_state(self):
        if time.monotonic() - self.git_at < 10:
            return self.git
        def git(*args):
            proc = subprocess.run(['git', '-c', 'safe.directory=' + str(ROOT), *args],
                                  cwd=ROOT, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace', timeout=10,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if proc.returncode:
                raise RuntimeError(proc.stderr.strip()[:200])
            return proc.stdout.strip()
        try:
            changes = git('status', '--porcelain=v1', '-uno').splitlines()
            difference = git('rev-list', '--left-right', '--count', 'HEAD...origin/master').split()
            self.git = {'observed_at': utcnow(), 'branch': git('branch', '--show-current'),
                        'head': git('rev-parse', '--short=9', 'HEAD'),
                        'ahead': int(difference[0]), 'behind': int(difference[1]),
                        'tracked_changes': changes,
                        'remote_scope': '마지막 fetch의 origin/master 기준 · 자동 fetch/pull 없음'}
        except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as exc:
            self.git = {**self.git, 'error': str(exc), 'last_attempt_at': utcnow()}
        self.git_at = time.monotonic()
        return self.git

    def snapshot(self):
        with self.lock:
            sources = research_sources()
            active = next((s for s in sources if s.get('active')), sources[0])
            research_role = role_status(active['root'] / 'live_status.json', 'research')
            research_role['task'] = active.get('task')
            research_role['dataset'] = active.get('label')
            runs, scores = [], []
            for source in sources:
                for run in collect_runs(source['root']):
                    runs.append({**run, 'source_id': source['id'], 'dataset': source.get('label')})
                for score in metrics(source['root']):
                    scores.append({**score, 'source_id': source['id'], 'dataset': source.get('label')})
            runs.sort(key=lambda r: r.get('updated_at') or '', reverse=True)
            contracts = read_json(SPRING / 'contract_cases.json', {})
            observations = []
            try:
                for line in read_bytes_bounded(SPRING / 'observation_events.jsonl').decode('utf-8-sig').splitlines():
                    try:
                        event = json.loads(line)
                        observations.append({k: event.get(k) for k in
                            ('event_id', 'occurred_at', 'recorded_at', 'kind', 'run_id',
                             'artifact_path', 'interpretation', 'validation_scope')})
                    except ValueError:
                        pass
            except (OSError, ValueError):
                pass
            data = {'generated_at': utcnow(), 'poll_seconds': 3,
                    'roles': [research_role,
                              role_status(SPRING / 'live_status.json', 'spring'),
                              role_status(HERE / 'live_status.json', 'coordination')],
                    'runs': runs, 'metrics': scores,
                    'active_dataset': active.get('label'),
                    'contracts': contracts.get('cases', []),
                    'contract_explanations': read_json(HERE / 'contract_explanations.json', {}),
                    'observations': observations[-15:][::-1],
                    'git': self.git_state(),
                    'plan': read_json(HERE / 'plan.json', {}),
                    'jira': read_json(HERE / 'jira_snapshot.json', {}),
                    'sessions': read_json(HERE / 'session_snapshot.json', {}),
                    'documents': {k: p.exists() for k, p in DOCS.items()}}
            # A version identifies actual data changes, not only the poll clock.
            stable = {k: v for k, v in data.items() if k != 'generated_at'}
            data['version'] = hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
            return data


COLLECTOR = Collector()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, mime='application/json'):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', mime + ('; charset=utf-8' if mime.startswith('text/') or mime == 'application/json' else ''))
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        expected = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') not in (expected, f'localhost:{self.server.server_port}'):
            return self.reply(403, {'error': 'invalid_host'})
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://{expected}', f'http://localhost:{self.server.server_port}'):
            return self.reply(403, {'error': 'invalid_origin'})
        path = urlparse(self.path)
        if path.path in ASSETS:
            filename, mime = ASSETS[path.path]
            return self.send_file(HERE / filename, mime)
        if path.path == '/api/state':
            return self.reply(200, COLLECTOR.snapshot())
        if path.path == '/api/health':
            return self.reply(200, {'ok': True, 'read_only': True, 'root': ROOT.name})
        if path.path.startswith('/document/'):
            document = DOCS.get(path.path.removeprefix('/document/'))
            if path.path == '/document/research':
                sources = research_sources()
                active = next((s for s in sources if s.get('active')), sources[0])
                document = active['root'] / 'method_report.html'
            if document:
                return self.send_file(document, 'text/html')
        if path.path == '/api/run':
            name = parse_qs(path.query).get('id', [''])[0]
            if not re.fullmatch(r'[A-Za-z0-9_.-]+', name) or name in ('.', '..'):
                return self.reply(400, {'error': 'invalid_run_id'})
            source_id = parse_qs(path.query).get('source', ['reviewed'])[0]
            source = next((s for s in research_sources() if s['id'] == source_id), None)
            if source is None:
                return self.reply(404, {'error': 'source_not_registered'})
            base = source['root'] / 'runs'
            folder = base / name
            if not folder.is_dir() or folder.is_symlink() or folder.resolve().parent != base.resolve():
                return self.reply(404, {'error': 'run_not_found'})
            # Explicit filenames only. No arbitrary repository file reader.
            details = {}
            for filename in RUN_FILES:
                p = folder / filename
                if p.is_file() and not p.is_symlink() and p.resolve().parent == folder.resolve():
                    try:
                        raw = read_bytes_bounded(p)
                        details[filename] = {'sha256': hashlib.sha256(raw).hexdigest(),
                                             'data': json.loads(raw.decode('utf-8-sig'))}
                    except (OSError, ValueError) as exc:
                        details[filename] = {'read_error': str(exc)}
            return self.reply(200, {'id': name, 'files': details})
        return self.reply(404, {'error': 'not_found'})

    def send_file(self, path, mime):
        try:
            return self.reply(200, read_bytes_bounded(path, limit=16_000_000), mime)
        except (OSError, ValueError):
            return self.reply(404, {'error': 'file_unavailable'})

    def do_POST(self):
        self.reply(405, {'error': 'read_only'})

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8778)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Coordination dashboard: http://127.0.0.1:{args.port}/', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
