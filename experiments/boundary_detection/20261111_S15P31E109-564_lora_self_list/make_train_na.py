"""마디 1-다-3 가지 (나)의 학습 자료를 만든다. 모델 호출 없음.

python make_train_na.py  → train_na.json, train_na_stats.json

규칙(PREREG.md 3절에 고정):
1. 앞 마디 1-다-0의 teacher_segments.jsonl(50클립, 1,927구간)에서 Opus 답이 그 클립 재료 목록(ingredients)에 있는 구간만 남긴다.
2. 잠근 채널 5개의 구간과 채점 영상 11편은 없어야 한다(있으면 멈춘다).
3. 시드 20261111로 순서를 한 번 섞고, 한 채널이 남은 구간의 20%를, 한 재료 이름(Opus 답 글자 그대로)이 10%를 넘지 않을 때까지
   섞은 순서대로 앞에서부터 담되 한도에 이른 채널·이름의 구간은 건너뛴다. 남은 수가 줄면 한도도 줄므로 바뀌지 않을 때까지 되풀이한다.
4. 입력 형식은 1-다-1 make_windows.py와 같다(896픽셀 1장, 목록 없는 자유 답 지시문 FREE, 답 {"object": 이름}).
"""
import collections as CC, json, pathlib, random

ME = pathlib.Path(__file__).resolve().parent
T = ME.parent / "20261111_S15P31E109-564_ingredient_teacher"
R = ME.parent / "20261111_S15P31E109-524_ingredient_readers"
EVAL = {"P02_109_s120", "P02_112_s375", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P22_07_s495", "P27_103_s810", "P28_04_s15", "P30_05_s375", "P37_101_s705", "P37_102_s225"}
SEED, CH_CAP, NAME_CAP = 20261111, 0.20, 0.10


def main():
    locked = set(json.loads((T / "locked_channels.json").read_text(encoding="utf-8"))["locked"])
    assert len(locked) == 5, locked
    FREE = json.loads((R / "pod/jobs.json").read_text(encoding="utf-8"))["FREE"]
    rows = [json.loads(l) for l in (T / "teacher_segments.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) == 1927, len(rows)
    assert not ({r["clip"] for r in rows} & EVAL), "채점 영상이 학습 자료에 있다"
    assert not any(r["channel"] in locked for r in rows), "잠근 채널 구간이 있다"
    ingr = [r for r in rows if r["opus_answer"] and r["opus_answer"] in r["ingredients"]]
    keep = ingr[:]
    random.Random(SEED).shuffle(keep)
    rounds = 0
    while True:
        rounds += 1
        n = len(keep); cc, cn = int(CH_CAP * n), int(NAME_CAP * n)
        ch = CC.Counter(r["channel"] for r in keep); nm = CC.Counter(r["opus_answer"] for r in keep)
        if max(ch.values()) <= cc and max(nm.values()) <= cn:
            break
        sc, sn, new = CC.Counter(), CC.Counter(), []
        for r in keep:
            if sc[r["channel"]] >= cc or sn[r["opus_answer"]] >= cn:
                continue
            sc[r["channel"]] += 1; sn[r["opus_answer"]] += 1; new.append(r)
        keep = new
    keep.sort(key=lambda r: (r["clip"], int(r["seg"])))
    W = [dict(clip=r["clip"], seg=r["seg"], ts=[int(r["t"])], target=[dict(id=1, object=r["opus_answer"])], hold=[False], size=896, prompt=FREE,
              answer=json.dumps({"object": r["opus_answer"]}, ensure_ascii=False)) for r in keep]
    note = "AI(Opus)가 만든 라벨이며 사람 검수가 아니다. Opus 답이 재료인 구간만, 채널 20%·재료 10% 한도로 무작위로 줄였다(시드 20261111)."
    (ME / "train_na.json").write_text(json.dumps(dict(note=note, windows=W), ensure_ascii=False), encoding="utf-8")
    n = len(keep)
    st = dict(all_segments=len(rows), ingredient_segments=len(ingr), kept=n, rounds=rounds, cap_channel=int(CH_CAP * n), cap_name=int(NAME_CAP * n),
              clips=len({r["clip"] for r in keep}), channels=len({r["channel"] for r in keep}), names=len({r["opus_answer"] for r in keep}),
              top_channel=CC.Counter(r["channel"] for r in keep).most_common(5), top_name=CC.Counter(r["opus_answer"] for r in keep).most_common(15),
              before_top_channel=CC.Counter(r["channel"] for r in ingr).most_common(5), before_top_name=CC.Counter(r["opus_answer"] for r in ingr).most_common(5),
              eval_clips_in_train=0, locked_channel_segments=0)
    (ME / "train_na_stats.json").write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in st.items() if not k.startswith(("top", "before"))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
