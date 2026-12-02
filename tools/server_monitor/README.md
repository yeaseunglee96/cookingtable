# 서버 화면 수집기

관리자 대시보드 서버 화면(`/admin/#/server`)에 들어가는 값을 모읍니다. `collect_server.py`가 30초마다 `/var/lib/robotable-monitor/live/server.json`을 씁니다. 설치·갱신은 `K15_KEY=<서버 키 파일> bash tools/server_monitor/install_server.sh`로 합니다.

## Pod VRAM (S15P31E109-933)

RunPod API는 GPU 사용률·온도·전력은 주지만 VRAM 점유량은 주지 않습니다. 그래서 판독 Pod가 `nvidia-smi`로 직접 재서 앱 서버로 보냅니다.

```
판독 Pod gpu_reporter.py ──15초마다 POST(토큰)──▶ Nginx /monitor/pod-gpu ──▶ gpu_ingest.py(127.0.0.1:8096)
   ──▶ /var/lib/robotable-monitor/pod_gpu.json ──▶ collect_server.py가 GPU 칸에 합침 ──▶ server.json
```

- **Pod 쪽:** `infra/runpod/27b-serving/gpu_reporter.py`. `serve.sh`가 `/workspace/robotable-27b/gpu-report.env`(root 600)가 있을 때만 함께 띄웁니다. 이 파일에 `GPU_REPORT_URL=https://k15e109.p.ssafy.io/monitor/pod-gpu`와 `GPU_REPORT_TOKEN=<비밀 값>`을 넣습니다. 보내기에 실패해도 판독에는 영향이 없습니다.
- **앱 서버 쪽:** `/etc/robotable-monitor/gpu-ingest.env`(root:robotable-monitor 640)에 `GPU_INGEST_TOKEN=<같은 비밀 값>`을 넣습니다. 그다음 설치 스크립트를 돌리면 `robotable-gpu-ingest` 서비스가 켜집니다. Nginx에는 `infra/network/server/nginx/snippets/k15e109-pod-gpu.conf`를 서버 블록에 include합니다.
- **화면:** 받은 지 90초가 지난 값은 쓰지 않습니다. 그때 VRAM은 "미수집"으로 보입니다. RunPod 측정값을 못 읽으면 Pod 값만으로 GPU 칸을 채웁니다(`source: "pod"`).
- **토큰을 바꿀 때:** 두 env 파일을 같은 값으로 고칩니다. 그다음 `robotable-gpu-ingest`를 다시 시작하고, Pod의 `gpu_reporter.py` 프로세스도 다시 띄웁니다. 토큰은 저장소·채팅·로그에 쓰지 않습니다.
