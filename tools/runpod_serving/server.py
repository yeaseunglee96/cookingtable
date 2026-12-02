"""처리기 HTTP 서버(포드 안, 포트 8000). 표준 라이브러리만 쓴다.

  GET  /health          인증 없음. {"ok", "ready", "version"}만 답한다(비밀 값·경로 없음)
  POST /v1/process      인증 필요. 헤더 `Authorization: Bearer <비밀 값>`. 몸통은 pipeline.py 맨 위의 입력 형식

비밀 값은 파일 SERVING_KEY_FILE(기본 /workspace/s15p31e109-serving/secret/api_key)에서 읽는다. 값을 로그에 쓰지 않는다.
python server.py --latest /workspace/s15p31e109-serving/latest.json --port 8000
"""
import argparse, hmac, json, os, pathlib, re, sys, time, traceback, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pipeline  # noqa: E402
from chunk_receiver import ChunkReceiver, UploadError

MAX_BODY = 200 * 1024 * 1024


def vllm_ready(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latest", required=True)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    L, prompts = pipeline.load_latest(a.latest)
    key = pathlib.Path(os.environ.get("SERVING_KEY_FILE", "/workspace/s15p31e109-serving/secret/api_key")).read_text().strip()
    if len(key) < 24:
        raise SystemExit("비밀 값 파일이 비었거나 너무 짧다")
    ports = sorted({v["port"] for v in L["stages"].values() if v.get("enabled") and v.get("port")})
    log = open(os.environ.get("SERVING_REQUEST_LOG", "/dev/null"), "a", encoding="utf-8")
    receiver = ChunkReceiver(os.environ.get("SERVING_UPLOAD_ROOT", "/workspace/s15p31e109-serving/uploads"))

    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers()
            self.wfile.write(b)

        def log_message(self, fmt, *args):   # 기본 접근 로그(헤더 없음)만 남긴다
            sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, dict(ok=True, ready=all(vllm_ready(p) for p in ports), version=L["version"]))
            match = re.fullmatch(r"/v1/uploads/([0-9a-fA-F-]{36})", self.path)
            if match:
                if not self._authorized(): return self._send(401, dict(error="unauthorized"))
                try: return self._send(200, receiver.status(match[1]))
                except UploadError as e: return self._send(409, dict(error=e.code))
            self._send(404, dict(error="not found"))

        def _authorized(self):
            got = self.headers.get("Authorization", "")
            return got.startswith("Bearer ") and hmac.compare_digest(got[7:].strip().encode(), key.encode())

        def do_PUT(self):
            match = re.fullmatch(r"/v1/uploads/([0-9a-fA-F-]{36})/parts/([0-9]+)", self.path)
            if not match: return self._send(404, dict(error="not found"))
            if not self._authorized(): return self._send(401, dict(error="unauthorized"))
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > 16777216: return self._send(413, dict(error="part_size"))
                created = receiver.put(match[1], int(match[2]), self.rfile.read(n), self.headers.get("X-Part-Sha256"))
                return self._send(201 if created else 200, dict(stored=True, replay=not created))
            except UploadError as e: return self._send(409, dict(error=e.code))

        def do_DELETE(self):
            match = re.fullmatch(r"/v1/uploads/([0-9a-fA-F-]{36})", self.path)
            if not match: return self._send(404, dict(error="not found"))
            if not self._authorized(): return self._send(401, dict(error="unauthorized"))
            try: return self._send(200, receiver.purge(match[1]))
            except UploadError as e: return self._send(409, dict(error=e.code))

        def do_POST(self):
            if not self._authorized():
                return self._send(401, dict(error="unauthorized"))
            match = re.fullmatch(r"/v1/uploads/([0-9a-fA-F-]{36})/finalize", self.path)
            if match:
                try: return self._send(200, receiver.finalize(match[1]))
                except UploadError as e: return self._send(409, dict(error=e.code))
            if self.path == "/v1/uploads":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > 4096: return self._send(413, dict(error="body size"))
                    body = json.loads(self.rfile.read(n))
                    return self._send(201, receiver.create(body["upload_id"], body["size_bytes"], body["sha256"], body["chunk_bytes"]))
                except (UploadError, ValueError, KeyError, TypeError) as e:
                    return self._send(409, dict(error=getattr(e, "code", "invalid_upload")))
            if self.path != "/v1/process": return self._send(404, dict(error="not found"))
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(413, dict(error="body size"))
            if not all(vllm_ready(p) for p in ports):
                return self._send(503, dict(error="model servers not ready", version=L["version"]))
            t0 = time.monotonic()
            try:
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                out = pipeline.process(req, L, prompts)
                code = 200
            except pipeline.BadRequest as e:
                out, code = dict(error=str(e), version=L["version"]), 400
            except Exception as e:
                traceback.print_exc()
                out, code = dict(error=f"{type(e).__name__}: {e}", version=L["version"]), 500
            out.setdefault("timing_ms", {})["server_ms"] = round((time.monotonic() - t0) * 1000)
            log.write(json.dumps(dict(at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), code=code, video_id=(out.get("video_id")),
                                      n_frames=out.get("n_frames"), timing_ms=out.get("timing_ms"), usage=out.get("usage")), ensure_ascii=False) + "\n"); log.flush()
            self._send(code, out)

    srv = ThreadingHTTPServer((a.host, a.port), H)
    print(f"serving {L['version']} on :{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
