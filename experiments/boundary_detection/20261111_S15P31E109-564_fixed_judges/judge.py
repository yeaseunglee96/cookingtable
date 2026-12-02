"""마디 1-심: 고정 심판 넷을 재고 1-가·1-나를 판정한다. 정의는 PREREG.md.

python judge.py plan              호출할 작업 수만 센다(모델 호출 없음)
python judge.py classify          이름 분류(Opus, 글자만)
python judge.py call opus|luna    교차 확인과 이웃 구간 비교
python judge.py score             results.md, results.json(모델 호출 없음)

읽는 쪽의 출력은 앞 마디 폴더(20261111_ingredient_readers)의 것을 그대로 쓴다. 키는 다루지 않는다(각 CLI의 로그인 사용).
"""
import base64, json, os, pathlib, random, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

ME = pathlib.Path(__file__).resolve().parent
READ = next(p for p in (ME.parent / "20261111_ingredient_readers", ME.parent / "20261111_S15P31E109-524_ingredient_readers") if p.exists())
sys.path.insert(0, str(READ))
from common import *  # noqa: E402,F403  (ALL, HIDDEN, N, segments, rep, toks, parse_obj, parse_list, RUNS2B, LUNA1S, FRAMES)

OUT = ME / "runs"; OUT.mkdir(exist_ok=True)
P = {k: (ME / "prompts" / f"{k}.txt").read_text(encoding="utf-8").strip() for k in ("system", "verify", "same", "classify")}

# 앞 마디 score.py와 같은 묶음(그 파일은 불러오면 채점을 시작해서 값을 옮겨 적었다. 아래 assert로 같은지 확인한다)
SYN = [{"courgette", "zucchini", "cucumber"}, {"peach", "plum", "nectarine", "apricot"}, {"potato", "yam"}, {"skin", "peel", "peeling", "rind", "husk", "shell"},
       {"trash", "bin", "compost", "can", "garbage", "waste"}, {"cooker", "stove", "hob", "burner", "cooktop"}, {"rag", "cloth", "towel"}, {"tap", "faucet", "sink"},
       {"container", "bowl", "tub", "box"}, {"pan", "skillet", "wok"}, {"mixer", "blender", "processor"}]
_src = (READ / "score.py").read_text(encoding="utf-8")
_m = re.search(r"^SYN = (\[.*?\])\nCANON", _src, re.S | re.M)
assert eval(_m.group(1)) == SYN, "score.py의 묶음과 다르다"
CANON = {w: min(g) for g in SYN for w in g}
EMPTY = {"", "none", "other"}


def canon(ts):
    # toks는 끝의 s만 떼어 tomatoes가 tomatoe로 남는다. 실행 뒤 발견해 -oes 복수만 고쳤다(PREREG 5절).
    return {CANON.get(t[:-1] if t.endswith("oe") else t, t[:-1] if t.endswith("oe") else t) for t in ts}


def dense(folder, c):
    rows = sorted(json.loads((folder / c / "labels.json").read_text(encoding="utf-8")), key=lambda r: int(r["t"]))
    out = []; j = 0
    for t in range(N):
        while j + 1 < len(rows) and int(rows[j + 1]["t"]) <= t:
            j += 1
        out.append((rows[j].get("object") or "").strip().lower())
    return out


