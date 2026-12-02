"""pod/ 아래 파일을 볼륨 s15p31e109-711-27b-quant/code/에 올린다(.sh·.py는 LF 줄 끝으로 바꿔 올리고 다시 내려받아 CR이 없는지 확인).
키는 사용자 환경 변수에서만 읽고 출력하지 않는다(s3vol.py와 같은 방식)."""
import io, pathlib, winreg, boto3
from botocore.config import Config
env = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"),
                  aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 5}))
B, PRE, ME = "f1fzlowvs2", "s15p31e109-711-27b-quant/code/", pathlib.Path(__file__).resolve().parent / "pod"
for f in sorted(p for p in ME.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
    b = f.read_bytes()
    if f.suffix in (".sh", ".py"):
        b = b.replace(b"\r\n", b"\n")
    key = PRE + f.relative_to(ME).as_posix()
    s3.put_object(Bucket=B, Key=key, Body=b)
    back = io.BytesIO(); s3.download_fileobj(B, key, back)
    print(key, len(b), "같음" if back.getvalue() == b else "다름!", "CR있음!" if f.suffix in (".sh", ".py") and b"\r" in back.getvalue() else "")
