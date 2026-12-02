"""볼륨에 s15p31e109-724-9b-load/<키>가 있으면 0으로 끝난다(키는 사용자 환경 변수에서만 읽는다)."""
import sys, winreg, boto3
env = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"))
r = s3.list_objects_v2(Bucket="f1fzlowvs2", Prefix="s15p31e109-724-9b-load/" + sys.argv[1], MaxKeys=1)
sys.exit(0 if r.get("KeyCount", 0) else 1)
