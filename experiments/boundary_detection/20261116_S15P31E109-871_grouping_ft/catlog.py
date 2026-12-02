import sys, s3io
for n in sys.argv[1:]:
    try: b = s3io.S3.get_object(Bucket=s3io.B, Key="s15p31e109-871-grouping-ft/" + n)["Body"].read().decode(errors="replace")
    except Exception as e: b = f"(없음 {type(e).__name__})"
    print("===", n); print(b[-3000:])
