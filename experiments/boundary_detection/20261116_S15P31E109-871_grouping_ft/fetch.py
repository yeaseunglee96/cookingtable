"""볼륨 s15p31e109-871-grouping-ft/의 out/·logs/(가중치 제외)를 runs/<run>/로 받는다. python fetch.py runs/<run>"""
import pathlib, sys
import s3io
dst = pathlib.Path(sys.argv[1]); P = "s15p31e109-871-grouping-ft/"; n = 0
for pre in ["out/", "logs/", "model_fp8/SHA256SUMS", "DONE"]:
    for page in s3io.S3.get_paginator("list_objects_v2").paginate(Bucket=s3io.B, Prefix=P + pre):
        for o in page.get("Contents", []):
            k = o["Key"]
            if k.endswith(".safetensors"):
                continue
            p = dst / k[len(P):]; p.parent.mkdir(parents=True, exist_ok=True)
            s3io.S3.download_file(s3io.B, k, str(p)); n += 1
print("받음", n)
