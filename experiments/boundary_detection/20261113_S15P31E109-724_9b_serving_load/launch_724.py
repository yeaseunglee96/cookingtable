"""마디 4-17 포드를 재고가 생길 때까지 2분마다 다시 만들어 본다(Runpod REST v1, 키는 사용자 환경 변수에서 읽고 출력하지 않는다).

python launch_724.py <결과 json> <포드 이름표,...> [--minutes 90]
GPU는 마디 4-13과 같은 RTX PRO 4500 Blackwell 32GB(시간당 0.72달러)만 쓴다(같은 GPU라야 시간을 견줄 수 있다). 시간당 2달러 넘는 GPU는 쓰지 않는다.
만든 포드의 ID·GPU·시간당 가격·만든 시각(UTC 초)을 결과 json에 적는다(준비 시간의 시작점).
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", dockerStartCmd=["bash /workspace/s15p31e109-724-9b-load/code/start.sh"],
            gpuTypeIds=["NVIDIA RTX PRO 4500 Blackwell"], containerDiskInGb=80)
PODS = {
    "a": dict(phases="seq_r2,conc2,conc4,conc8", limit=180),   # 첫 포드: 모델을 볼륨에 받고, 흔들림 2번째 + 동시 처리
    "b": dict(phases="seq_r3", limit=120),                      # 모델이 볼륨에 있을 때 만든다: 준비 시간 + 흔들림 3번째
    "c": dict(phases="seq_r4", limit=120),                      # 같은 조건: 준비 시간 + 흔들림 4번째
}


def api(method, path, body=None):
    req = urllib.request.Request("https://rest.runpod.io/v1" + path, data=json.dumps(body).encode() if body else None, method=method,
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def body(k):
    c = PODS[k]
    return dict(BASE, name=f"s15p31e109-724-{k}", env={"POD": k, "PHASES": c["phases"], "LIMIT_MIN": str(c["limit"])})


def main():
    out = pathlib.Path(sys.argv[1]); keys = sys.argv[2].split(","); mins = float(sys.argv[4]) if len(sys.argv) > 4 else 90
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and not all(k in st for k in keys):
        for k in keys:
            if k in st:
                continue
            t_req = time.time(); p, err = api("POST", "/pods", body(k))
            stamp = time.strftime("%H:%M:%S")
            if p:
                st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                             created=stamp, created_unix=round(t_req, 1), name=f"s15p31e109-724-{k}", phases=PODS[k]["phases"])
                out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
                print(stamp, k, "만듦", st[k], flush=True)
            else:
                print(stamp, k, "실패", err, flush=True)
        if not all(k in st for k in keys):
            time.sleep(120)
    print("끝", st, flush=True)


if __name__ == "__main__":
    main()
