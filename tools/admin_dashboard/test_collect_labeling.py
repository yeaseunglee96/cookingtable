"""collect_labeling.py 시험: 배정표 읽기, 파일 이름으로 제출 판단, 화면에 나가는 값에 라벨 내용이 없는지.

    python -m unittest tools/admin_dashboard/test_collect_labeling.py
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_labeling as cl  # noqa: E402

TABLE = """
# 배정표

| 클립 | 구분 | 라벨러 1 | 라벨러 2 | 라벨러 3 |
|---|---|---|---|---|
| P04_05_s450 | 새 영상 | 장효준 | 이예승 | 진미리 |
| P27_103_s810 | 남은 영상 | 장효준 | (박재현 제출됨) | |
| P02_112_s375 | 남은 영상 | (장효준 제출됨) | 박재현 | |

사람별 오늘 할 영상:

| 이름 | 영상 | 편수 | 예상 시간 |
|---|---|---|---|
| 장효준 | P04_05_s450, P27_103_s810 | 2 | 약 20분 |
"""


class ParseTest(unittest.TestCase):
    def test_reads_only_the_clip_table(self):
        rows = cl.parse_assignment(TABLE)
        self.assertEqual([r["clip"] for r in rows], ["P04_05_s450", "P27_103_s810", "P02_112_s375"])
        self.assertEqual([p["name"] for p in rows[0]["people"]], ["장효준", "이예승", "진미리"])

    def test_noted_cell_and_empty_cell(self):
        rows = cl.parse_assignment(TABLE)
        self.assertEqual(rows[1]["people"], [{"name": "장효준", "noted": False}, {"name": "박재현", "noted": True}])

    def test_label_file_names(self):
        got = cl.label_files([
            "video/ek100_review/P27_103_s810_labels_박재현.csv",
            "video/ek100_review/P27_103_s810_labels_박재현.json",      # csv만 제출로 본다
            "video/ek100_review/P27_103_s810.ai-draft.csv",            # AI 초안은 제출이 아니다
            "video/ek100_review/P27_103_s810_labels_박재현.audit.jsonl",
            "other/P27_103_s810_labels_박재현.csv",
        ])
        self.assertEqual(got, [("P27_103_s810", "박재현", "video/ek100_review/P27_103_s810_labels_박재현.csv")])

    def test_label_file_names_in_any_order(self):
        """사람마다 파일 이름을 다르게 붙인다. 클립 ID와 label(s)가 들어 있으면 순서와 상관없이 라벨 파일이다."""
        d = "video/ek100_review/"
        got = cl.label_files([d + "labels_장효준_P04_05_s450.csv", d + "P24_09_s495_고지혁_label.csv", d + "p02_109_s120_label.csv",
                              d + "labels.csv", d + "P04_05_s450.ai-draft.csv", d + "P04_05_s450_labels.ai-draft.csv", d + "notes.csv",
                              d + "sub/P04_05_s450_labels_장효준.csv"])
        self.assertEqual([g[:2] for g in got], [("P04_05_s450", "장효준"), ("P24_09_s495", "고지혁"), ("P02_109_s120", None), (None, None)])

    def test_who_matches_name_or_english_alias(self):
        names = {"장효준", "박재현"}
        self.assertEqual(cl.who("exp/S15P31E109-524-labels-janghyojoon", names), "장효준")
        self.assertEqual(cl.who("data/S15P31E109-524-jaehyeon-stage-labels-20261110", names), "박재현")
        self.assertIsNone(cl.who("master", names))


class ScanTest(unittest.TestCase):
    """원격 읽기를 가짜 git으로 바꿔, 이름 맞추기 순서(파일 이름 → 브랜치 → 작성자)와 「확인 필요」를 본다."""

    def scan(self, refs):
        d = cl.LABEL_DIR

        def fake(*args, timeout=60):
            if args[0] == "for-each-ref":
                return "".join(f"{sha} origin/{b}\n" for sha, (b, _, _) in refs.items())
            if args[0] == "ls-tree":
                return "".join(d + f + "\n" for f in refs[args[3]][1])
            if args[0] == "log":
                return f"2026-11-10T12:00:00+09:00\t{refs[args[3]][2]}\n"
            raise AssertionError(args)

        old, cl.git = cl.git, fake
        try:
            return cl.Remote().scan({"P04_05_s450", "P02_109_s120"}, {"장효준", "박재현", "고지혁"})
        finally:
            cl.git = old

    def test_owner_from_file_then_branch_then_author(self):
        found, _, refs, extra = self.scan({
            "a1": ("exp/x-labels-janghyojoon", ["labels_장효준_P04_05_s450.csv"], "someone"),
            "b2": ("data/x-jaehyeon-stage-labels", ["p02_109_s120_label.csv"], "someone"),       # 이름 없음 → 브랜치
            "c3": ("feat/other", ["P04_05_s450_label.csv"], "kojihyeok"),                         # 브랜치로 모름 → 작성자
        })
        self.assertEqual(set(found), {("P04_05_s450", "장효준"), ("P02_109_s120", "박재현"), ("P04_05_s450", "고지혁")})
        self.assertEqual((refs, extra["review"]), (3, []))

    def test_unmatched_files_are_kept_for_review(self):
        found, _, _, extra = self.scan({
            "a1": ("feat/other", ["P04_05_s450_label.csv", "labels_final.csv", "P99_01_s10_labels_박재현.csv"], "unknown"),
            "b2": ("feat/another", ["P04_05_s450_label.csv"], "unknown"),  # 같은 파일이 여러 브랜치에 있어도 한 번만
        })
        self.assertEqual(found, {})
        self.assertEqual([(r["file"], r["clip"], r["reason"]) for r in extra["review"]],
                         [("P04_05_s450_label.csv", "P04_05_s450", "누가 올렸는지 알 수 없음"),
                          ("labels_final.csv", None, "어느 영상인지 파일 이름으로 알 수 없음")])
        self.assertEqual(extra["other_clip_files"], 1)  # 오늘 배정표에 없는 영상은 개수만 센다


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.found = {
            ("P27_103_s810", "박재현"): {"at": "2026-11-09T21:51:50+09:00", "branch": "data/x"},
            ("P04_05_s450", "고지혁"): {"at": "2026-11-10T11:00:00+09:00", "branch": "data/y"},  # 배정표에 없는 제출
        }
        # 저장 파일(.project.json)만 있는 경우: CSV 제출 전이지만 그 사람 몫은 끝난 것으로 따로 센다
        self.saved = {("P02_112_s375", "장효준"): {"at": "2026-11-10T08:48:46+09:00"},
                      ("P27_103_s810", "박재현"): {"at": "2026-11-10T08:48:46+09:00"}}  # CSV가 있으면 CSV가 이긴다
        self.extra = {"review": [{"file": "P04_05_s450_label.csv", "clip": "P04_05_s450", "name": None, "reason": "누가 올렸는지 알 수 없음",
                                  "submitted_at": None, "branch": "feat/other"}], "other_clip_files": 3}
        self.out = cl.build(cl.parse_assignment(TABLE), self.found, self.saved, self.extra)

    def test_status_by_file(self):
        by = {c["clip"]: c for c in self.out["clips"]}
        self.assertEqual([p["status"] for p in by["P27_103_s810"]["people"]], ["waiting", "submitted"])
        # 저장 파일만 있으면 「저장됨」으로 따로 두고 모인 라벨에는 넣는다
        self.assertEqual([p["status"] for p in by["P02_112_s375"]["people"]], ["saved", "waiting"])
        self.assertEqual(by["P02_112_s375"]["collected"], 1)

    def test_noted_without_any_file_is_not_counted(self):
        # 배정표가 제출됐다고 적었어도 원격에 CSV도 저장 파일도 없으면 세지 않는다
        out = cl.build(cl.parse_assignment(TABLE), self.found)
        by = {c["clip"]: c for c in out["clips"]}
        self.assertEqual([p["status"] for p in by["P02_112_s375"]["people"]], ["noted", "waiting"])
        self.assertEqual(by["P02_112_s375"]["collected"], 0)

    def test_saved_file_names(self):
        got = cl.saved_files(["video/ek100_review/P02_112_s375.project.json", "video/ek100_review/P02_112_s375.ai-draft.csv",
                              "video/ek100_review/P02_112_s375_labels_장효준.json"])
        self.assertEqual(got, [("P02_112_s375", "video/ek100_review/P02_112_s375.project.json")])

    def test_extra_submission_counts_toward_collected(self):
        c = self.out["clips"][0]
        self.assertEqual(c["extra"], [{"name": "고지혁", "submitted_at": "2026-11-10T11:00:00+09:00"}])
        self.assertEqual((c["collected"], c["target"]), (1, 3))

    def test_unmatched_files_pass_through(self):
        self.assertEqual(self.out["review"], self.extra["review"])
        self.assertEqual(self.out["other_clip_files"], 3)

    def test_totals_and_people(self):
        self.assertEqual(self.out["totals"], {"assigned": 7, "submitted": 1, "saved": 1, "noted": 0, "clips": 3, "clips_full": 0})
        me = next(p for p in self.out["people"] if p["name"] == "장효준")
        self.assertEqual((me["assigned"], me["submitted"], me["saved"], me["noted"], me["remaining"]), (3, 0, 1, 0, ["P04_05_s450", "P27_103_s810"]))

    def test_output_has_no_label_content(self):
        """화면으로 나가는 값은 클립·이름·제출 여부·시각·개수, 그리고 「확인 필요」 파일의 이름·브랜치·사유뿐이다. 다른 키가 생기면 이 시험이 막는다."""
        allowed = {"clips", "people", "totals", "clip", "kind", "name", "status", "submitted_at", "extra", "collected", "target",
                   "assigned", "submitted", "saved", "noted", "remaining", "clips_full",
                   "review", "other_clip_files", "file", "reason", "branch"}
        keys = set()

        def walk(x):
            if isinstance(x, dict):
                keys.update(x)
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        walk(self.out)
        self.assertEqual(keys - allowed, set())
        # 브랜치 이름은 「확인 필요」 파일에만 붙는다
        self.assertNotIn("branch", json.dumps({k: self.out[k] for k in ("clips", "people", "totals")}, ensure_ascii=False))

    def test_collector_never_opens_file_content(self):
        """수집기는 git ls-tree(이름)와 git log(시각)만 부른다. 내용을 읽는 show·cat-file이 들어오면 막는다."""
        src = Path(cl.__file__).read_text(encoding="utf-8")
        calls = set(__import__("re").findall(r'git\("([a-z-]+)"', src))
        self.assertEqual(calls, {"for-each-ref", "ls-tree", "log", "fetch"})


if __name__ == "__main__":
    unittest.main()
