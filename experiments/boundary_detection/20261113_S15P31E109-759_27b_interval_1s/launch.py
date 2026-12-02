"""마디 4-24(S15P31E109-759) 포드 하나를(731 launch.py에서 이름·경로·제한 시간만 바꿈) 재고가 생길 때까지 2분마다 다시 만들어 본다(4-7 launch_pods.py와 같은 틀, Runpod REST v1).
키는 사용자 환경 변수에서 읽고 출력하지 않는다. GPU는 시간당 2.2달러 이하인 A100 80GB(PCIe 먼저, 4-7 채점과 같은 종류)만.
python launch.py <결과 json> [--minutes 240]
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BODY = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", name="s15p31e109-759-27b-interval-1s", gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
            containerDiskInGb=200, dockerStartCmd=["bash /workspace/s15p31e109-759-27b-interval-1s/code/start.sh"],
            env={"LIMIT_MIN": "150"})


def create(body):
    req = urllib.request.Request("https://rest.runpod.io/v1/pods", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[3]) if len(sys.argv) > 3 else 240
    t_end = time.time() + mins * 60
    while time.time() < t_end:
        p, err = create(BODY); stamp = time.strftime("%H:%M:%S")
        if p and float(p.get("costPerHr") or 0) > 2.2:   # 사용자 포드 값 규칙(11/13 07:40): 시간당 2.2달러 넘는 포드는 쓰지 않는다
            req = urllib.request.Request(f"https://rest.runpod.io/v1/pods/{p.get('id')}", method="DELETE", headers={"Authorization": "Bearer " + KEY, "User-Agent": "pod-launcher/1.0"})
            try:
                urllib.request.urlopen(req, timeout=60).read()
            except Exception as e:
                print("지우기 실패", type(e).__name__, flush=True)
            print(stamp, "2.2달러 넘어 바로 지움", p.get("id"), p.get("costPerHr"), flush=True); p = None; time.sleep(120); continue
        if p:
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=BODY["name"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1)); print(stamp, "만듦", st, flush=True); return
        print(stamp, "실패", err, flush=True); time.sleep(120)
    print("시간 끝, 못 만듦", flush=True)


if __name__ == "__main__":
    main()
