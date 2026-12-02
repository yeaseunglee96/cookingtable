"""마디 4-16 포드 둘을 재고가 생길 때까지 2분 간격으로 만들어 본다(Runpod REST v1, 키는 사용자 환경 변수에서 읽고 출력하지 않는다).

python launch_pods.py <결과 json> [--minutes 180]
t(학습, Qwen3.5-9B LoRA): 시간당 2달러 이하에서 A100 80GB → L40S → RTX 6000 Ada → A40 → RTX A6000 → (01:45 더함) RTX 5090·RTX PRO 4500 32GB.
e(채점): 4-13의 9B와 같은 RTX PRO 4500 32GB(0.72달러)를 먼저. 없으면 RTX 5090 → L40S(시간 비교의 한계로 적는다).
시간당 2달러를 넘는 GPU는 쓰지 않는다(사용자 규칙 2026-11-12 23:20, 마디 4-11의 편당 비용 근거가 나오기 전).
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
H = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"}
S = "bash /workspace/s15p31e109-723-9b-distill/code/start_{}.sh"
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom")
PODS = {
    "t": dict(BASE, name="s15p31e109-723-t-train9b", containerDiskInGb=90, env={"LIMIT_MIN": "180", "TRAIN_MIN": "120"}, dockerStartCmd=[S.format("t")],
              gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB", "NVIDIA L40S", "NVIDIA RTX 6000 Ada Generation", "NVIDIA A40", "NVIDIA RTX A6000",
                          "NVIDIA GeForce RTX 5090", "NVIDIA RTX PRO 4500 Blackwell"]),
    "e": dict(BASE, name="s15p31e109-723-e-eval9b", containerDiskInGb=80, env={"LIMIT_MIN": "270"}, dockerStartCmd=[S.format("e")],
              gpuTypeIds=["NVIDIA RTX PRO 4500 Blackwell", "NVIDIA GeForce RTX 5090", "NVIDIA L40S"]),
}


def req(method, url, body=None):
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method=method, headers=H)
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.loads(x.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[3]) if len(sys.argv) > 3 else 180
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and not all(k in st for k in PODS):
        for k, body in PODS.items():
            if k in st:
                continue
            stamp = time.strftime("%H:%M:%S")
            p, err = req("POST", "https://rest.runpod.io/v1/pods", body)
            if p:
                st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                             adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=body["name"])
                if float(st[k]["cost_per_hr"] or 0) > 2:
                    print(stamp, k, "시간당 2달러 초과 — 지운다", st[k], flush=True); req("DELETE", f"https://rest.runpod.io/v1/pods/{p.get('id')}"); st.pop(k); continue
                out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
                print(stamp, k, "made", st[k], flush=True)
            else:
                print(stamp, k, "fail", err, flush=True)
        if not all(k in st for k in PODS):
            time.sleep(120)
    print("end", st, flush=True)


if __name__ == "__main__":
    main()
