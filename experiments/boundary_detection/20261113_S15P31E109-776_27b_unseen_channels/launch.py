"""Create one bounded Runpod for the predeclared 59-clip agreement run.

The API key stays in the Windows user environment. This script prints only
pod identity, price, and status, never credentials.
"""

import json
import pathlib
import sys
import time
import urllib.error
import urllib.request
import winreg

HERE = pathlib.Path(__file__).resolve().parent
NAME = "s15p31e109-776-27b-unseen"
MAX_PER_HR = 2.20
LIMIT_MIN = 150
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
    KEY = winreg.QueryValueEx(env, "RUNPOD_API_KEY")[0]


def request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("https://rest.runpod.io/v1/" + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "research-776/1"})
    with urllib.request.urlopen(req, timeout=60) as response:
        raw = response.read()
        return json.loads(raw) if raw else {}


def main():
    pods = request("GET", "pods")
    active = [p for p in pods if p.get("name") == NAME]
    if active:
        raise SystemExit("같은 마디 포드가 이미 있음: " + ", ".join(str(p.get("id")) for p in active))
    b = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"],
             imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404",
             gpuCount=1, networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace",
             dockerEntrypoint=["/bin/bash", "-c"], ports=[], gpuTypePriority="custom",
             name=NAME, gpuTypeIds=["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"],
             containerDiskInGb=200,
             dockerStartCmd=["bash /workspace/s15p31e109-776-27b-unseen/code/start.sh"],
             env={"LIMIT_MIN": str(LIMIT_MIN)})
    try:
        p = request("POST", "pods", b)
    except urllib.error.HTTPError as error:
        print("생성 실패", error.code, error.read().decode()[:220])
        return 2
    price = float(p.get("costPerHr") or 999)
    if price > MAX_PER_HR:
        request("DELETE", "pods/" + p["id"])
        raise SystemExit(f"시간당 {price}달러로 상한 {MAX_PER_HR}달러 초과, 즉시 삭제")
    record = dict(id=p.get("id"), name=NAME, cost_per_hr=price,
                  gpu=(p.get("machine") or {}).get("gpuTypeId"),
                  created_epoch=time.time(), limit_min=LIMIT_MIN,
                  max_cost_usd=round(price * LIMIT_MIN / 60, 2))
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "pod.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
