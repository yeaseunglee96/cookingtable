"""timings.tsv에 원하는 표식(정규식) 중 하나가 생길 때까지 최대 N초 기다린다. python waitfor.py <정규식> <초>"""
import re, sys, time
import s3io
import os; K = os.environ.get("TKEY", "s15p31e109-871-grouping-ft/logs/timings.tsv"); pat = re.compile(sys.argv[1]); end = time.time() + float(sys.argv[2])
while True:
    try:
        t = s3io.S3.get_object(Bucket=s3io.B, Key=K)["Body"].read().decode().splitlines()
    except Exception:
        t = []
    hit = [x for x in t if pat.search(x)]
    if hit or time.time() > end:
        print("\n".join(t[-6:])); print("HIT" if hit else "TIMEOUT"); break
    time.sleep(45)
