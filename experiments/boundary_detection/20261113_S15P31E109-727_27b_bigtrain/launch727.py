"""마디 4-20 포드 하나를 재고가 생길 때까지 2분마다 다시 만들어 본다(4-15 launch.py와 같은 틀, Runpod REST v1).
키는 사용자 환경 변수에서 읽고 출력하지 않는다. GPU는 시간당 2달러 이하인 A100 80GB(PCIe 먼저, 4-7·4-15 채점과 같은 종류)만.
python launch727.py <full|half> <결과 json> [<시도 분, 기본 240>]
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
LIMIT = {"full": "360", "half": "300"}


def body(v):
    return dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
                networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
                gpuTypePriority="custom", name=f"s15p31e109-727-{v}", gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
                containerDiskInGb=200, dockerStartCmd=["bash /workspace/s15p31e109-727-27b-bigtrain/code/start727.sh"],
                env={"VARIANT": v, "LIMIT_MIN": LIMIT[v], "TRAIN_MIN": "240"})


def create(b):
    req = urllib.request.Request("https://rest.runpod.io/v1/pods", data=json.dumps(b).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def delete(pid):
    req = urllib.request.Request(f"https://rest.runpod.io/v1/pods/{pid}", method="DELETE", headers={"Authorization": "Bearer " + KEY, "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except Exception as e:
        return f"{type(e).__name__}: {e}"[:200]


MAX_PER_HR = float(__import__("os").environ.get("MAX_PER_HR", "2.0"))   # 공통 규칙: 시간당 2달러를 넘는 GPU는 쓰지 않는다(2026-11-13 07:23 2.09달러 포드가 잡혀 추가)


def main():
    v, out = sys.argv[1], pathlib.Path(sys.argv[2]); mins = float(sys.argv[3]) if len(sys.argv) > 3 else 240
    b = body(v); t_end = time.time() + mins * 60
    while time.time() < t_end:
        p, err = create(b); stamp = time.strftime("%H:%M:%S")
        if p and float(p.get("costPerHr") or 99) > MAX_PER_HR:
            print(stamp, "값이 상한을 넘어 바로 지움", p.get("id"), p.get("costPerHr"), delete(p.get("id")), flush=True); time.sleep(600); continue
        if p:
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=b["name"], variant=v, env=b["env"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1)); print(stamp, "만듦", st, flush=True); return
        print(stamp, "실패", err, flush=True); time.sleep(120)
    print("시간 끝, 못 만듦", flush=True)


if __name__ == "__main__":
    main()
