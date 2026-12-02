"""마디 4-14 포드 하나를 재고가 생길 때까지 2분마다 다시 만들어 본다(701 launch_pods.py와 같은 틀, Runpod REST v1).
키는 Windows 사용자 환경 변수에서 읽고 출력하지 않는다. 시간당 2달러 이하인 A100 80GB만 쓴다(4-7 (나)와 시간을 견주려고 같은 GPU 종류).
python launch.py <결과 json> [분]
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BODY = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", name="s15p31e109-714-distill", gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
            containerDiskInGb=220, dockerStartCmd=["bash /workspace/s15p31e109-714-27b-distill/code/start.sh"], env={"LIMIT_MIN": "400", "TRAIN_MIN": "90"})


def api(method, path, body=None):
    req = urllib.request.Request("https://rest.runpod.io/v1" + path, data=json.dumps(body).encode() if body else None, method=method,
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode() or "{}"), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[2]) if len(sys.argv) > 2 else 200
    t_end = time.time() + mins * 60
    while time.time() < t_end:
        p, err = api("POST", "/pods", BODY)
        stamp = time.strftime("%H:%M:%S")
        if p:
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=BODY["name"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
            print(stamp, "만듦", st, flush=True)
            if st["cost_per_hr"] and float(st["cost_per_hr"]) > 2.0:
                print("시간당 2달러 초과, 지움", api("DELETE", f"/pods/{st['id']}"), flush=True)
            return
        print(stamp, "실패", err, flush=True)
        time.sleep(120)
    print("시간 끝", flush=True)


if __name__ == "__main__":
    main()
