"""볼륨의 logs/timings.tsv를 주기적으로 읽어 새 줄만 출력한다. self_stop_* 이 나오면 끝. python watch.py <초>"""
import sys, time
import s3io
seen = 0; K = "s15p31e109-871-grouping-ft/logs/timings.tsv"
while True:
    try:
        t = s3io.S3.get_object(Bucket=s3io.B, Key=K)["Body"].read().decode().splitlines()
    except Exception as e:
        t = []
    for line in t[seen:]:
        print(time.strftime("%H:%M:%S"), line, flush=True)
    seen = max(seen, len(t))
    if any("self_stop_" in x for x in t):
        break
    time.sleep(float(sys.argv[1]))
