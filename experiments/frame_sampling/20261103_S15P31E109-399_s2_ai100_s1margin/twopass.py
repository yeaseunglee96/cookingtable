"""S15P31E109-399 D: 두 번 나눠 읽기(적응형) 실제 판독. 명세서의 'S1 후보 주변 조밀' 설계 밖의 비교 대안이다.

1) k초마다 균등하게 읽는다(호출 1회).
2) 이웃한 두 판독의 라벨이 '바뀌었으면' 그 사이 가운데 초를 새로 읽는다. 새로 읽을 초와 양옆 이미 읽은 초를 함께 보내
   (맥락), 새 초의 라벨만 받아 둔다. 바뀐 쌍이 없을 때까지 반복(라운드마다 호출 1회).
   '바뀜' = 라벨 낱말이 다르고 문장 임베딩(all-MiniLM-L6-v2) 코사인이 0.85 미만(사전 등록 값).
3) 최종: 지금까지 고른 초를 모두 한 번에 보내(64장 이하 호출 1회) 구간 라벨을 받는다. 채점은 이 결과로 한다.
토큰은 1)~3)의 모든 호출을 합친다. 지시문·모델·해상도(480p)는 read_luna와 같다.
실행: python twopass.py <clip12> ... [--k 12] [--run dev_D] [--workers 6]   (ek100 venv: 임베딩용 torch·transformers)
"""
import argparse
import concurrent.futures as cf
import json
import math
import pathlib
import re
import threading

from read import prompt
from read_luna import codex_call
from score import embedder, cos

HERE = pathlib.Path(__file__).resolve().parent
SIM_SAME = 0.85
EMB = embedder()
LOCK = threading.Lock()  # 임베딩 캐시를 여러 스레드가 함께 씀


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


def changed(a, b):
    if norm(a) == norm(b):
        return False
    with LOCK:
        va, vb = EMB([a or "-", b or "-"])
    return cos(va, vb) < SIM_SAME


def label_at(segs, t):
    for s in segs:
        if float(s["start_s"]) <= t < float(s["end_s"]):
            return s.get("label", "")
    return segs[-1].get("label", "") if segs else ""


def ask(folder, seconds, frames, note=""):
    start, end = seconds[0], seconds[-1] + 1
    text = prompt(start, end, 480) + f"\nThe attached images are, in order, the frames at t = {json.dumps(seconds)} seconds."
    if seconds != list(range(start, end)):
        text += " These frames are not contiguous; follow each timestamp and keep a label until the next frame shows a change."
    text += note
    rec = codex_call(folder, text, [frames / f"{t:04d}.jpg" for t in seconds])
    rec.update(core=[start, end], seconds=seconds)
    (folder / "receipt.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    p = folder / "parsed.json"
    segs = json.loads(p.read_text(encoding="utf-8")).get("segments", []) if p.exists() else []
    return rec, segs


def run_clip(run, clip, k):
    out = HERE / "runs" / run / clip / f"480p_twopass_k{k}"
    if (out / "receipt.json").exists():
        return json.loads((out / "receipt.json").read_text(encoding="utf-8"))
    frames = HERE / "cache" / clip / "480p" / "frames"
    n = min(120, len(list(frames.glob("*.jpg"))))
    read = sorted(set(range(0, n, k)) | {n - 1})
    recs, rounds = [], []
    rec, segs = ask(out / "round_00", read, frames)
    recs.append(rec)
    lab = {t: label_at(segs, t) for t in read}
    r = 0
    while True:
        pairs = [(a, b) for a, b in zip(read, read[1:]) if b - a > 1 and changed(lab[a], lab[b])]
        if not pairs:
            break
        r += 1
        mids = sorted({(a + b) // 2 for a, b in pairs})
        query = sorted(set(mids) | {x for a, b in pairs for x in (a, b)})
        rec, segs = ask(out / f"round_{r:02d}", query, frames)
        recs.append(rec)
        for m in mids:
            lab[m] = label_at(segs, m)
        read = sorted(set(read) | set(mids))
        rounds.append(dict(round=r, pairs=len(pairs), new=len(mids), total=len(read)))
        if r >= 8:
            break
    rec, segs = ask(out / "final", read, frames)
    recs.append(rec)
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    tok = lambda key: sum(((x.get("usage") or {}).get(key) or 0) for x in recs)
    summary = dict(clip=clip, res=480, batch=f"twopass_k{k}", selection=f"twopass_k{k}", frames=len(read), calls=len(recs),
                   ok_calls=sum(x.get("ok", False) for x in recs), rounds=rounds, input_tokens=tok("input_tokens"),
                   cached_input_tokens=tok("cached_input_tokens"), output_tokens=tok("output_tokens"),
                   reasoning_output_tokens=tok("reasoning_output_tokens"), elapsed_s=round(sum(x.get("elapsed_s", 0) for x in recs), 1),
                   requested_model="gpt-6-luna", reasoning_effort="medium", sim_same=SIM_SAME,
                   quota_stop=any(x.get("quota_or_auth_error") for x in recs))
    (out / "receipt.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="+")
    ap.add_argument("--k", type=int, default=12)
    ap.add_argument("--run", default="dev_D")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for s in ex.map(lambda c: run_clip(a.run, c, a.k), a.clips):
            print(f"VIDEO_DONE {s['clip']} frames={s['frames']} calls={s['calls']} ok={s['ok_calls']}", flush=True)


if __name__ == "__main__":
    main()
