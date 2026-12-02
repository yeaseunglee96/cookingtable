"""마디 4-20: 파일을 Runpod 네트워크 볼륨(f1fzlowvs2, S3 호환 API)에 올리고 크기·SHA-256을 다시 받아 확인한다(잠금 묶음 2 s3up.py와 같은 방법).
키는 Windows 사용자 환경 변수에서만 읽고 출력하지 않는다. 셸 스크립트(.sh)는 CRLF를 LF로 바꿔 올린다.
python s3put727.py [--delete] [--log <jsonl>] <로컬 파일> <볼륨 키> [<로컬 파일> <볼륨 키> ...]
--delete: 확인이 맞으면 로컬 사본을 지운다.
"""
import hashlib, json, pathlib, sys, tempfile, winreg
import boto3
from botocore.config import Config
from boto3.s3.transfer import TransferConfig

B = "f1fzlowvs2"


def env(n):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        return winreg.QueryValueEx(k, n)[0]


s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                  aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 5}))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def put(p, key, delete, log):
    p = pathlib.Path(p); src = p
    if p.suffix == ".sh":
        t = pathlib.Path(tempfile.mkdtemp()) / p.name; t.write_bytes(p.read_bytes().replace(b"\r\n", b"\n")); src = t
    want = sha(src)
    for attempt in range(5):
        try:
            s3.upload_file(str(src), B, key, Config=TransferConfig(max_concurrency=2 if attempt else 10)); break
        except Exception as e:
            print("retry", attempt, key, str(e)[:150], flush=True)
            if attempt == 4:
                raise
    size = s3.head_object(Bucket=B, Key=key)["ContentLength"]
    h = hashlib.sha256(); body = s3.get_object(Bucket=B, Key=key)["Body"]
    for c in iter(lambda: body.read(1 << 20), b""):
        h.update(c)
    ok = size == src.stat().st_size and h.hexdigest() == want
    rec = dict(key=f"s3://{B}/{key}", bytes=size, sha256=want, ok=ok, local=str(p), deleted=bool(ok and delete))
    print(json.dumps(rec, ensure_ascii=False), flush=True)
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if ok and delete:
        p.unlink()
    return ok


def main():
    a = sys.argv[1:]; delete = "--delete" in a; a = [x for x in a if x != "--delete"]
    log = None
    if "--log" in a:
        i = a.index("--log"); log = a[i + 1]; a = a[:i] + a[i + 2:]
    if "--list" in a:   # 줄마다 로컬 파일과 볼륨 키가 번갈아 적힌 파일(명령 줄이 너무 길 때)
        i = a.index("--list"); a = [x.strip() for x in pathlib.Path(a[i + 1]).read_text(encoding="utf-8").splitlines() if x.strip()]
    bad = [k for p, k in zip(a[0::2], a[1::2]) if not put(p, k, delete, log)]
    print("failed", bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
