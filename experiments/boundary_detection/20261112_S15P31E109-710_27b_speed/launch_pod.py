"""마디 4-10 27B 포드를 재고가 생길 때까지 2분 간격으로 다시 만들어 본다(4-7 launch_pods.py를 포드 하나로 줄인 것).
키는 사용자 환경 변수에서 읽고 출력하지 않는다.

python launch_pod.py <결과 json> [분, 기본 120]
포드 값 규칙(사용자 지시, 조율 세션 22:50 전달·23:05 바로잡음): 시간당 2달러를 넘는 포드는 만들지 않는다.
그래서 GPU는 A100 80GB(PCIe → SXM)만 시도한다. 만든 포드의 시간당 가격이 2달러를 넘으면 바로 지우고 그 GPU를 목록에서 뺀다.
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
GPUS = ["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"]
MAX_PER_HR = 2.0
BODY = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", name="s15p31e109-710-27b", containerDiskInGb=120,
            dockerStartCmd=["bash /workspace/s15p31e109-710-27b/code/start.sh"], env={"LIMIT_MIN": "210"})
H = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"}


def rest(method, url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method, headers=H)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            return (json.loads(t) if t.strip() else {}), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[2]) if len(sys.argv) > 2 else 120
    t0 = time.time(); gpus = list(GPUS)
    while time.time() < t0 + mins * 60 and gpus:
        p, err = rest("POST", "https://rest.runpod.io/v1/pods", dict(BODY, gpuTypeIds=gpus))
        stamp = time.strftime("%H:%M:%S")
        if p:
            gpu = (p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"); price = float(p.get("costPerHr") or 0)
            if price > MAX_PER_HR:
                _, e2 = rest("DELETE", f"https://rest.runpod.io/v1/pods/{p.get('id')}")
                print(stamp, "2달러 넘어 바로 지움", p.get("id"), gpu, price, e2, flush=True)
                gpus = [g for g in gpus if g != gpu] if gpu in gpus else []
                continue
            st = dict(id=p.get("id"), gpu=gpu, cost_per_hr=p.get("costPerHr"), adjusted_cost_per_hr=p.get("adjustedCostPerHr"),
                      created=stamp, name=BODY["name"], tried=gpus)
            out.write_text(json.dumps({"q27": st}, ensure_ascii=False, indent=1))
            print(stamp, "만듦", st, flush=True); return
        print(stamp, "실패", len(gpus), err, flush=True)
        time.sleep(120)
    print("끝(포드 없음)", flush=True)


if __name__ == "__main__":
    main()
