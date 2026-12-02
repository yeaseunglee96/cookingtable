"""871 A100 Pod 하나를 만든다(793 launch.py와 같은 틀, Runpod REST v1). 키는 사용자 환경 변수에서 읽고 출력하지 않는다.
시간당 2.2달러 이하 A100 80GB만(EU-RO-1, 볼륨 f1fzlowvs2 연결). 값이 넘으면 바로 지운다. 만든 뒤 PC 쪽 감시(guard.py)를 띄운다.
python launch.py <결과 json> [<시도 분, 기본 30>]
"""
import json, pathlib, subprocess, sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
ME = pathlib.Path(__file__).resolve().parent
import os
LIMIT_MIN = int(os.environ.get("LIMIT_MIN", "200"))   # run2(재평가)는 90
START = os.environ.get("START", "start.sh")
MAX_PER_HR = 2.2
BODY = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[],
            gpuTypePriority="custom", name="s15p31e109-871-grouping-ft", gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
            containerDiskInGb=250, dockerStartCmd=["bash /workspace/s15p31e109-871-grouping-ft/code/" + START],
            env={"LIMIT_MIN": str(LIMIT_MIN), "TRAIN_MIN": "70", "EPOCHS": "2", "LR": "1e-4", "READ_N": "130"})


def req(method, url, body=None):
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method=method,
                               headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            t = x.read().decode()
            return (json.loads(t) if t else {}), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:300]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:300]


def main():
    out = pathlib.Path(sys.argv[1]); mins = float(sys.argv[2]) if len(sys.argv) > 2 else 30
    t_end = time.time() + mins * 60
    while time.time() < t_end:
        p, err = req("POST", "https://rest.runpod.io/v1/pods", BODY); stamp = time.strftime("%H:%M:%S")
        if p and float(p.get("costPerHr") or 99) > MAX_PER_HR:
            print(stamp, "값이 상한을 넘어 바로 지움", p.get("id"), p.get("costPerHr"), req("DELETE", f"https://rest.runpod.io/v1/pods/{p.get('id')}"), flush=True)
            return
        if p:
            deadline = time.time() + LIMIT_MIN * 60
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      data_center=(p.get("machine") or {}).get("dataCenterId"), created_local=stamp, created_epoch=time.time(),
                      deadline_epoch=deadline, name=BODY["name"], env=BODY["env"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
            print(stamp, "만듦", st, flush=True)
            return
        print(stamp, "실패", err, flush=True); time.sleep(90)
    print("시간 끝, 못 만듦", flush=True)


if __name__ == "__main__":
    main()
