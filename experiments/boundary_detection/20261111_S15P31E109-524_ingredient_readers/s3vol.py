"""Runpod 네트워크 볼륨(S3 API) 올리기·내리기·목록. 키는 Windows 사용자 환경 변수에서만 읽고 출력하지 않는다.
python s3vol.py ls <접두> | put <로컬> <키> | get <키> <로컬>"""
import sys, winreg, boto3
from botocore.config import Config
def env(n):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        return winreg.QueryValueEx(k, n)[0]
B = "f1fzlowvs2"
s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"),
                  aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 5}))
if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "ls":
        kw = dict(Bucket=B, Prefix=sys.argv[2], Delimiter="/")
        while True:
            r = s3.list_objects_v2(**kw)
            for p in r.get("CommonPrefixes", []): print("DIR ", p["Prefix"])
            for o in r.get("Contents", []): print(f"{o['Size']:>14} {o['Key']}")
            if not r.get("IsTruncated"): break
            kw["ContinuationToken"] = r["NextContinuationToken"]
    elif cmd == "put": s3.upload_file(sys.argv[2], B, sys.argv[3]); print("ok", sys.argv[3])
    elif cmd == "get": s3.download_file(B, sys.argv[2], sys.argv[3]); print("ok", sys.argv[3])
