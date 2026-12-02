"""볼륨 s15p31e109-711-27b-quant/<포드>/를 runs/20261112_run1/<포드>/로 내려받는다(키는 사용자 환경 변수에서만 읽는다). python pull.py <포드>..."""
import pathlib, sys, winreg, boto3
env = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"))
ME = pathlib.Path(__file__).resolve().parent / "runs/20261112_run1"
for pod in sys.argv[1:]:
    kw = dict(Bucket="f1fzlowvs2", Prefix=f"s15p31e109-711-27b-quant/{pod}/"); n = 0
    while True:
        r = s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            rel = o["Key"][len("s15p31e109-711-27b-quant/"):]
            d = ME / rel; d.parent.mkdir(parents=True, exist_ok=True); s3.download_file("f1fzlowvs2", o["Key"], str(d)); n += 1
        if not r.get("IsTruncated"): break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    print(pod, n, "files")
