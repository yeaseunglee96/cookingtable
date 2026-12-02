"""마디 1-다-1 학습 자료를 만든다. 모델 호출 없음.

python make_windows.py  → train_A.json, train_B.json, windows_stats.json, ../..._ingredient_teacher/locked_channels.json 갱신

입력은 앞 마디 teacher_segments.jsonl(구간별 Opus 답과 합의 표시)이다.
지시문은 채점과 같은 FREE(목록 없는 자유 답)로 바꾼다. 앞 마디 자료의 PICK(목록에서 고르기)을 그대로 쓰면 학습과 채점의 입력이 달라진다.
"""
import collections as CC, json, pathlib

ME = pathlib.Path(__file__).resolve().parent
ROOT = ME.parents[2]
T = ME.parent / "20261111_S15P31E109-564_ingredient_teacher"
R = ME.parent / "20261111_S15P31E109-524_ingredient_readers"
AI300 = ROOT / "data/ai_training_300_20261111/manifest.json"

LOCK_ADD = ["youtube-channel:UCMSz4sDhxu5e5_7ckP-YTRQ", "youtube-channel:UCdu-tXLlcOAsCOq9RpwHn6Q", "youtube-channel:UCiJpgco60y7kUznrbQ2PeTg"]
EVAL = {"P02_109_s120", "P02_112_s375", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P22_07_s495", "P27_103_s810", "P28_04_s15", "P30_05_s375", "P37_101_s705", "P37_102_s225"}


def locked():
    p = T / "locked_channels.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    if "added_20261111_1535" not in d:
        d["added_20261111_1535"] = LOCK_ADD
        d["added_note"] = "수집 묶음이 master에 들어온 뒤(653d0da44c) 나중에 들어온 채널 11개에 같은 규칙을 적용해 조율 세션이 정했다. 장부 TREE.md의 잠근 채널 목록이 기준이다."
        d["locked"] = sorted(set(d["locked"]) | set(LOCK_ADD))
        d["usable"] = [c for c in d["usable"] if c not in d["locked"]]
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return set(d["locked"])


def main():
    L = locked()
    assert len(L) == 5, L
    m = json.loads(AI300.read_text(encoding="utf-8"))
    clips = m["clips"]
    n_locked = sum(1 for c in clips if c["source_group"] in L)
    assert n_locked == 35, n_locked                      # 장부의 잠근 클립 수와 대조
    FREE = json.loads((R / "pod/jobs.json").read_text(encoding="utf-8"))["FREE"]
    rows = [json.loads(l) for l in (T / "teacher_segments.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) == 1927, len(rows)
    assert not ({r["clip"] for r in rows} & EVAL), "채점 영상이 학습 자료에 있다"
    drop = [r for r in rows if r["channel"] in L]
    keep = [r for r in rows if r["channel"] not in L]

    def win(r, name):
        return dict(clip=r["clip"], seg=r["seg"], ts=[r["t"]], target=[dict(id=1, object=name)], hold=[False], size=896, prompt=FREE, answer=json.dumps({"object": name}, ensure_ascii=False))

    def kind(r):
        a = r["opus_answer"]
        if a == "none":
            return "none"
        if a == "other":
            return "other"
        if a in r["ingredients"]:
            return "ingredient"
        return "tool" if a in r["tools"] else "out_of_list"

    A = [win(r, r["label"]) for r in keep if r["status"] == "agreed"]
    B_rows = [r for r in keep if r["opus_answer"] and r["opus_answer"] != "other"]
    B = [win(r, r["opus_answer"]) for r in B_rows]
    note = "AI가 만든 라벨이며 사람 검수가 아니다. 지시문은 채점과 같은 목록 없는 자유 답이다."
    (ME / "train_A.json").write_text(json.dumps(dict(note=note + " 합의 구간만.", windows=A), ensure_ascii=False), encoding="utf-8")
    (ME / "train_B.json").write_text(json.dumps(dict(note=note + " 구간 전부를 Opus 답으로.", windows=B), ensure_ascii=False), encoding="utf-8")
    st = dict(all_segments=len(rows), all_clips=len({r["clip"] for r in rows}), locked_channels=sorted(L), ai300_locked_clips=n_locked,
              dropped_segments=len(drop), dropped_agreed=sum(r["status"] == "agreed" for r in drop), dropped_clips=sorted({r["clip"] for r in drop}),
              dropped_by_channel=CC.Counter(r["channel"] for r in drop),
              kept_segments=len(keep), kept_clips=len({r["clip"] for r in keep}),
              A_windows=len(A), A_kind=CC.Counter(r["kind"] for r in keep if r["status"] == "agreed"),
              B_windows=len(B), B_kind=CC.Counter(kind(r) for r in B_rows), B_dropped_other=sum(r["opus_answer"] == "other" for r in keep), B_dropped_empty=sum(not r["opus_answer"] for r in keep),
              A_top=CC.Counter(r["label"] for r in keep if r["status"] == "agreed").most_common(15), B_top=CC.Counter(r["opus_answer"] for r in B_rows).most_common(15),
              A_empty_answer=sum(not w["target"][0]["object"] for w in A), B_empty_answer=sum(not w["target"][0]["object"] for w in B))
    (ME / "windows_stats.json").write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in st.items() if not k.endswith("_top") and k != "locked_channels"}, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
