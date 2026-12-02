"""마디 4-23(S15P31E109-745) 서빙 포드 하나를 재고가 생길 때까지 2분마다 다시 만들어 본다.
731 launch.py·701 launch_pods.py와 같은 틀(Runpod REST v1, EU-RO-1, 볼륨 f1fzlowvs2). Runpod 키는 사용자 환경 변수에서 읽고 출력하지 않는다.
GPU: 80GB급 가운데 아래 순서(싼 것부터). 만들어진 포드가 시간당 2.2달러를 넘으면 바로 지운다(사용자 포드 값 규칙, 11/13).
포트: 8000/http(Runpod HTTPS 프록시, 100초 제한) + 8001/tcp(공개 IP 직통, 포드 안 tcp_relay.py가 8000으로 넘김).
서버 인증 키: --key-file(Git 밖)에 없으면 이 PC에서 무작위로 만들어 그 파일에만 쓴다. 화면·로그에 쓰지 않고 포드 환경 변수 SERVE_API_KEY로만 넘긴다.

python launch_serve.py up   --key-file <키 파일> --limit-min 120 --out <결과 json> [--try-min 30]
python launch_serve.py info --out <결과 json>     # 포드 상태·공개 IP·8001 바깥 포트를 결과 json에 덧붙인다
"""
import argparse, json, pathlib, secrets, sys, time, urllib.error, urllib.request, winreg

HERE = pathlib.Path(__file__).resolve().parent
ENV = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
NAME, VOL_DIR = "s15p31e109-745-serve", "s15p31e109-745-27b-serve"
GPUS = ["NVIDIA A100 80GB PCIe", "NVIDIA A100-SXM4-80GB", "NVIDIA H100 PCIe", "NVIDIA H100 NVL", "NVIDIA H100 80GB HBM3"]
MAX_PER_HR = 2.2


def api(method, path, body=None):
    req = urllib.request.Request("https://rest.runpod.io/v1" + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"Authorization": "Bearer " + ENV("RUNPOD_API_KEY"), "Content-Type": "application/json", "User-Agent": "pod-launcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            return (json.loads(t) if t.strip() else {}), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code} {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]


def s3():
    import boto3
    return boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                        aws_access_key_id=ENV("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=ENV("RUNPOD_S3_SECRET_KEY"))


def upload_code():
    c = s3()
    for f in ["start_serve.sh", "merge27.py", "tcp_relay.py"]:
        b = (HERE / "pod" / f).read_bytes().replace(b"\r\n", b"\n")
        c.put_object(Bucket="f1fzlowvs2", Key=f"{VOL_DIR}/code/{f}", Body=b)
    try:
        c.delete_object(Bucket="f1fzlowvs2", Key=f"{VOL_DIR}/READY")   # 지난 실행의 준비 표시가 남지 않게
    except Exception:
        pass


def up(a):
    kf = pathlib.Path(a.key_file)
    if not kf.exists():
        kf.parent.mkdir(parents=True, exist_ok=True); kf.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    key = kf.read_text(encoding="utf-8").strip()
    upload_code(); print("코드 올림", flush=True)
    body = dict(cloudType="SECURE", dataCenterIds=["EU-RO-1"], imageName="runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", gpuCount=1,
                networkVolumeId="f1fzlowvs2", volumeMountPath="/workspace", dockerEntrypoint=["/bin/bash", "-c"], ports=["8000/http", "8001/tcp"],
                supportPublicIp=True, gpuTypePriority="custom", name=NAME, gpuTypeIds=GPUS, containerDiskInGb=200,
                dockerStartCmd=[f"bash /workspace/{VOL_DIR}/code/start_serve.sh"],
                env={"LIMIT_MIN": str(int(a.limit_min)), "SERVE_API_KEY": key, "SERVE_TRY": a.serve_try, "RUN_TAG": a.run_tag})
    t_end = time.time() + a.try_min * 60
    while time.time() < t_end:
        p, err = api("POST", "/pods", body); stamp = time.strftime("%H:%M:%S")
        if p and float(p.get("costPerHr") or 0) > MAX_PER_HR:
            _, e2 = api("DELETE", f"/pods/{p.get('id')}")
            print(stamp, "2.2달러 넘어 바로 지움", p.get("id"), p.get("costPerHr"), e2 or "", flush=True); time.sleep(120); continue
        if p:
            st = dict(id=p.get("id"), gpu=(p.get("machine") or {}).get("gpuTypeId") or p.get("gpu"), cost_per_hr=p.get("costPerHr"),
                      adjusted_cost_per_hr=p.get("adjustedCostPerHr"), created=stamp, created_epoch=int(time.time()), name=NAME,
                      limit_min=int(a.limit_min), proxy_url=f"https://{p.get('id')}-8000.proxy.runpod.net/v1")
            pathlib.Path(a.out).write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
            print(stamp, "만듦", st, flush=True); return 0
        print(stamp, "실패", err, flush=True); time.sleep(120)
    print("시간 끝, 못 만듦", flush=True); return 1


def info(a):
    out = pathlib.Path(a.out); st = json.loads(out.read_text(encoding="utf-8"))
    p, err = api("GET", f"/pods/{st['id']}")
    if not p:
        print("조회 실패", err); return 1
    pm = p.get("portMappings") or {}
    st.update(status=p.get("desiredStatus"), public_ip=p.get("publicIp"), port_8001=pm.get("8001") or pm.get(8001),
              gpu=(p.get("machine") or {}).get("gpuTypeId") or st.get("gpu"), cost_per_hr=p.get("costPerHr") or st.get("cost_per_hr"))
    if st.get("public_ip") and st.get("port_8001"):
        st["tcp_url"] = f"http://{st['public_ip']}:{st['port_8001']}/v1"
    out.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8"); print(json.dumps(st, ensure_ascii=False)); return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["up", "info"]); ap.add_argument("--out", required=True)
    ap.add_argument("--key-file"); ap.add_argument("--limit-min", type=float, default=120); ap.add_argument("--try-min", type=float, default=30)
    ap.add_argument("--serve-try", default="40:131072 16:65536"); ap.add_argument("--run-tag", default="")   # 사진한도:최대길이 큰 것부터
    a = ap.parse_args()
    if a.cmd == "up" and a.limit_min > 185:   # 조율 세션 15:10 지시: 18:10 KST 삭제, 최대 185분
        sys.exit("LIMIT_MIN은 185분 이하")
    sys.exit(up(a) if a.cmd == "up" else info(a))
