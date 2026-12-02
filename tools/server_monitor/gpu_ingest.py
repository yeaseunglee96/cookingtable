"""판독 Pod가 직접 보낸 GPU 상태를 받아 파일로 남긴다(S15P31E109-933).

Pod의 infra/runpod/27b-serving/gpu_reporter.py가 15초마다 POST한다. Nginx가 /monitor/pod-gpu를 127.0.0.1:8096으로
넘기고, 이 서비스가 토큰을 확인한 뒤 값의 범위를 검사해 /var/lib/robotable-monitor/pod_gpu.json에 쓴다.
서버 화면 수집기(collect_server.py)가 이 파일을 읽어 GPU 칸에 합친다.

토큰은 /etc/robotable-monitor/gpu-ingest.env(GPU_INGEST_TOKEN)에서 systemd가 넣는다. 요청 본문·토큰은 로그에 쓰지 않는다.
"""

import hmac
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OUT = os.environ.get("POD_GPU_FILE", "/var/lib/robotable-monitor/pod_gpu.json")
TOKEN = os.environ.get("GPU_INGEST_TOKEN", "")
MAX_BODY = 2048
# 값마다 허용 범위. 벗어나면 그 값만 버린다(VRAM 두 값은 필수)
RANGES = {"vram_used_gib": (0, 1024), "vram_total_gib": (0.1, 1024), "util_pct": (0, 100), "temp_c": (0, 130), "power_w": (0, 2000)}


def clean(body, now):
    """받은 JSON → 저장할 값. 형식이 틀리면 ValueError."""
    if not isinstance(body, dict):
        raise ValueError("JSON 객체가 아님")
    out = {}
    for k, (lo, hi) in RANGES.items():
        v = body.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi:
            out[k] = float(v)
    if "vram_used_gib" not in out or "vram_total_gib" not in out or out["vram_used_gib"] > out["vram_total_gib"]:
        raise ValueError("VRAM 값이 없거나 범위를 벗어남")
    for k, n in (("pod_id", 32), ("gpu", 40)):
        v = body.get(k)
        if isinstance(v, str) and v.isprintable():
            out[k] = v[:n]
    m = body.get("measured_at")
    out["measured_at"] = int(m) if isinstance(m, (int, float)) and abs(now - m) < 3600 else None
    out["received_at"] = int(now)
    return out


def write_atomic(path, obj):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # 요청마다 남기지 않는다(15초 간격)

    def reply(self, code):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if self.path != "/ingest":
            return self.reply(404)
        if not TOKEN or not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + TOKEN):
            return self.reply(401)
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.reply(400)
        if n <= 0 or n > MAX_BODY:
            return self.reply(413 if n > MAX_BODY else 400)
        try:
            data = clean(json.loads(self.rfile.read(n)), time.time())
        except ValueError:
            return self.reply(400)
        write_atomic(OUT, data)
        self.reply(204)


def main():
    if len(TOKEN) < 32:
        print("GPU_INGEST_TOKEN이 없거나 짧습니다", file=sys.stderr)
        return 1
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("GPU_INGEST_PORT", "8096"))), Handler).serve_forever()


if __name__ == "__main__":
    sys.exit(main())
