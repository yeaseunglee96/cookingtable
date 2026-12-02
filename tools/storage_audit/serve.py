"""Serve only a generated static report, without exposing the repository."""
import argparse
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json


class ReportHandler(SimpleHTTPRequestHandler):
    allowed = {'/', '/index.html', '/style.css', '/app.js', '/data.js', '/data.json'}

    def do_GET(self):
        if self.path.split('?', 1)[0] == '/api/status':
            report = Path(self.directory) / 'data.json'
            heartbeat = Path(self.directory) / 'live.json'
            state = {'state': 'snapshot', 'active': False}
            try:
                raw = json.loads(heartbeat.read_text(encoding='utf-8'))
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(raw['heartbeat_at'])).total_seconds()
                state.update(raw, active=raw.get('state') == 'watching' and 0 <= age < 20)
            except (OSError, ValueError, KeyError, TypeError):
                pass
            try:
                stat = report.stat()
                version = f'{stat.st_size}:{stat.st_mtime_ns}'
            except OSError:
                version = None
            payload = json.dumps({'version': version, 'watcher': state}, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path.split('?', 1)[0] not in self.allowed:
            self.send_error(404)
            return
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_HEAD(self):
        if self.path.split('?', 1)[0] not in self.allowed:
            self.send_error(404)
            return
        super().do_HEAD()

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        super().end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path(__file__).resolve().parent / 'output')
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if not all((directory / name).is_file() for name in ('index.html', 'data.js')):
        parser.error('Generate the report with scan.py first')
    handler = partial(ReportHandler, directory=str(directory))
    server = ThreadingHTTPServer((args.bind, args.port), handler)
    print(f'Storage map: http://{args.bind}:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
