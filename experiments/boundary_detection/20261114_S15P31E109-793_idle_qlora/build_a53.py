"""가지 6 A단계 53클립의 판독 학습 자료를 만든다 (S15P31E109-793 유휴 학습 1회, 806 목록 b934bbb59e).

입력: next_train_videos.json(클립별 사진 tar·member·sha256), 볼륨 f1fzlowvs2에서 받은 세 학습 tar
      (716 4-15, 727 4-20, 726 4-19 EPIC 1인칭). 표준 라이브러리만 쓴다(Pod에서 실행).
규칙(결과를 보기 전에 고정):
- 각 tar 안의 examples.json(716 make_examples.py로 만든 판독 예제: 연속 묶음 사진 최대 4장 → Sonnet 판독 줄)을 그대로 쓴다.
  새 선생 호출이나 지시문 변경은 없다.
- 예제의 사진이 모두 A단계 목록에 있는 member일 때만 쓴다. 사진 바이트의 sha256이 목록 값과 다르면 멈춘다.
- 716과 727 tar에 같은 예제 id가 있으면 먼저 읽은 것(716)을 쓰고, 사진·지시문·목표가 다르면 멈춘다.
- 바퀴 수 1(716 규칙: 어긋남 0·1·2를 모두 쓰면 1바퀴).
python3 build_a53.py <next_train_videos.json> <tar 폴더> <출력 폴더>
출력: <출력>/examples.json, <출력>/sheets/..., <출력>/build_report.json
"""

import hashlib
import json
import pathlib
import sys
import tarfile

TARS = [  # 읽는 순서 = 중복 시 우선순위
    ("s15p31e109-716-27b-sonnet-distill/train_data.tar", "716_train_data.tar"),
    ("s15p31e109-727-27b-bigtrain/train_data.tar", "727_train_data.tar"),
    ("s15p31e109-726-27b-distill-fp/train_data.tar", "726_train_data.tar"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    listing, src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
    raw_list = listing.read_bytes()
    items = json.loads(raw_list)["items"]
    want = {}  # (볼륨 tar, member) -> sha256
    clip_of = {}
    for item in items:
        for s in item["sheet_files"]:
            want[(s["tar"], s["member"])] = s["sha256"]
            clip_of[s["member"]] = item["id"]
    chosen, written, report = {}, {}, {"skipped_not_a53": 0, "duplicates_same": 0, "per_tar": {}}
    for volume_tar, local in TARS:
        with tarfile.open(src / local) as tar:
            members = {m.name.lstrip("./"): m for m in tar.getmembers()}
            examples = json.load(tar.extractfile(members["examples.json"]))["examples"]
            used = 0
            for ex in examples:
                if not ex["sheets"] or not all((volume_tar, p) in want for p in ex["sheets"]):
                    report["skipped_not_a53"] += 1
                    continue
                blobs = {}
                for p in ex["sheets"]:
                    data = tar.extractfile(members[p]).read()
                    if sha(data) != want[(volume_tar, p)]:
                        raise ValueError(f"사진 sha256 불일치: {volume_tar} {p}")
                    blobs[p] = data
                key = ex["id"]
                if key in chosen:
                    old = chosen[key]
                    same = (old["prompt"] == ex["prompt"] and old["target"] == ex["target"]
                            and all(written[p] == sha(blobs[p]) for p in ex["sheets"] if p in written))
                    if not same:
                        raise ValueError(f"tar 사이에 같은 id의 예제가 다르다: {key}")
                    report["duplicates_same"] += 1
                    continue
                for p, data in blobs.items():
                    dest = out / p
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    written[p] = sha(data)
                chosen[key] = dict(ex, source_tar=volume_tar)
                used += 1
            report["per_tar"][volume_tar] = {"examples_in_tar": len(examples), "used": used}
    examples = [chosen[k] for k in sorted(chosen)]
    clips = sorted({clip_of[e["sheets"][0]] for e in examples})
    missing_clips = sorted({i["id"] for i in items} - set(clips))
    unused_sheets = sorted(m for (_, m) in want if m not in written)
    body = {"examples": examples, "epochs": 1, "n_examples": len(examples), "n_clips": len(clips),
            "n_teacher_rows": sum(e["n_rows"] for e in examples),
            "source": {"list": "origin/data/S15P31E109-806-teacher-b70@b934bbb59e next_train_videos.json",
                       "list_sha256": sha(raw_list), "tars": [t for t, _ in TARS]}}
    data = json.dumps(body, ensure_ascii=False, indent=1).encode()
    (out / "examples.json").write_bytes(data)
    report.update(n_examples=len(examples), n_clips=len(clips), missing_clips=missing_clips,
                  sheets_written=len(written), unused_list_sheets=len(unused_sheets),
                  unused_examples=unused_sheets[:10], examples_sha256=sha(data),
                  image_tokens_max=max(e["image_tokens_est"] for e in examples),
                  sheets_per_example_max=max(len(e["sheets"]) for e in examples))
    (out / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "unused_examples"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
