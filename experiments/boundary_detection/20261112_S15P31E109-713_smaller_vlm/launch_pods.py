"""마디 4-13 포드 둘을 재고가 생길 때까지 2분 간격으로 만들어 본다(Runpod REST v1, 키는 사용자 환경 변수에서 읽고 출력하지 않는다).

python launch_pods.py <결과 json> [--minutes 180]
a(Qwen3.5-9B, Qwen3-VL-8B, 둘 다 20GB 안팎): 시간당 2달러 이하 GPU(RTX 5090 → L40S → RTX 6000 Ada → A40 → RTX PRO 4500 순).
b(Gemma 4 26B-A4B, 가중치 51.6GB라 80GB급 필요): A100 80GB(2달러 이하)만.
  23:25 고침(조율 세션이 전한 사용자 규칙 23:20): 2달러 넘는 GPU는 마디 4-11이 GPU별 편당 비용을 장부에 적어 더 싸다고 나오기 전에는
  쓰지 않는다. 그래서 처음 넣었던 RTX PRO 6000(시간당 2.49달러) 대안을 뺐다(만든 적 없음).
만든 포드의 ID·GPU·시간당 가격을 결과 json에 적는다. 둘 다 만들거나 시간이 다 되면 끝난다.
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
H = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"}
S = "bash /workspace/s15p31e109-713-smallvlm/code/start_s.sh"
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", dockerStartCmd=[S])
A = dict(BASE, name="s15p31e109-713-a-q9vl8", containerDiskInGb=90, env={"LIMIT_MIN": "180", "MODELS": "q9 qvl8", "TAG": "a"},
         gpuTypeIds=["NVIDIA GeForce RTX 5090", "NVIDIA L40S", "NVIDIA RTX 6000 Ada Generation", "NVIDIA A40", "NVIDIA RTX PRO 4500 Blackwell"])
B_CHEAP = dict(BASE, name="s15p31e109-713-b-g26", containerDiskInGb=110, env={"LIMIT_MIN": "150", "MODELS": "g26", "TAG": "b"},
               gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"])
B_PRO = dict(B_CHEAP, gpuTypeIds=["NVIDIA RTX PRO 6000 Blackwell Server Edition", "NVIDIA RTX PRO 6000 Blackwell Workstation Edition"])


def req(method, url, body=None):
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method=method, headers=H)
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.loads(x.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def expensive_running():
    pods, err = req("GET", "https://rest.runpod.io/v1/pods")
    if pods is None:
        return ["조회 실패 " + err]
    return [f"{p.get('name')} {p.get('costPerHr')}" for p in pods if (p.get("desiredStatus") == "RUNNING" and float(p.get("costPerHr") or 0) > 2)]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[3]) if len(sys.argv) > 3 else 180
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and not all(k in st for k in ("a", "b")):
        for k in ("a", "b"):
            if k in st:
                continue
            bodies = [A] if k == "a" else [B_CHEAP]
            for body in bodies:
                stamp = time.strftime("%H:%M:%S")
                if body is B_PRO:
                    busy = expensive_running()
                    if busy:
                        print(stamp, k, "2달러 초과 포드가 돌고 있어 PRO 6000 보류:", busy, flush=True); continue
                p, err = req("POST", "https://rest.runpod.io/v1/pods", body)
                if p:
                    st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                                 adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, name=body["name"], models=body["env"]["MODELS"])
                    out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
                    print(stamp, k, "만듦", st[k], flush=True); break
                print(stamp, k, "실패", body["gpuTypeIds"][0], err, flush=True)
        if not all(k in st for k in ("a", "b")):
            time.sleep(120)
    print("끝", st, flush=True)


if __name__ == "__main__":
    main()
