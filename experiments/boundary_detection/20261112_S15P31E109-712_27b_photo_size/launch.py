"""마디 4-12 포드 올리기·감시(PC에서 실행). Runpod 키와 S3 키는 사용자 환경 변수에서 읽고 출력하지 않는다.

python launch.py upload            : pod/ 코드를 볼륨 s15p31e109-712-27b-photo/code/에 LF 줄 끝으로 올리고 다시 받아 확인
python launch.py run <pods.json> [분] : 2분마다 포드 만들기를 시도한다(4-7 launch_pods.py와 같은 REST, EU-RO-1, 볼륨 f1fzlowvs2)
   - 먼저 A100 80GB(PCIe·SXM, 시간당 1.79달러). 2달러 이하라 다른 세션 포드와 나란히 돌려도 된다(사용자 규칙 22:50).
   - 시간당 2달러를 넘는 GPU는 쓰지 않는다(조율 세션 23:05 정정). 목록: A100 80GB PCIe·SXM(1.79)만. RTX PRO 6000 계열은 마디 4-11 중간 값(23:40)에서 27B 출력이 A100의 약 1/4 속도라 뺀다.
   - 내 포드는 최대 3개, 세 길이 모두 잡히면(볼륨 claim_<길>) 그만 만든다.
python launch.py status            : 볼륨의 claim·DONE·결과 수·포드 시각 기록 보기
"""
import json, pathlib, sys, time, urllib.request, urllib.error, winreg

ENV = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
HERE = pathlib.Path(__file__).resolve().parent
B, P = "f1fzlowvs2", "s15p31e109-712-27b-photo/"
VARIANTS = ("g6", "s1", "g4")
ORDERS = ["g6 s1 g4", "s1 g4 g6", "g4 g6 s1"]
A100 = ["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB"]
MAX_PRICE = 2.0
BASE = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
            networkVolumeId=B, volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=[], gpuTypePriority="custom",
            containerDiskInGb=120, dockerStartCmd=["bash /workspace/s15p31e109-712-27b-photo/code/start.sh"])


def s3():
    import boto3
    return boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                        aws_access_key_id=ENV("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=ENV("RUNPOD_S3_SECRET_KEY"))


def keys(prefix):
    c = s3(); kw = dict(Bucket=B, Prefix=P + prefix); out = []
    while True:
        r = c.list_objects_v2(**kw); out += [o["Key"] for o in r.get("Contents", [])]
        if not r.get("IsTruncated"):
            return out
        kw["ContinuationToken"] = r["NextContinuationToken"]


def upload():
    c = s3(); n = 0
    for f in sorted((HERE / "pod").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            b = f.read_bytes().replace(b"\r\n", b"\n"); k = P + "code/" + f.relative_to(HERE / "pod").as_posix()
            c.put_object(Bucket=B, Key=k, Body=b)
            back = c.get_object(Bucket=B, Key=k)["Body"].read()
            assert back == b and b"\r" not in back, k
            n += 1; print("올림", k, len(b))
    print("파일", n)


def rest(method, path, body=None):
    req = urllib.request.Request("https://rest.runpod.io/v1" + path, data=json.dumps(body).encode() if body else None, method=method,
                                 headers={"Authorization": "Bearer " + ENV("RUNPOD_API_KEY"), "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode() or "null"), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def claimed():
    return {v for v in VARIANTS if keys(f"claim_{v}/")}


def run(out, mins):
    st = json.loads(out.read_text()) if out.exists() else {}
    t_end = time.time() + mins * 60
    while time.time() < t_end and len(st) < 3:
        cl = claimed()
        if len(cl) == len(VARIANTS):
            print("세 길 모두 잡힘, 그만 만든다", flush=True); break
        k = f"p{len(st) + 1}"
        body = dict(BASE, name=f"s15p31e109-712-27b-photo-{k}", gpuTypeIds=A100,
                    env={"LIMIT_MIN": "210", "POD_TAG": k, "ORDER": ORDERS[len(st) % 3]})
        p, err = rest("POST", "/pods", body)
        stamp = time.strftime("%H:%M:%S")
        if p:
            st[k] = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                         created=stamp, created_unix=time.time(), name=body["name"], order=body["env"]["ORDER"])
            out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
            print(stamp, k, "만듦", st[k], flush=True)
            if (p.get("costPerHr") or 0) > MAX_PRICE:
                rest("DELETE", f"/pods/{p.get('id')}"); print("2달러 넘는 값이라 바로 지움", p.get("id"), flush=True); del st[k]
                out.write_text(json.dumps(st, ensure_ascii=False, indent=1))
            time.sleep(60); continue
        print(stamp, k, "실패", err, flush=True)
        time.sleep(120)
    print("끝", st, flush=True)


def status():
    for v in VARIANTS:
        print(v, "claim", bool(keys(f"claim_{v}/")), "done", bool(keys(f"DONE_{v}")), "결과", len(keys(f"out/{v}/seq/")))
    c = s3()
    for k in keys("logs_"):
        if k.endswith("timings.tsv"):
            print(k, c.get_object(Bucket=B, Key=k)["Body"].read().decode()[-600:])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "upload":
        upload()
    elif cmd == "run":
        run(pathlib.Path(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else 120)
    else:
        status()