def sparse(reader, arm):
    seg = {}
    for l in (READ / "runs" / reader / f"{arm}.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l); seg[(r["clip"], r["seg"])] = parse_obj(r["text"]) if r.get("text") else ""
    out = {}
    for c in ALL:
        names = []
        for i, (a, b) in enumerate(segments(c)):
            names += [seg.get((c, i), "")] * (b - a)
        out[c] = names
    return out


# id, 표시 이름, 초별 이름, 확인 모델, 앞 마디 results.json의 키
ARMS = [
    ("now", "지금: 2B 서빙 후보 (448픽셀 8장 묶음, 3초마다)", {c: dense(RUNS2B / "q_t4ep4_fp8_e3", c) for c in ALL}, "opus", "참고 2B 서빙 후보 3초 판독(기존)"),
    ("luna1s", "참고: Luna 1초 판독 (448픽셀)", {c: dense(LUNA1S, c) for c in ALL}, "opus", "참고 Luna 1초 판독(기존)"),
    ("a", "(a) 2B 896픽셀 자유 답", sparse("qwen2b_sizes", "free_896"), "opus", "2B크기 자유 896"),
    ("b", "(b) 2B 896픽셀 + 2B가 만든 목록", sparse("qwen2b_sizes", "pick_896"), "opus", "2B크기 목록 896"),
    ("c", "(c) 2B 1280픽셀 + Opus가 만든 목록", sparse("qwen2b_opuslist", "pickopus_1280"), "opus", "2B Opus목록 1280"),
    ("d", "(d) Opus 1280픽셀 + 자기 목록", sparse("opus", "pick_1280"), "luna", "Opus 목록 1280"),
]
CANDS = ("a", "b", "c", "d")


def seg_names(names, c):
    """구간별 이름 = 구간 대표 초의 이름."""
    return [names[rep(a, b)] for a, b in segments(c)]


def list_items(who, c, key):
    for l in (READ / "runs" / who / "list.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if r["clip"] == c:
            d = json.JSONDecoder().raw_decode(r["text"][r["text"].index("{"):])[0]
            return [str(x).strip().lower() for x in d.get(key) or [] if str(x).strip()]
    return []


def verify_jobs():
    """(확인 모델, 영상, 구간, 이름)별 한 번. 사진·이름이 같으면 같은 질문이라 갈래가 달라도 한 번만 부른다."""
    jobs = {}
    for _, _, names, who, _ in ARMS:
        for c in ALL:
            for i, nm in enumerate(seg_names(names[c], c)):
                if nm not in ("", "other"):
                    jobs[(who, c, i, nm)] = 1
    return list(jobs)


def same_jobs():
    """(확인 모델, 영상, 앞 구간)별 한 번. 지시문에 이름이 없어 갈래와 무관하다."""
    jobs = {}
    for _, _, names, who, _ in ARMS:
        for c in ALL:
            s = seg_names(names[c], c)
            for i in range(len(s) - 1):
                if s[i] not in EMPTY and s[i + 1] not in EMPTY and s[i] != s[i + 1]:
                    jobs[(who, c, i)] = 1
    return list(jobs)


def all_names():
    s = set()
    for _, _, names, _, _ in ARMS:
        for c in ALL:
            s |= set(names[c])
    for c in ALL:
        for who in ("opus", "luna"):
            s |= set(list_items(who, c, "ingredients"))
    return sorted(s - EMPTY)


# ---------- 호출(read_api.py와 같은 방식) ----------
CWD = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"; CWD.mkdir(exist_ok=True)
LEAN = CWD / "judge_lean_instructions.txt"
CODEX = pathlib.Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex/bin/codex.js"
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
LOCK = threading.Lock()


def luna(paths, prompt):
    LEAN.write_text(P["system"], encoding="utf-8")
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", "gpt-6-luna", "--json", "-c", f"model_instructions_file={LEAN}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in paths)]
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=CWD)
    ev = []
    for line in r.stdout.splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + r.stderr)[-400:]
    return (msgs[-1] if msgs else ""), dict(usage=usage, rc=r.returncode, err=err)


def opus(paths, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", P["system"], "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", capture_output=True, cwd=CWD, shell=True)
    res = None
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        return "", dict(rc=r.returncode, err=(json.dumps(res)[:300] if res else r.stderr[-300:]))
    return res.get("result") or "", dict(rc=0, err="", cost_usd=res.get("total_cost_usd"), model=list((res.get("modelUsage") or {}).keys()))


def verdict(text):
    m = re.search(r'"verdict"\s*:\s*"(\w+)"', text or "")
    return m.group(1).lower() if m else ""


def run(path, jobs, build, ask, workers=4):
    """이미 받은 줄(판정을 읽을 수 있는 줄)은 다시 부르지 않는다."""
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    keep = [r for r in rows if verdict(r.get("text"))]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    done = {tuple(r["key"]) for r in keep}
    todo = [j for j in jobs if tuple(j) not in done]
    t0 = time.time()

    def one(j):
        paths, prompt = build(j)
        t1 = time.time(); text, meta = ask(paths, prompt)
        row = dict(key=list(j), text=text, s=round(time.time() - t1, 2), **meta)
        with LOCK, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, todo))
    print(path.name, "호출", len(res), "읽지 못함", sum(1 for r in res if not verdict(r["text"])), "초", round(time.time() - t0), flush=True)


def frame(c, t):
    return FRAMES / "1280" / c / f"{t:05d}.jpg"


def do_call(who):
    ask = dict(opus=opus, luna=luna)[who]

    def bv(j):
        _, c, i, nm = j; a, b = segments(c)[i]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
        return [frame(c, rep(a, b))], P["verify"].format(name=shown)

    def bs(j):
        _, c, i = j; s = segments(c)
        return [frame(c, rep(*s[i])), frame(c, rep(*s[i + 1]))], P["same"].format()

    for attempt in range(2):  # 판정을 읽지 못한 줄은 한 번 더 부른다
        run(OUT / f"verify_{who}.jsonl", [j for j in verify_jobs() if j[0] == who], bv, ask)
        run(OUT / f"same_{who}.jsonl", [j for j in same_jobs() if j[0] == who], bs, ask)


