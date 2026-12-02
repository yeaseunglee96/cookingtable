"""볼륨 s15p31e109-767-27b-fp8/의 결과·기록을 runs/20261113_run1/로 받는다(759 fetch.py에서 경로만 바꿈. .log는 저장소 규칙상 받아도 커밋하지 않음).
python fetch.py"""
import pathlib, s3io
ME = pathlib.Path(__file__).resolve().parent; OUT = ME / "runs/20261113_run1"; P = "s15p31e109-767-27b-fp8/"
r = s3io.S3.get_paginator("list_objects_v2")
for page in r.paginate(Bucket=s3io.B, Prefix=P):
    for o in page.get("Contents", []):
        k = o["Key"][len(P):]
        if k.startswith("code/"):
            continue
        d = OUT / k; d.parent.mkdir(parents=True, exist_ok=True); s3io.S3.download_file(s3io.B, o["Key"], str(d))
print("받음", sum(1 for _ in OUT.rglob("*") if _.is_file()))
