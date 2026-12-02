"""resource_watch.sh의 CSV를 읽어 GPU가 놀고 있던 구간의 원인을 나눈다. python analyze_resource.py <resource.csv> [--from 시작epoch --to 끝epoch]
구간 분류(각 2초 표본):
  gpu_busy        : GPU 사용률 ≥ 70
  cpu_single      : GPU < 70이고 한 코어가 ≥ 90 → 파이썬 한 스레드(전처리, 요청 처리, GIL) 병목
  cpu_all         : GPU < 70이고 전체 CPU ≥ 70 → CPU 코어 수 부족
  disk_io         : GPU < 70이고 iowait ≥ 15 → 디스크 읽기 병목
  gpu_starved     : GPU < 70이고 위 셋 다 아님 → 요청이 부족함(동시 수, 배치 크기를 올릴 수 있음)
  loading         : GPU < 10이고 GPU 메모리 < 2GB → 모델 적재 전후
"""
import argparse, collections, csv, json, statistics as st

ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--from", dest="a", type=int); ap.add_argument("--to", dest="b", type=int); a = ap.parse_args()
R = [r for r in csv.DictReader(open(a.csv, encoding="utf-8")) if r["gpu_util"] not in ("", None) and (a.a is None or int(r["epoch"]) >= a.a) and (a.b is None or int(r["epoch"]) <= a.b)]
ADV = {"cpu_single": "한 코어가 묶여 있다. 프레임 전처리·base64·JSON 처리를 프로세스로 나누거나 vLLM의 비동기 스케줄러, 전처리 캐시를 시험한다. top_cmd를 함께 본다.", "cpu_all": "CPU 코어가 부족하다. vCPU가 많은 Pod을 고르거나 이미지 처리 스레드 수를 조정한다.", "disk_io": "디스크가 느리다. 네트워크 볼륨 대신 컨테이너 디스크에 프레임을 복사하고, 프레임을 미리 메모리에 올린다.", "gpu_starved": "GPU에 일이 부족하다. 동시 요청 수나 배치를 올린다.", "gpu_busy": "GPU가 잘 쓰이고 있다.", "loading": "모델 적재 시간이다. 볼륨에서 모델을 미리 복사하거나 fastsafetensors를 시험한다."}


def cls(r):
    g, m = float(r["gpu_util"]), float(r["gpu_mem_mib"])
    if g >= 70:
        return "gpu_busy"
    if g < 10 and m < 2048:
        return "loading"
    if float(r["cpu_max_core_pct"]) >= 90 and float(r["cpu_busy_pct"]) < 70:
        return "cpu_single"
    if float(r["cpu_busy_pct"]) >= 70:
        return "cpu_all"
    if float(r["cpu_iowait_pct"]) >= 15:
        return "disk_io"
    return "gpu_starved"


c = collections.Counter(cls(r) for r in R); n = max(1, len(R)); f = lambda k: round(st.mean(float(r[k]) for r in R), 1) if R else None
tc = collections.Counter(r["top_cmd"] for r in R if cls(r) == "cpu_single")
out = dict(samples=len(R), seconds=len(R) * 2, share={k: round(v / n, 3) for k, v in c.most_common()}, mean=dict(gpu_util=f("gpu_util"), cpu_busy=f("cpu_busy_pct"), cpu_max_core=f("cpu_max_core_pct"), iowait=f("cpu_iowait_pct"), gpu_mem_mib=f("gpu_mem_mib")), top_commands_when_single_core_bound=tc.most_common(3), main_issue=None, advice=None)
idle = [k for k, _ in c.most_common() if k != "gpu_busy"]
if idle and c["gpu_busy"] / n < .9:  # GPU가 90% 이상 표본에서 바쁘면 남은 몇 표본을 병목으로 부르지 않는다
    out["main_issue"] = idle[0]; out["advice"] = ADV[idle[0]]
elif not idle or c["gpu_busy"] / n >= .9:
    out["main_issue"] = "none"; out["advice"] = ADV["gpu_busy"] + " 더 빠르게 하려면 더 빠른 GPU가 필요하다."
print(json.dumps(out, ensure_ascii=False, indent=1))