def do_classify():
    p = OUT / "classify.json"
    names = all_names(); got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for _ in range(3):
        todo = [n for n in names if n not in got]
        if not todo:
            break
        for k in range(0, len(todo), 100):
            text, meta = opus([], P["classify"].format(names="\n".join(todo[k:k + 100])))
            d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
            got.update({str(a).strip().lower(): b for a, b in d.items() if b in ("ingredient", "other")})
            print("분류", len(got), meta.get("cost_usd"), flush=True)
        p.write_text(json.dumps(got, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    missing = [n for n in names if n not in got]
    print("이름", len(names), "분류 못 함", len(missing))


# ---------- 채점 ----------
def score():
    cls = json.loads((OUT / "classify.json").read_text(encoding="utf-8"))
    V, S = {}, {}
    for who in ("opus", "luna"):
        for l in (OUT / f"verify_{who}.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(l); V[tuple(r["key"])] = verdict(r["text"])
        for l in (OUT / f"same_{who}.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(l); S[tuple(r["key"])] = verdict(r["text"])
    ref = {}
    for c in ALL:
        items = [x for who in ("opus", "luna") for x in list_items(who, c, "ingredients") if cls.get(x) == "ingredient"]
        ref[c] = canon(set().union(*[toks(x) for x in items])) if items else set()
    prior = json.loads((READ / "results.json").read_text(encoding="utf-8"))["arms"]
    R = {}
    for k, label, names, who, pk in ARMS:
        per = {}; absent_names = CC.Counter()
        for c in ALL:
            n = names[c]; sg = segments(c); s = seg_names(n, c)
            changes = sum(1 for a, b in sg for t in range(a, b - 1) if n[t] != n[t + 1])
            diff = same = 0
            for i in range(len(s) - 1):
                if s[i] not in EMPTY and s[i + 1] not in EMPTY and s[i] != s[i + 1]:
                    diff += 1; same += S.get((who, c, i)) == "same"
            absent = 0
            for a, b in sg:
                for nm in set(n[a:b]) - EMPTY:
                    if cls.get(nm) == "ingredient" and not (canon(toks(nm)) & ref[c]):
                        absent += 1; absent_names[nm if c not in HIDDEN else "(가림)"] += 1
            v = [V.get((who, c, i, nm), "") if nm not in ("", "other") else "" for i, nm in enumerate(s)]
            per[c] = dict(changes=changes, diff=diff, same=same, absent=absent, yes=v.count("yes"), no=v.count("no"), unsure=v.count("unsure"), blank=v.count(""), segs=len(s),
                          ok=prior[pk]["per"][c]["ok"], n=prior[pk]["per"][c]["n"])
        t = {f: sum(per[c][f] for c in ALL) for f in per[ALL[0]]}
        t.update(yes_rate=t["yes"] / t["segs"], yes_of_decided=t["yes"] / max(1, t["yes"] + t["no"]), absent_per_clip=t["absent"] / len(ALL), acc=t["ok"] / t["n"], syn_acc=prior[pk]["total"]["syn_acc"])
        R[k] = dict(label=label, checker=who, total=t, per=per, absent_names=dict(absent_names.most_common()))

    now, lun = R["now"]["total"], R["luna1s"]["total"]
    line = now["yes_rate"] + .10; floor_luna = lun["yes_rate"]
    J = {}
    for k in CANDS:
        t = R[k]["total"]; v = t["yes_rate"]
        c1 = t["changes"] < now["changes"] / 2
        c2 = t["absent_per_clip"] < 1
        c3a = v >= line + .01                            # 선에서 0.01 안쪽은 "경계"로 통과로 세지 않는다
        edge3a = abs(v - line) < .01
        c3b = v >= floor_luna - .01                      # Luna보다 0.01 넘게 낮을 때만 "낮다"
        J[k] = dict(c1=c1, c2=c2, c3a=c3a, c3a_edge=edge3a, c3b=c3b, passed=bool(c1 and c2 and c3a and c3b),
                    improved=bool((c1 or t["changes"] < now["changes"]) and (c2 or t["absent"] < now["absent"]) and ((c3a and c3b) or v > now["yes_rate"] + .01)))
    tier = [("a", "b"), ("c",), ("d",)]
    adopted = None
    for grp in tier:
        ok = [k for k in grp if J[k]["passed"]]
        if ok:
            adopted = max(ok, key=lambda k: (round(R[k]["total"]["yes_rate"], 2), R[k]["total"]["acc"])); break

    def node(grp):
        if adopted in grp:
            return "채택"
        if any(J[k]["passed"] for k in grp):
            return "보류(기준은 넘었으나 더 싼 후보가 채택됨)"
        return "보류" if any(J[k]["improved"] for k in grp) else "기각"

    D = dict(adopted=adopted, line=line, floor_luna=floor_luna, node_ga=node(("a", "b")), node_na=node(("c", "d")), judge=J,
             nearest=max(CANDS, key=lambda k: R[k]["total"]["yes_rate"]) if not adopted else None)

    def boot(x, y, n=2000, seed=20261111):
        rng = random.Random(seed); ds = []
        for _ in range(n):
            cs = [rng.choice(ALL) for _ in ALL]
            f = lambda k: sum(R[k]["per"][c]["yes"] for c in cs) / sum(R[k]["per"][c]["segs"] for c in cs)
            ds.append(f(x) - f(y))
        ds.sort(); return ds[int(.025 * n)], ds[int(.975 * n)]

    B = {f"{x}-{y}": boot(x, y) for x in CANDS for y in ("now", "luna1s")}
    L = ["# 고정 심판 결과 (judge.py가 만든 파일)", "",
         "- 이름 바뀜: 구간 안에서 이웃한 두 초의 이름이 다른 횟수, 11편 합. 낮을수록 좋다.",
         "- 보조: 이웃한 두 구간의 이름이 다른 곳 수 / 그 가운데 확인 모델이 두 사진을 같은 재료라고 답한 곳 수. 뒤의 수가 낮을수록 좋다.",
         "- 없는 재료 호출: (구간, 이름)당 1회, 11편 합과 영상당 평균. 낮을수록 좋다.",
         "- 교차 확인: 275구간 가운데 확인 모델이 \"맞다\"고 답한 구간의 비율. 높을수록 좋다.",
         "- 공개 주석 대조: 주석이 있는 1,746초 가운데 이름이 맞은 초의 비율. 높을수록 좋다.", "",
         "| 방식 | 확인 모델 | 이름 바뀜(회) | 보조: 다른 곳/같은 재료 | 없는 재료(회, 영상당) | 맞다/아니다/판단 불가/이름 없음 | 맞다 비율 | 맞다/(맞다+아니다) | 공개 주석 대조 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, r in R.items():
        t = r["total"]
        L.append(f"| {r['label']} | {r['checker']} | {t['changes']} | {t['diff']}/{t['same']} | {t['absent']} ({t['absent_per_clip']:.2f}) | {t['yes']}/{t['no']}/{t['unsure']}/{t['blank']} | {t['yes_rate']:.3f} | {t['yes_of_decided']:.3f} | {t['ok']}/{t['n']} = {t['acc']:.3f} |")
    L += ["", f"기준 (1) 이름 바뀜 < {now['changes'] / 2:.1f}회 · (2) 영상당 < 1회 · (3) 맞다 비율 ≥ {line:.3f}(지금+0.10), Luna 1초 {floor_luna:.3f}보다 낮지 않음", "", "| 후보 | (1) | (2) | (3) 지금+0.10 | (3) 경계 여부 | (3) Luna 이상 | 전부 통과 | 나아짐 |", "|---|---|---|---|---|---|---|---|"]
    for k, j in J.items():
        L.append(f"| {k} | {j['c1']} | {j['c2']} | {j['c3a']} | {j['c3a_edge']} | {j['c3b']} | {j['passed']} | {j['improved']} |")
    L += ["", f"- 채택: {adopted}", f"- 1-가: {D['node_ga']}", f"- 1-나: {D['node_na']}", f"- 가장 가까운 후보(채택 없을 때): {D['nearest']}", "", "## 맞다 비율 차이 (앞 − 뒤, 영상 단위 부트스트랩 2,000회 95% 구간)", ""]
    for key, (lo, hi) in B.items():
        x, y = key.split("-"); L.append(f"- {x} − {y}: {R[x]['total']['yes_rate'] - R[y]['total']['yes_rate']:+.3f} ({lo:+.3f}~{hi:+.3f})")
    L += ["", "## 영상별 맞다 수 / 25구간 (`*` 아직 라벨링 안 한 영상, 점수만)", "", "| 방식 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
    for k, r in R.items():
        L.append(f"| {k} | " + " | ".join(str(r["per"][c]["yes"]) for c in ALL) + " |")
    L += ["", "## 없는 재료로 센 이름 (구간 수, 가림 = 아직 라벨링 안 한 영상)", ""]
    for k, r in R.items():
        L.append(f"- {k}: " + (", ".join(f"{a} {b}" for a, b in r["absent_names"].items()) or "없음"))
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (ME / "results.json").write_text(json.dumps(dict(arms=R, decision=D, boot=B), ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    if cmd == "plan":
        v, s = verify_jobs(), same_jobs()
        print("교차 확인", {w: sum(1 for j in v if j[0] == w) for w in ("opus", "luna")}, "이웃 구간", {w: sum(1 for j in s if j[0] == w) for w in ("opus", "luna")}, "이름", len(all_names()))
    elif cmd == "classify":
        do_classify()
    elif cmd == "call":
        do_call(sys.argv[2])
    elif cmd == "score":
        score()
