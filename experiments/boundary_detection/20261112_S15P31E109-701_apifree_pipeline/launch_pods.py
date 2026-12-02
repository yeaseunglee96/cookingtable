"""포드 A(2B)·B(27B)를 재고가 생길 때까지 몇 분 간격으로 다시 만들어 본다(Runpod REST v1, 키는 사용자 환경 변수에서 읽고 출력하지 않는다).

python launch_pods.py <결과 json> [--minutes 200]
A: RTX 4090 → L4 → RTX 5090 순서(앞이 재고 있으면 앞). B: 80GB 이상, 시간당 8달러 이하.
만든 포드의 ID·GPU·시간당 가격을 결과 json에 적는다. 둘 다 만들거나 시간이 다 되면 끝난다.
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom")
PODS = {
    "a": dict(BASE, name="s15p31e109-701-a2b", gpuTypeIds=["NVIDIA GeForce RTX 4090", "NVIDIA L4", "NVIDIA GeForce RTX 5090"], containerDiskInGb=40,
              dockerStartCmd=["bash /workspace/s15p31e109-701-apifree/code/start_a.sh"], env={"LIMIT_MIN": "120"}),
    "b": dict(BASE, name="s15p31e109-701-b27", gpuTypeIds=["NVIDIA RTX PRO 6000 Blackwell Server Edition", "NVIDIA RTX PRO 6000 Blackwell Workstation Edition",
                                                            "NVIDIA H100 80GB HBM3", "NVIDIA H100 PCIe", "NVIDIA H100 NVL", "NVIDIA A100 80GB PCIe",
                                                            "NVIDIA A100-SXM4-80GB", "NVIDIA H200", "NVIDIA H200 NVL", "NVIDIA B200"], containerDiskInGb=120,
              dockerStartCmd=["bash /workspace/s15p31e109-701-apifree/code/start_b.sh"], env={"LIMIT_MIN": "150"}),
}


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
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[3]) if len(sys.argv) > 3 else 200
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and not all(k in st for k in PODS):
        for k, body in PODS.items():
            if k in st:
                continue
            p, err = create(body)
            stamp = time.strftime("%H:%M:%S")
            if p:
                st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                             adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=body["name"])
                out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
                print(stamp, k, "만듦", st[k], flush=True)
            else:
                print(stamp, k, "실패", err, flush=True)
        if not all(k in st for k in PODS):
            time.sleep(120)
    print("끝", st, flush=True)


if __name__ == "__main__":
    main()
