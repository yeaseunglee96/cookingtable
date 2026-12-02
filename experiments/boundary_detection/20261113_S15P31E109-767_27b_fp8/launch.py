"""마디 4-25(S15P31E109-767) 포드 하나를 재고가 생길 때까지 2분마다 다시 만들어 본다(759 launch.py에서 이름·GPU 목록·MODE만 바꿈, Runpod REST v1).
키는 사용자 환경 변수에서 읽고 출력하지 않는다. 시간당 2.2달러를 넘는 포드는 만들자마자 지운다.
python launch.py <결과 json> <MODE s1|s3|both> <GPU 무리 48|80> [<분, 기본 20>]
  48: 48GB급만, 싼 순서(RTX A6000·A40 0.59 → L40 0.82 → RTX PRO 5000 0.96 → RTX 6000 Ada 0.99 → L40S 1.09, 711 가격표)
  80: A100 80GB(PCIe 먼저). 48GB급 재고가 20분 넘게 없을 때만 쓴다(PREREG).
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
GPUS = {"48": ["NVIDIA RTX A6000", "NVIDIA A40", "NVIDIA L40", "NVIDIA RTX PRO 5000 Blackwell", "NVIDIA RTX 6000 Ada Generation", "NVIDIA L40S"],
        "80": ["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"]}


def body(mode, g):
    return dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
                networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
                gpuTypePriority="custom", name=f"s15p31e109-767-fp8-{mode}", gpuTypeIds=GPUS[g],
                containerDiskInGb=200, dockerStartCmd=["bash /workspace/s15p31e109-767-27b-fp8/code/start.sh"],
                env={"LIMIT_MIN": "150", "MODE": mode})


def req(url, data=None, method="GET"):
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    with urllib.request.urlopen(r, timeout=60) as x:
        return x.read().decode()


def main():
    out, mode, g = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    mins = float(sys.argv[4]) if len(sys.argv) > 4 else 20
    t_end = time.time() + mins * 60
    while time.time() < t_end:
        stamp = time.strftime("%H:%M:%S")
        try:
            p = json.loads(req("https://rest.runpod.io/v1/pods", json.dumps(body(mode, g)).encode(), "POST"))
        except urllib.error.HTTPError as e:
            print(stamp, "실패", e.code, e.read().decode()[:160], flush=True); time.sleep(120); continue
        except Exception as e:
            print(stamp, "실패", type(e).__name__, str(e)[:160], flush=True); time.sleep(120); continue
        if float(p.get("costPerHr") or 0) > 2.2:   # 사용자 포드 값 규칙(11/13 07:40)
            try:
                req(f"https://rest.runpod.io/v1/pods/{p.get('id')}", method="DELETE")
            except Exception as e:
                print("지우기 실패", type(e).__name__, flush=True)
            print(stamp, "2.2달러 넘어 바로 지움", p.get("id"), p.get("costPerHr"), flush=True); time.sleep(120); continue
        st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                  adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=f"s15p31e109-767-fp8-{mode}", mode=mode)
        out.write_text(json.dumps(st, ensure_ascii=False, indent=1)); print(stamp, "만듦", st, flush=True); return
    print("시간 끝, 못 만듦", flush=True)


if __name__ == "__main__":
    main()
