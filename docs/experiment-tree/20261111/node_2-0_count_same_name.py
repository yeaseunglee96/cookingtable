"""마디 2-0: 같은 이름이 이어지는 곳을 세는 읽기 전용 집계. 모델 호출 없음.
쓰는 법: python node_2-0_count_same_name.py <저장소 루트> <EPIC_100_train.csv>
"""
import csv, io, re, subprocess, sys, collections, json

repo, epic = sys.argv[1], sys.argv[2]
def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True).stdout

# ── 사람 라벨: master의 labels_<작성자>.csv (개인 라벨). 집계 결과 CSV(runs/ 아래)는 제외
names = git("-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", "origin/master").decode("utf8").split("\n")
files = [n for n in names if re.search(r"/labels_[^/]+\.csv$", n) and "/runs/" not in n and "experiments/" not in n]
res = collections.Counter(); per_author = collections.defaultdict(collections.Counter)
verbs_rep = collections.Counter()
for f in files:
    txt = git("-c", "core.quotepath=off", "show", "origin/master:" + f).decode("utf-8-sig", "replace")
    rows = list(csv.DictReader(io.StringIO(txt)))
    if not rows or "label" not in rows[0]: continue
    author = re.search(r"labels_([^/]+)\.csv", f).group(1)
    rows.sort(key=lambda r: float(r["start_s"]))
    res["files"] += 1; res["rows"] += len(rows)
    per_author[author]["files"] += 1; per_author[author]["rows"] += len(rows)
    norm = [re.sub(r"\s+", " ", r["label"].strip().lower()) for r in rows]
    for i in range(1, len(rows)):
        res["pairs"] += 1
        if norm[i] == norm[i-1]:
            res["adjacent_identical"] += 1; per_author[author]["adjacent_identical"] += 1
        # 같은 마지막 단어(대상 명사 후보) + 다른 문구
        elif norm[i].split()[-1] == norm[i-1].split()[-1]:
            res["adjacent_same_last_word_diff_phrase"] += 1
    # 같은 이름이 다른 이름을 사이에 두고 다시 나옴
    seen = {}
    for i, n in enumerate(norm):
        if n in seen and seen[n] != i - 1: res["name_reappears_after_other"] += 1
        seen[n] = i
res = dict(res)

# ── EPIC-KITCHENS-100 공개 주석
rows = list(csv.DictReader(open(epic, encoding="utf-8")))
byvid = collections.defaultdict(list)
for r in rows: byvid[r["video_id"]].append(r)
def sec(t):
    h, m, s = t.split(":"); return int(h)*3600 + int(m)*60 + float(s)
e = collections.Counter()
cut_verbs = {"cut", "slice", "chop", "peel", "crack", "wash", "take", "put", "mix", "stir", "open", "close"}
weak = re.compile(r"\b(another|second|other|new|next one)\b")  # "next to"(옆에)는 제외
gaps_same = []
for v, rs in byvid.items():
    rs.sort(key=lambda r: sec(r["start_timestamp"]))
    e["videos"] += 1; e["actions"] += len(rs)
    for a, b in zip(rs, rs[1:]):
        e["pairs"] += 1
        sa = set(eval(a["all_noun_classes"])); sb = set(eval(b["all_noun_classes"]))
        if sa & sb:
            e["adjacent_share_noun_class"] += 1
            if a["noun_class"] == b["noun_class"]: e["adjacent_same_main_noun_class"] += 1
        # 같은 동사+같은 주 명사가 연달아 반복(예: 양파 썰기 → 양파 썰기)
        if a["verb_class"] == b["verb_class"] and a["noun_class"] == b["noun_class"]:
            e["adjacent_same_verb_noun"] += 1
    for r in rs:
        if weak.search(r["narration"].lower()): e["narration_with_another_second_other_new_nextone"] += 1
# 같은 영상에서 같은 명사에 '다른 것으로 넘어간 듯한' 신호: 동사가 cut/peel 계열이고 같은 명사가 두 번 이상 별도 묶음으로 나오는 영상 수는 세지 않음(개체 표식 없음)
cut_noun = collections.Counter()
for v, rs in byvid.items():
    for r in rs:
        if r["verb"] in ("cut", "slice", "chop", "peel", "crack", "wash"): cut_noun[(r["noun"])] += 1
e = dict(e)
out = {"human_label": res, "human_by_author": {k: dict(v) for k, v in per_author.items()}, "epic100": e,
       "epic_weak_examples": [r["narration"] for rs in byvid.values() for r in rs if weak.search(r["narration"].lower())][:25]}
print(json.dumps(out, indent=1))
