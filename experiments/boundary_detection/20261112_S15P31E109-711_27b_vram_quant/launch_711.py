"""마디 4-11 포드를 재고가 생길 때까지 2분마다 다시 만들어 본다(Runpod REST v1, 키는 사용자 환경 변수에서 읽고 출력하지 않는다).

python launch_711.py <결과 json> <포드 이름표,...> [--minutes 90]
포드마다 GPU 후보를 싼 쪽부터 적었다(앞이 재고 있으면 앞). 시간당 2달러를 넘는 후보(HIGH)는
지금 계정에 시간당 2달러를 넘는 다른 포드가 돌고 있지 않을 때만 시도한다(사용자 지시 2026-11-12 22:50).
만든 포드의 ID·GPU·시간당 가격을 결과 json에 적는다.
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", dockerStartCmd=["bash /workspace/s15p31e109-711-27b-quant/code/start.sh"])
PODS = {
    # 80GB 이상: bf16 메모리 재기 + FP8 + 공식 4비트(GPTQ-Int4, 28GB라 32GB에는 빠듯)
    "big": dict(gpu=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
                high=[],  # 23:10 조율 세션 정정: 시간당 2달러 넘는 포드는 새로 만들지 않는다
                disk=200, plan="bf16:mem,fp8:mem,fp8:full,gptq4:mem,gptq4:full", limit=240),
    # 24GB급 먼저, 없으면 32GB급: AWQ 4비트 + FP8이 들어가는지
    "small": dict(gpu=["NVIDIA RTX A5000", "NVIDIA GeForce RTX 3090", "NVIDIA RTX PRO 4000 Blackwell", "NVIDIA L4", "NVIDIA GeForce RTX 4090",
                       "NVIDIA RTX PRO 4500 Blackwell", "NVIDIA GeForce RTX 5090"], high=[],
                  disk=100, plan="awq4:mem,awq4:full,fp8:fit,fp8:fullif", limit=210),
    # 32GB급만: small이 24GB를 잡았을 때 AWQ 4비트를 32GB에서도 잰다
    "s32": dict(gpu=["NVIDIA RTX PRO 4500 Blackwell", "NVIDIA GeForce RTX 5090"], high=[],
                disk=100, plan="awq4:mem,awq4:full", limit=150),
    # 48GB급: FP8
    "q8": dict(gpu=["NVIDIA RTX A6000", "NVIDIA A40", "NVIDIA L40", "NVIDIA RTX PRO 5000 Blackwell", "NVIDIA RTX 6000 Ada Generation", "NVIDIA L40S",
                    "NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"], high=[],
               disk=120, plan="fp8:mem,fp8:full,gptq4:mem,gptq4:full", limit=240),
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


def other_high_running():
    pods, err = api("GET", "/pods")
    if err:
        return True, err
    hi = [(p.get("name"), p.get("costPerHr")) for p in pods if float(p.get("costPerHr") or 0) > 2 and p.get("desiredStatus") == "RUNNING"]
    return bool(hi), hi


def body(k, gpus):
    c = PODS[k]
    return dict(BASE, name=f"s15p31e109-711-{k}", gpuTypeIds=gpus, containerDiskInGb=c["disk"],
                env={"POD": k, "PLAN": c["plan"], "LIMIT_MIN": str(c["limit"])})


def main():
    out = pathlib.Path(sys.argv[1]); keys = sys.argv[2].split(","); mins = float(sys.argv[4]) if len(sys.argv) > 4 else 90
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and not all(k in st for k in keys):
        for k in keys:
            if k in st:
                continue
            tries = [PODS[k]["gpu"]]
            if PODS[k]["high"]:
                busy, who = other_high_running()
                print(time.strftime("%H:%M:%S"), k, "2달러 넘는 다른 포드", who, flush=True)
                if not busy:
                    tries.append(PODS[k]["high"])
            for g in tries:
                p, err = api("POST", "/pods", body(k, g))
                stamp = time.strftime("%H:%M:%S")
                if p:
                    st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                                 adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=f"s15p31e109-711-{k}", plan=PODS[k]["plan"])
                    out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
                    print(stamp, k, "만듦", st[k], flush=True)
                    break
                print(stamp, k, "실패", err, flush=True)
        if not all(k in st for k in keys):
            time.sleep(120)
    print("끝", st, flush=True)


if __name__ == "__main__":
    main()
