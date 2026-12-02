"""배포 전 미리보기. 팀 서버와 같은 CSP 헤더를 붙여 이 폴더를 127.0.0.1에서만 연다.

    python tools/admin_dashboard/serve.py        # http://127.0.0.1:8876/
"""
from __future__ import annotations

import functools
import http.server
import sys
from pathlib import Path

# infra/network/server/nginx/snippets/k15e109-site-csp.conf 와 같은 값
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "media-src 'self' blob:; font-src 'self' data:; connect-src 'self' blob:; worker-src 'self' blob:; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8876
    handler = functools.partial(Handler, directory=str(Path(__file__).resolve().parent))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as srv:
        print(f"http://127.0.0.1:{port}/")
        srv.serve_forever()


if __name__ == "__main__":
    main()
