"""볼륨 f1fzlowvs2(EU-RO-1) S3 주고받기. 키는 사용자 환경 변수에서 읽고 출력하지 않는다.
python s3io.py ls <prefix> | put <로컬 파일> <키> | get <키> <로컬 파일> | putcode <로컬 폴더> <키 prefix>
putcode는 .sh/.py/.txt의 CRLF를 LF로 바꿔 올린다(4-7에서 CRLF .sh 때문에 포드가 재시작만 했다).
"""
import pathlib, sys, winreg
import boto3

E = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
S3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                  aws_access_key_id=E("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=E("RUNPOD_S3_SECRET_KEY"))
B = "f1fzlowvs2"


def ls(prefix):
    tok = None
    while True:
        kw = dict(Bucket=B, Prefix=prefix, MaxKeys=1000)
        if tok:
            kw["ContinuationToken"] = tok
        r = S3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            print(o["Size"], o["Key"])
        if not r.get("IsTruncated"):
            break
        tok = r["NextContinuationToken"]


def main():
    c = sys.argv[1]
    if c == "ls":
        ls(sys.argv[2])
    elif c == "put":
        S3.upload_file(sys.argv[2], B, sys.argv[3])
    elif c == "get":
        pathlib.Path(sys.argv[3]).parent.mkdir(parents=True, exist_ok=True); S3.download_file(B, sys.argv[2], sys.argv[3])
    elif c == "putcode":
        root = pathlib.Path(sys.argv[2])
        for f in sorted(root.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                b = f.read_bytes()
                if f.suffix in (".sh", ".py", ".txt"):
                    b = b.replace(b"\r\n", b"\n")
                k = sys.argv[3].rstrip("/") + "/" + f.relative_to(root).as_posix()
                S3.put_object(Bucket=B, Key=k, Body=b); print("put", k, len(b), b"\r\n" in b)


if __name__ == "__main__":
    main()
