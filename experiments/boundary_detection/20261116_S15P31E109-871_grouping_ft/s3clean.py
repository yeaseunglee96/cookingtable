"""이 마디(871)가 run1에서 만든 볼륨 파일 중 잘린 FP8 복사본(model_fp8/)과 0바이트로 깨진 결과만 지운다. 다른 폴더는 건드리지 않는다."""
import s3io
P = "s15p31e109-871-grouping-ft/"; n = 0; freed = 0
for page in s3io.S3.get_paginator("list_objects_v2").paginate(Bucket=s3io.B, Prefix=P):
    for o in page.get("Contents", []):
        k = o["Key"]; assert k.startswith(P)
        if k.startswith(P + "model_fp8/") or (o["Size"] == 0 and k.startswith((P + "out/", P + "DONE"))):
            s3io.S3.delete_object(Bucket=s3io.B, Key=k); n += 1; freed += o["Size"]
print("지움", n, "개", round(freed / 1e9, 2), "GB")
