"""Loopback-only video player and PostgreSQL human annotation draft API."""
import argparse
import hashlib
import json
import math
import os
import mimetypes
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
MANIFEST = json.loads((ROOT / 'manifest.json').read_text(encoding='utf8'))
VIDEOS = {v['id']: v for v in MANIFEST['videos']}
DATABASE = os.environ.get('ROBOTABLE_LABEL_DATABASE', 'robotable_research')
if not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', DATABASE):
    raise ValueError('Invalid labeling database name')
COMPOSE = ['docker', 'compose', '--project-directory', str(REPO / 'db'), '-f', str(REPO / 'db/compose.yaml')]
CREATE_LOCK = threading.Lock()


def sql(query):
    result = subprocess.run(COMPOSE + ['exec', '-T', 'db', 'psql', '-X', '-q', '-At', '-v', 'ON_ERROR_STOP=1', '-U', 'robotable', '-d', DATABASE],
                            input=query, encoding='utf8', capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError('PostgreSQL query failed; check Docker and robotable_research')
    return result.stdout.strip()


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def video_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(8 * 1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def initialize():
    with CREATE_LOCK:
        sql((ROOT / 'schema.sql').read_text(encoding='utf8'))
        for v in VIDEOS.values():
            if video_digest(REPO / v['repo_path']) != v['sha256']:
                raise RuntimeError('Video hash differs: ' + v['id'])
            sql(f"INSERT INTO manual_labeling.video(id,sha256,duration_s,metadata) VALUES ({literal(v['id'])},{literal(v['sha256'])},{v['duration_s']},{literal(json.dumps({k: value for k, value in v.items() if k != 'repo_path'},ensure_ascii=False))}::jsonb) ON CONFLICT(id) DO NOTHING;")
            if sql(f"SELECT sha256 FROM manual_labeling.video WHERE id={literal(v['id'])};") != v['sha256']:
                raise RuntimeError('Registered video differs: ' + v['id'])


def latest(video_id):
    raw = sql(f"SELECT row_to_json(t) FROM (SELECT video_id,revision,author,completed,segments,saved_at FROM manual_labeling.annotation_revision WHERE video_id={literal(video_id)} ORDER BY revision DESC LIMIT 1) t;")
    return json.loads(raw) if raw else dict(video_id=video_id, revision=0, author='', completed=False, segments=[], saved_at=None)


def validate(video_id, data):
    if type(data) is not dict or type(data.get('base_revision')) is not int or data['base_revision'] < 0:
        raise ValueError('저장 버전이 올바르지 않습니다.')
    segments = data.get('segments')
    if type(segments) is not list or len(segments) > 2000:
        raise ValueError('구간 목록이 올바르지 않습니다.')
    if type(data.get('author', '')) is not str or len(data.get('author', '')) > 100:
        raise ValueError('작성자 이름은 100자 이내여야 합니다.')
    if type(data.get('completed', False)) is not bool:
        raise ValueError('완료 상태가 올바르지 않습니다.')
    end = 0
    seen = set()
    for seg in segments:
        if type(seg) is not dict or not isinstance(seg.get('id'), str) or seg['id'] in seen:
            raise ValueError('구간 ID가 중복되거나 올바르지 않습니다.')
        seen.add(seg['id'])
        a, b = seg.get('start_s'), seg.get('end_s')
        if type(a) not in (float, int) or type(b) not in (float, int) or not math.isfinite(a) or not math.isfinite(b):
            raise ValueError('시각은 유한한 숫자여야 합니다.')
        if not 0 <= a < b <= VIDEOS[video_id]['duration_s'] + 0.001 or a < end - 0.00001:
            raise ValueError('구간이 겹치거나 영상 범위를 벗어났습니다.')
        end = b
        if any(type(seg.get(k, '')) is not str or len(seg.get(k, '')) > 2000 for k in ('label', 'notes')):
            raise ValueError('라벨/메모는 2000자 이내여야 합니다.')
        if type(seg.get('uncertain', False)) is not bool:
            raise ValueError('불확실 상태가 올바르지 않습니다.')
    if data.get('completed') and not segments:
        raise ValueError('구간을 하나 이상 입력한 뒤 완료해 주세요.')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        host = self.headers.get('Host', '')
        port = self.server.server_address[1]
        if host not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            self.reply(403, {'error': 'Local host required'})
            return False
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{port}', f'http://localhost:{port}'):
            self.reply(403, {'error': 'Same origin required'})
            return False
        return True

    def do_GET(self):
        if not self.trusted():
            return
        path = urlsplit(self.path).path
        try:
            if path == '/api/health':
                self.reply(200, {'database': DATABASE, 'connected': sql('SELECT 1;') == '1', 'schema': 'manual_labeling', 'collection_id': MANIFEST['collection_id'], 'repository': str(REPO), 'tool_version': 'oid-folders-v1'})
                return
            if path == '/api/labels':
                self.reply(200, {k: latest(k) for k in VIDEOS})
                return
            if path.startswith('/api/labels/'):
                vid = path.removeprefix('/api/labels/')
                if vid not in VIDEOS:
                    self.reply(404, {'error': 'Unknown video'})
                else:
                    self.reply(200, latest(vid))
                return
            if path == '/api/manifest':
                self.reply(200, MANIFEST)
                return
            files = {'/': ROOT / 'index.html', '/index.html': ROOT / 'index.html', '/app.js': ROOT / 'app.js', '/style.css': ROOT / 'style.css', '/label_csv.js': REPO / 'tools/dataset/label_csv.js'}
            files.update({'/' + v['file']: REPO / v['repo_path'] for v in VIDEOS.values()})
            files.update({'/review/' + k + '.jpg': ROOT / 'review' / (k + '.jpg') for k in VIDEOS})
            file = files.get(path)
            if not file or not file.is_file():
                self.reply(404, {'error': 'Not found'})
                return
            size = file.stat().st_size
            start, end, status = 0, size - 1, 200
            byte_range = self.headers.get('Range')
            if byte_range:
                m = re.fullmatch(r'bytes=(\d*)-(\d*)', byte_range)
                if not m or not any(m.groups()):
                    self.send_error(416)
                    return
                if m[1]:
                    start, end = int(m[1]), min(int(m[2]) if m[2] else end, end)
                else:
                    start = max(0, size - int(m[2]))
                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.end_headers()
                    return
                status = 206
            self.send_response(status)
            self.send_header('Content-Type', mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cache-Control', 'no-cache')
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            with file.open('rb') as f:
                f.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = f.read(min(remaining, 256 * 1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            self.reply(503, {'error': 'DB 연결을 확인해 주세요. 브라우저에 저장된 작업은 유지됩니다.'})

    def do_POST(self):
        if not self.trusted():
            return
        vid = urlsplit(self.path).path.removeprefix('/api/labels/')
        if not self.path.startswith('/api/labels/') or vid not in VIDEOS:
            self.reply(404, {'error': 'Unknown video'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 2_000_000:
                raise ValueError('저장 요청 크기가 올바르지 않습니다.')
            data = json.loads(self.rfile.read(length))
            validate(vid, data)
            payload = literal(json.dumps(data['segments'], ensure_ascii=False))
            expected = data['base_revision']
            raw = sql(f"""BEGIN;
SELECT pg_advisory_xact_lock(hashtextextended({literal('manual_labeling:' + vid)},0));
WITH current AS (SELECT coalesce(max(revision),0) AS rev FROM manual_labeling.annotation_revision WHERE video_id={literal(vid)}),
saved AS (INSERT INTO manual_labeling.annotation_revision(video_id,revision,author,completed,segments)
SELECT {literal(vid)},rev+1,{literal(data.get('author',''))},{'true' if data.get('completed') else 'false'},{payload}::jsonb FROM current WHERE rev={expected}
RETURNING video_id,revision,author,completed,segments,saved_at)
SELECT row_to_json(saved) FROM saved;
COMMIT;""")
            if not raw:
                self.reply(409, {'error': '다른 창에서 저장한 버전이 있습니다. JSON으로 백업한 뒤 DB 버전을 다시 불러와 주세요.', 'latest': latest(vid)})
            else:
                self.reply(200, json.loads(raw))
        except (ValueError, json.JSONDecodeError) as e:
            self.reply(400, {'error': str(e)})
        except Exception:
            self.reply(503, {'error': 'DB 저장에 실패했습니다. 로컬 작업은 유지됩니다. Docker 상태를 확인해 주세요.'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=18766)
    args = parser.parse_args()
    initialize()
    print(f'Labeling: http://127.0.0.1:{args.port}/ | PostgreSQL: {DATABASE}/manual_labeling', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
