"""마디 4-18 포드 A 또는 B를 재고가 생길 때까지 2분마다 다시 만들어 본다(4-7 launch_pods.py와 같은 틀, Runpod REST v1).
키는 사용자 환경 변수에서 읽고 출력하지 않는다. A: A100 80GB(PCIe 먼저). B: 32GB 이상·시간당 2달러 이하에서 싼 순서.
python launch725.py a|b <결과 json> [--minutes 240]
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[], gpuTypePriority="custom")
PODS = {
    "a": dict(BASE, name="s15p31e109-725-a-merge-fp8", gpuTypeIds=["NVIDIA A100 80GB PCIe"], containerDiskInGb=200,
              dockerStartCmd=["bash /workspace/s15p31e109-725-27b-distill-quant/code/start_a.sh"], env={"LIMIT_MIN": "180"}),
    "b": dict(BASE, name="s15p31e109-725-b-w4", gpuTypeIds=["NVIDIA RTX A6000", "NVIDIA A40", "NVIDIA RTX PRO 4500 Blackwell", "NVIDIA L40", "NVIDIA GeForce RTX 5090"],
              containerDiskInGb=80, dockerStartCmd=["bash /workspace/s15p31e109-725-27b-distill-quant/code/start_b.sh"], env={"LIMIT_MIN": "120"}),
}
# 05:30 고침: A100 재고가 없어 48GB급 싼 GPU 두 대로 길을 나눈다(PREREG "고친 기록")
G48 = ["NVIDIA RTX A6000", "NVIDIA A40", "NVIDIA L40", "NVIDIA RTX PRO 5000 Blackwell", "NVIDIA RTX 6000 Ada Generation", "NVIDIA L40S", "NVIDIA A100 80GB PCIe"]
for k, gl in (("fp8", G48), ("w4", G48 + ["NVIDIA RTX PRO 4500 Blackwell", "NVIDIA GeForce RTX 5090"])):
    PODS[k] = dict(BASE, name=f"s15p31e109-725-{k}", gpuTypeIds=gl, containerDiskInGb=120,
                   dockerStartCmd=["bash /workspace/s15p31e109-725-27b-distill-quant/code/start_c.sh"], env={"LIMIT_MIN": "180", "QPATH": k})
BODY = PODS[sys.argv[1]]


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


def delete(pid):
    req = urllib.request.Request(f"https://rest.runpod.io/v1/pods/{pid}", method="DELETE", headers={"Authorization": "Bearer " + KEY, "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except Exception as e:
        return f"{type(e).__name__}: {e}"[:200]


MAX_PER_HR = 2.0   # 시간당 2달러를 넘는 포드는 만들자마자 지우고 다시 시도한다(04:00 A100 SXM이 2.19달러로 잡힌 일 뒤 추가)


def main():
    out = pathlib.Path(sys.argv[2]); mins = float(sys.argv[4]) if len(sys.argv) > 4 else 240
    t_end = time.time() + mins * 60
    while time.time() < t_end:
        p, err = create(BODY); stamp = time.strftime("%H:%M:%S")
        if p and (p.get("costPerHr") or 0) > MAX_PER_HR:
            print(stamp, "가격 초과로 지움", p.get("id"), p.get("costPerHr"), delete(p.get("id")), flush=True); time.sleep(120); continue
        if p:
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=BODY["name"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1)); print(stamp, "만듦", st, flush=True); return
        print(stamp, "실패", err, flush=True); time.sleep(120)
    print("시간 끝, 못 만듦", flush=True)


if __name__ == "__main__":
    main()
