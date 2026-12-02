"""볼륨의 포드 기록을 본다: python peek.py <포드> [파일, 기본 logs/timings.tsv] (키는 사용자 환경 변수에서만 읽는다)"""
import io, sys, winreg, boto3
from botocore.config import Config
env = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"),
                  aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 3}))
k = f"s15p31e109-711-27b-quant/{sys.argv[1]}/" + (sys.argv[2] if len(sys.argv) > 2 else "logs/timings.tsv")
b = io.BytesIO()
try:
    s3.download_fileobj("f1fzlowvs2", k, b); sys.stdout.buffer.write(b.getvalue()[-6000:])
except Exception as e:
    print("없음", k, type(e).__name__)
