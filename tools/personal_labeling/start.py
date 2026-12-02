"""Serve the personal labeling tool on loopback without DB or video downloads."""
import argparse
import hashlib
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent


def registry():
    return json.loads((ROOT / 'video-registry.json').read_text(encoding='utf8'))


class Handler(SimpleHTTPRequestHandler):
    def trusted(self):
        port = self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            self.send_error(403)
            return False
        if self.headers.get('Origin') not in (None, f'http://127.0.0.1:{port}', f'http://localhost:{port}'):
            self.send_error(403)
            return False
        return True

    def reply(self, status, data):
        payload = json.dumps(data, ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if not self.trusted():
            return
        if self.path == '/label_csv.js':
            content = (ROOT.parent / 'dataset/label_csv.js').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        if self.path == '/api/registry':
            self.reply(200, registry())
            return
        if self.path.split('?', 1)[0] not in ('/', '/index.html', '/style.css', '/storage.js', '/app.js', '/personal.js'):
            self.send_error(404)
            return
        super().do_GET()

    def do_POST(self):
        if not self.trusted():
            return
        if self.path != '/api/hash':
            self.send_error(404)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 20 * 1024**3:
                self.reply(400, {'error': '영상 크기는 1바이트 이상, 20GiB 이하여야 합니다.'})
                return
            self.connection.settimeout(120)
            digest = hashlib.sha256()
            remaining = size
            while remaining:
                block = self.rfile.read(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError('Incomplete video transfer')
                digest.update(block)
                remaining -= len(block)
            sha = digest.hexdigest()
            matches = [v for v in registry()['videos'] if v['sha256'] == sha]
            self.reply(200, {'sha256': sha, 'file_size': size, 'registered': matches[0] if matches else None})
        except (ValueError, OSError) as error:
            self.reply(400, {'error': str(error)})

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18767)
    parser.add_argument('--no-open', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('port must be between 1 and 65535')
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=str(ROOT)))
    except OSError as error:
        parser.exit(1, f'Cannot use port {args.port}: {error}. Try --port 18768.\n')
    url = f'http://127.0.0.1:{args.port}/'
    print('Personal labeling: ' + url, flush=True)
    if not args.no_open:
        threading.Timer(.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
