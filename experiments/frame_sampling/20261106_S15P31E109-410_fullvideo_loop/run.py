"""전체 길이 팀 촬영 영상으로 410 리워드 판정을 402 루프 전후에 적용해 비교한다 (S15P31E109-469). 정의는 preregistration.md.

  python run.py check            영상·프레임·임베딩 준비 상태만 본다(호출 없음)
  python run.py embed            Gemma 임베딩(로컬 GPU, 모델 API 호출 없음) → <DATA>/emb/<영상>.npy
  python run.py read             402 run_luna.py로 3초 판독(Luna) → runs/v1_read3/<영상>/labels.json
  python run.py loop loop1|td2   402 루프 1판(loop.py) / 2판 위에서 아래로(loop2.py td2) → runs/v1_loop1|v1_loop_td2/<영상>/result.json
  python run.py records          판정할 기록을 만든다(호출 없음) → runs/v1_judge/plan.json
  python run.py judge            410 판정(Luna, 글만) → runs/v1_judge/<영상>/<기록>/r<반복>/result.json
  python run.py score            → runs/v1_judge/results.json

402·410 코드는 고치지 않고 불러 쓴다. 결과가 402·410 폴더에 쓰이지 않게 출력 경로만 이 폴더로 돌린다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import yaml

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
DATA = pathlib.Path(os.environ.get("FV_DATA", REPO.parent / "shared-data/fullvideo469"))  # 프레임·임베딩(저장소 밖)
VIDEO_REPO = pathlib.Path(os.environ.get("VIDEO_REPO", REPO.parent / "S15P31E109"))  # 원본 영상이 실제 파일로 있는 체크아웃
E402 = REPO / "experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop"
E410 = REPO / "experiments/frame_sampling/20261104_S15P31E109-410_reward_judge"
VIDS = [v["id"] for v in CFG["videos"]]
PATHS = {v["id"]: v["path"] for v in CFG["videos"]}

# 402 모듈이 import 때 읽는 경로를 먼저 맞춘다
os.environ["EGEMMA_DIR"] = str(DATA / "emb")
os.environ.setdefault("WS", str(REPO.parent))
sys.path.insert(0, str(E402))
sys.path.insert(0, str(E410))
import types  # noqa: E402

import loop as L  # noqa: E402
import loop2 as L2  # noqa: E402

# 410 judge.py는 import 때 AI100 클립 목록만 얻으려고 402 fill·hybrid를 불러온다. 이 둘은 다시 404·370 AI100 결과 파일을 읽으므로
# 그 목록만 빈 값으로 둔 가짜 모듈을 먼저 넣는다. judge.py의 지시문·답 검사·AUROC·변형 규칙 코드는 그대로 쓴다.
sys.modules.setdefault("hybrid", types.SimpleNamespace(D20=[]))
sys.modules.setdefault("fill", types.SimpleNamespace(D20C=[]))
import judge as J  # noqa: E402  (410 판정기)
import dense as D  # noqa: E402

# 출력·입력 경로를 이 실험으로 돌린다(402 결과 폴더에 쓰지 않게). lean_instructions.txt는 402와 바이트가 같은 사본을 둔다.
L.FRAMES = DATA / "frames_1fps_640"
L.CACHE = DATA / "cache448"
L.HERE = HERE
L.RUN = "v1_loop1"
L2.HERE = HERE
L2.RUN = "v1_loop"

def known_flags() -> set[str] | None:
    """이 PC codex CLI가 아는 기능 이름. 402 LEAN_DISABLE 중 모르는 이름이 있으면 codex가 'Unknown feature flag'로 바로 끝난다
    (2026-11-06 첫 판독 실행 runs/v1_read3_fail_flag, codex-cli 0.153.3의 browser_annotation_api)."""
    try:
        out = subprocess.run(["node", str(L.CODEX), "features", "list"], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
    except Exception:
        return None
    names = {ln.split()[0] for ln in out.splitlines() if ln.strip()}
    return names or None


KNOWN = known_flags()
LEAN = tuple(f for f in L.LEAN_DISABLE if KNOWN is None or f in KNOWN)  # 모르는 이름만 뺀다. 나머지는 402와 같다
DROPPED = sorted(set(L.LEAN_DISABLE) - set(LEAN))
L.LEAN_DISABLE = LEAN
# 모델: 410·402는 gpt-6-luna였지만 이 PC 계정(진미리 ChatGPT)에서는 쓸 수 없다(400 model_not_found). 사전 등록 추가분 참고.
L.MODEL = CFG["model"]
STEP = 3
JUDGE = CFG["judge"]
# 판정 백엔드. v1은 Codex gpt-6-astra(사용 한도로 31건에서 멈춤, runs/v1_judge 보존). v2는 Claude Code 헤드리스(사전 등록 추가분 2).
OUT = HERE / "runs" / JUDGE.get("run", "v1_judge")
JUDGE_SYSTEM = (HERE / "judge_system.txt").read_text(encoding="utf-8")
LIMIT = __import__("re").compile(r"usage limit|rate.?limit|limit reached|quota|authenticat|OAuth|\b401\b|\b429\b", __import__("re").I)


# npm claude.cmd가 부르는 실행 파일을 직접 부른다(cmd를 거치면 빈 인자 ""가 사라져 도구·설정이 다시 켜짐)
CLAUDE_EXE = str(pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe")


def ask_claude(folder: pathlib.Path, prompt: str, images: list) -> tuple[object, dict]:
    """loop.ask와 같은 모양(값, 영수증)을 돌려준다. 도구·MCP·설정 파일 없이 지시문만 보낸다. 이미지는 쓰지 않는다(판정은 글만)."""
    if L.STOP.is_set():
        raise RuntimeError("quota/auth로 중단")
    assert not images
    folder.mkdir(parents=True, exist_ok=True)
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "claude_lean_cwd"
    cwd.mkdir(exist_ok=True)
    args = [CLAUDE_EXE, "-p", "--model", JUDGE["model"], "--output-format", "json", "--system-prompt", JUDGE_SYSTEM, "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
    t0 = time.monotonic()
    res = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd)
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    (folder / "stdout.json").write_text(res.stdout, encoding="utf-8")
    try:
        d = json.loads(res.stdout)
    except json.JSONDecodeError:
        d = {}
    text = str(d.get("result") or "")
    err = bool(d.get("is_error")) or res.returncode != 0
    if err and LIMIT.search(text + " " + res.stderr):
        L.STOP.set()
    mu = d.get("modelUsage") or {}
    u = next(iter(mu.values()), {}) if mu else {}
    rec = dict(images=0, elapsed_s=round(time.monotonic() - t0, 2), returncode=res.returncode,
               usage=dict(input_tokens=(u.get("inputTokens") or 0) + (u.get("cacheReadInputTokens") or 0) + (u.get("cacheCreationInputTokens") or 0),
                          cached_input_tokens=u.get("cacheReadInputTokens") or 0, output_tokens=u.get("outputTokens") or 0) if u else None,
               requested_model=JUDGE["model"], actual_runtime_model=[v.get("canonicalModel") or k for k, v in mu.items()] or None,
               list_price_usd=d.get("total_cost_usd"), backend="claude-code " + JUDGE.get("cli_version", ""), error=text[:300] if err else None)
    value = None
    if not err and text:
        try:
            value = L.first_json(text)
        except (ValueError, json.JSONDecodeError):
            rec["parse_error"] = True
    if value is None and res.stderr.strip():
        (folder / "stderr.txt").write_text(res.stderr[-5000:], encoding="utf-8")
    (folder / "answer.json").write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "receipt.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return value, rec


ASK_JUDGE = ask_claude if JUDGE.get("backend") == "claude" else L.ask
READ = HERE / "runs" / "v1_read3"
PROMPT_SEG = (HERE / "prompt_reward_seg.txt").read_text(encoding="utf-8")
REPEATS = CFG["judge"]["repeats"]
MAIN = ("read3", "loop1_before", "loop1_after", "td2_before", "td2_after")  # 반복 판정하는 기록
VARIANTS = ("head30", "mid30", "tail30", "nocook")  # 3초 판독에만, 한 번씩
PAIRS = (("loop1_before", "loop1_after"), ("td2_before", "td2_after"))


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------- 준비 ----------

def frames(v: str) -> list[pathlib.Path]:
    return sorted((L.FRAMES / v).glob("*.jpg"))


def check() -> dict:
    out = {}
    for v in VIDS:
        f = VIDEO_REPO / PATHS[v]
        out[v] = dict(video_bytes=f.stat().st_size if f.exists() else None, frames=len(frames(v)),
                      emb=(DATA / "emb" / f"{v}.npy").exists())
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def embed() -> None:
    """400 embed.py와 같은 모델·판·설정. 프레임은 400과 같은 ffmpeg 명령으로 이미 뽑은 것을 쓴다."""
    import torch
    from PIL import Image
    from sentence_transformers import SentenceTransformer
    e = CFG["embedding"]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    m = SentenceTransformer(e["model"], revision=e["revision"], device=dev, model_kwargs={"torch_dtype": torch.float32},
                            config_kwargs={"audio_config": None})
    (DATA / "emb").mkdir(parents=True, exist_ok=True)
    log = HERE / "runs" / "embed_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    for v in VIDS:
        f = DATA / "emb" / f"{v}.npy"
        if f.exists():
            continue
        t0, fs, parts = time.time(), frames(v), []
        for i in range(0, len(fs), e["batch"]):
            ims = [Image.open(x).convert("RGB") for x in fs[i:i + e["batch"]]]
            parts.append(m.encode([{"image": im} for im in ims], batch_size=e["batch"], normalize_embeddings=True, convert_to_numpy=True))
        arr = np.concatenate(parts).astype(np.float32)
        np.save(f, arr)
        rec = dict(video=v, frames=len(arr), dim=int(arr.shape[1]), seconds=round(time.time() - t0, 1), sha256=sha(f), model=e["model"],
                   revision=e["revision"], device=torch.cuda.get_device_name(0) if dev == "cuda" else "cpu",
                   at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(rec, flush=True)


def read() -> None:
    """402 run_luna.py(4판 3초 판독과 같은 조건)를 그대로 부른다."""
    r = CFG["read"]
    sel = HERE / "runs" / "selection.json"
    sel.parent.mkdir(parents=True, exist_ok=True)
    sel.write_text(json.dumps(dict(videos=VIDS, paths=PATHS), ensure_ascii=False, indent=1), encoding="utf-8")
    # run_luna.py를 같은 프로세스에서 불러 LEAN_DISABLE만 위와 같이 맞춘다(그 밖의 코드는 그대로)
    os.environ.update(LUNA_REPO=str(VIDEO_REPO), LUNA_WORK=str(DATA))
    import run_luna as RL
    RL.LEAN_DISABLE = tuple(f for f in RL.LEAN_DISABLE if KNOWN is None or f in KNOWN)
    RL.MODEL = CFG["model"]
    print("codex에서 뺀 --disable 이름:", DROPPED, flush=True)
    sys.argv = ["run_luna.py", "--run", "v1_read3", "--runs-dir", str(HERE / "runs"), "--selection", str(sel), "--batch", str(r["batch"]),
                "--width", str(r["width"]), "--every", str(r["every"]), "--prompt", r["prompt"], "--workers", str(r["workers"])]
    RL.main()


# ---------- 루프 ----------

_base = L2.base


def _base_keep(c, d, tag):
    segs = _base(c, d, tag)
    c.base_labeled = copy.deepcopy(segs)  # 루프 전 기록(라벨 포함)을 남긴다. loop2 결과에는 경계만 있다.
    return segs


_td2 = L2.run_td2


def _td2_keep(c):
    res = _td2(c)
    res["base_segments"] = c.base_labeled
    return res


L2.base = _base_keep
L2.run_td2 = _td2_keep


def loop(method: str) -> None:
    w = CFG["loop"]["workers"]
    with ThreadPoolExecutor(w) as pool:
        if method == "loop1":
            list(pool.map(L.run_clip, VIDS))
        elif method == "td2":
            list(pool.map(lambda v: L2.run_clip("td2", v), VIDS))
        else:
            raise SystemExit("loop1 또는 td2")


# ---------- 판정할 기록 ----------

def n_of(v: str) -> int:
    return len(frames(v))


def read_rows(v: str) -> list[dict]:
    return json.loads((READ / v / "labels.json").read_text(encoding="utf-8"))


def seg_text(segs: list[dict]) -> str:
    """구간 기록을 410 줄 모양(시작-끝 | 동사 대상 | 묘사)으로. 이웃이 같은 동사·대상이면 합친다(dense.log_text와 같은 규칙)."""
    lines = []
    for sg in segs:
        key = (sg.get("verb") or "", str(sg.get("object") or "").lower().strip())
        if lines and lines[-1]["key"] == key and sg["s"] == lines[-1]["e"]:
            lines[-1]["e"] = sg["e"]
        else:
            lines.append(dict(key=key, s=int(sg["s"]), e=int(sg["e"]), desc=str(sg.get("desc") or "")))
    return "\n".join(f"{x['s']}-{x['e']} | {x['key'][0]} {x['key'][1]} | {x['desc']}" for x in lines)


def record(v: str, name: str) -> tuple[str, int, str] | None:
    """(기록 글, 영상 길이, 지시문 종류). 만들 수 없으면 None."""
    n = n_of(v)
    if name == "read3" or name in VARIANTS:
        J.rows_of = read_rows  # 410 변형 규칙을 그대로 쓴다
        J.length = n_of
        rows, nn = J.variant(v, "full" if name == "read3" else name)
        if not rows or (name != "read3" and len(rows) == len(read_rows(v))):
            return None
        return D.log_text(rows, nn), nn, "read"
    which, side = name.split("_")
    f = HERE / "runs" / ("v1_loop1" if which == "loop1" else "v1_loop_td2") / v / "result.json"
    if not f.exists():
        return None
    R = json.loads(f.read_text(encoding="utf-8"))
    segs = R["base_segments"] if side == "before" else R["segments"]
    return seg_text(segs), n, "seg"


def plan() -> dict:
    res = {}
    for v in VIDS:
        res[v] = {}
        for name in MAIN + VARIANTS:
            r = record(v, name)
            res[v][name] = dict(skip="기록 없음" if r is None else None, lines=(r[0].count("\n") + 1) if r else 0,
                                n=r[1] if r else None, repeats=REPEATS if name in MAIN else 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def judge_one(v: str, name: str, rep: int) -> dict | None:
    out = OUT / v / name / f"r{rep}"
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    text, n, kind = record(v, name)
    tpl = J.PROMPT if kind == "read" else PROMPT_SEG
    prompt = tpl.replace("{LOG}", text).replace("{N}", str(n))
    recs, value = [], None
    for attempt in range(2):  # 410과 같이: 답 형식이 틀리면 한 번 다시 묻는다
        value, rec = ASK_JUDGE(out / f"call_try{attempt}", prompt, [])
        recs.append(rec)
        if J.valid(value) or L.STOP.is_set():
            break
    ok = J.valid(value)
    if not ok and L.STOP.is_set():
        # 사용 한도·인증으로 끊긴 호출은 판정 실패가 아니다. result.json을 쓰지 않아 다음 실행에서 다시 판정한다
        # (2026-11-06 첫 한도 중단 때 3건이 실패로 저장돼 runs/v1_judge_quota_fail2로 옮김).
        raise RuntimeError("quota/auth로 중단")
    res = dict(clip=v, record=name, rep=rep, n=n, prompt_kind=kind, log_lines=text.count("\n") + 1, ok=ok,
               answer=value if ok else None, calls=recs)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(v, name, f"r{rep}", "ok" if ok else "실패", (value or {}).get("completeness") if ok else "", flush=True)
    return res


def judge() -> None:
    p = plan()
    jobs = [(v, name, k) for v in VIDS for name, x in p[v].items() if x["skip"] is None for k in range(x["repeats"])]
    random.Random(CFG["judge"]["seed"]).shuffle(jobs)  # 같은 영상·기록이 몰려 나가지 않게, 변형 이름은 지시문에 없다
    # 사용 한도로 여러 번 끊겨도 모든 기록의 1회차가 먼저 갖춰지게 반복 번호 순으로 보낸다(같은 번호 안에서는 섞은 순서 유지).
    # 2026-11-06 두 번째 한도 중단 뒤 추가. 판정 내용·횟수는 사전 등록 그대로다.
    jobs.sort(key=lambda j: j[2])
    print(f"판정 호출 대상 {len(jobs)}개", flush=True)
    with ThreadPoolExecutor(CFG["judge"]["workers"]) as ex:
        list(ex.map(lambda j: judge_one(*j), jobs))


# ---------- 채점 ----------

def answers() -> dict:
    out = {}
    for f in OUT.glob("*/*/r*/result.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r["ok"]:
            out.setdefault(r["clip"], {}).setdefault(r["record"], {})[r["rep"]] = r["answer"]
    return out


def boot_ci(xs: list[float], seed: int = 0, n: int = 2000) -> list[float] | None:
    if not xs:
        return None
    rng = np.random.default_rng(seed)
    a = np.asarray(xs, float)
    m = [a[rng.integers(0, len(a), len(a))].mean() for _ in range(n)]
    return [round(float(np.percentile(m, 2.5)), 2), round(float(np.percentile(m, 97.5)), 2)]


def mean_of(A: dict, key) -> float | None:
    xs = [float(a[key]) for a in A.values()]
    return float(np.mean(xs)) if xs else None


def score() -> dict:
    A = answers()
    vids = [v for v in VIDS if v in A]
    num = lambda x: float(x)  # noqa: E731
    per = {}
    for v in vids:
        row = {}
        for name in MAIN + VARIANTS:
            reps = A[v].get(name, {})
            if not reps:
                continue
            row[name] = dict(n_rep=len(reps), completeness=[reps[k]["completeness"] for k in sorted(reps)],
                             completeness_mean=round(mean_of(reps, "completeness"), 1),
                             prep=round(mean_of(reps, "prep"), 2), cook=round(mean_of(reps, "cook"), 2), finish=round(mean_of(reps, "finish"), 2),
                             extractable=round(mean_of(reps, "extractable"), 2),
                             dish=[str(reps[k].get("dish", "")) for k in sorted(reps)],
                             steps=round(float(np.mean([len(reps[k].get("steps") or []) for k in reps])), 1))
        per[v] = row
    # 질문 1: 전체 길이 영상에서 410 전제 — 원본(3초 판독, 첫 반복) vs 변형
    pos = [num(A[v]["read3"][0]["completeness"]) for v in vids if 0 in A[v].get("read3", {})]
    neg = [num(A[v][w][0]["completeness"]) for v in vids for w in VARIANTS if 0 in A[v].get(w, {})]
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(2000):
        vs = list(rng.choice(vids, len(vids), replace=True))
        p_ = [num(A[v]["read3"][0]["completeness"]) for v in vs if 0 in A[v].get("read3", {})]
        n_ = [num(A[v][w][0]["completeness"]) for v in vs for w in VARIANTS if 0 in A[v].get(w, {})]
        a = J.auroc(p_, n_)
        if a is not None:
            boots.append(a)
    by_var = {w: dict(auroc=J.auroc(pos, [num(A[v][w][0]["completeness"]) for v in vids if 0 in A[v].get(w, {})]),
                      paired_win=float(np.mean([(np.sign(num(A[v]["read3"][0]["completeness"]) - num(A[v][w][0]["completeness"])) + 1) / 2
                                                for v in vids if 0 in A[v].get(w, {}) and 0 in A[v].get("read3", {})] or [np.nan])))
              for w in VARIANTS}
    q1 = dict(auroc=J.auroc(pos, neg), ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))] if boots else None,
              n_pos=len(pos), n_neg=len(neg), by_variant=by_var,
              full_mean=round(float(np.mean(pos)), 1) if pos else None,
              full_extractable=float(np.mean([A[v]["read3"][0]["extractable"] for v in vids if 0 in A[v].get("read3", {})])))
    # 판정 잡음: 같은 기록을 여러 번 판정했을 때 완결성 표준편차(기록별 표본 표준편차의 제곱평균의 제곱근)
    sds = [np.std([num(a["completeness"]) for a in A[v][nm].values()], ddof=1) for v in vids for nm in MAIN if len(A[v].get(nm, {})) >= 2]
    noise = float(np.sqrt(np.mean(np.square(sds)))) if sds else None
    # 질문 2: 루프 전후
    q2 = {}
    for b, a in PAIRS:
        d = {v: per[v][a]["completeness_mean"] - per[v][b]["completeness_mean"] for v in vids if a in per[v] and b in per[v]}
        xs = list(d.values())
        stage = {s: dict(before=float(np.mean([per[v][b][s] for v in d])) if d else None,
                         after=float(np.mean([per[v][a][s] for v in d])) if d else None) for s in ("prep", "cook", "finish", "extractable")}
        mean = float(np.mean(xs)) if xs else None
        ci = boot_ci(xs)
        up, down = sum(x > 0 for x in xs), sum(x < 0 for x in xs)
        if ci and ci[0] > 0 and up >= CFG["judge"]["min_up"]:
            verdict = "루프 후 기록의 완결성 점수가 높다"
        elif ci and ci[1] < 0:
            verdict = "루프 후 기록의 완결성 점수가 낮다"
        else:
            verdict = "차이를 확인하지 못함"
        q2[f"{b}->{a}"] = dict(delta_by_video={k: round(x, 1) for k, x in d.items()}, delta_mean=round(mean, 2) if mean is not None else None,
                               ci95=ci, up=up, down=down, same=len(xs) - up - down, stage_rates=stage, verdict=verdict)
    res = dict(videos=vids, per_video=per, q1_premise=q1, judge_noise_sd=round(noise, 2) if noise else None, q2_loop=q2,
               loop_stats=loop_stats(), cost=cost())
    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def loop_stats() -> dict:
    out = {}
    for tag, d in (("loop1", "v1_loop1"), ("td2", "v1_loop_td2")):
        for f in sorted((HERE / "runs" / d).glob("*/result.json")):
            R = json.loads(f.read_text(encoding="utf-8"))
            c0 = R.get("first_context") or R.get("ctx0") or {}
            c1 = R.get("last_context") or R.get("ctx") or {}
            out.setdefault(tag, {})[R["clip"]] = dict(n=R["n"], segs_before=len(R["base_segments"]), segs_after=len(R["segments"]),
                                                      problems_before=len(c0.get("problems", [])), problems_after=len(c1.get("problems", [])),
                                                      calls=R["luna_calls"], wall_s=R["wall_s"])
    return out


def _sum(files) -> dict:
    calls = ti = tc = to = 0
    wait = 0.0
    for f in files:
        r = json.loads(f.read_text(encoding="utf-8"))
        calls += 1
        wait += r.get("elapsed_s") or 0
        u = r.get("usage") or {}
        ti += u.get("input_tokens", 0) or 0
        tc += u.get("cached_input_tokens", 0) or 0
        to += u.get("output_tokens", 0) or 0
    return dict(calls=calls, input_tokens=ti, cached_input_tokens=tc, output_tokens=to, model_wait_s=round(wait, 1))


def cost() -> dict:
    R = HERE / "runs"
    return dict(read3=_sum(R.glob("v1_read3/*/call*/receipt.json")), loop1=_sum(R.glob("v1_loop1/*/calls/*/receipt.json")),
                td2=_sum(R.glob("v1_loop_td2/*/calls/*/receipt.json")),
                judge=_sum(OUT.glob("*/*/r*/call_try*/receipt.json")),
                judge_v1_astra_stopped=_sum(R.glob("v1_judge/*/*/r*/call_try*/receipt.json")),
                read_loop_model=dict(requested=L.MODEL, actual="미확인(codex exec 이벤트에 실제 모델 식별이 없음)"),
                judge_model=dict(requested=JUDGE.get("model", L.MODEL), backend=JUDGE.get("backend", "codex"),
                                 actual=sorted({m for f in OUT.glob("*/*/r*/call_try*/receipt.json")
                                                for m in (json.loads(f.read_text(encoding="utf-8")).get("actual_runtime_model") or [])}) or "미확인"),
                judge_list_price_usd=round(sum(json.loads(f.read_text(encoding="utf-8")).get("list_price_usd") or 0
                                               for f in OUT.glob("*/*/r*/call_try*/receipt.json")), 2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "check":
        check()
    elif cmd == "embed":
        embed()
    elif cmd == "read":
        read()
    elif cmd == "loop":
        loop(sys.argv[2])
    elif cmd == "records":
        print(json.dumps(plan(), ensure_ascii=False, indent=1))
    elif cmd == "judge":
        judge()
    elif cmd == "score":
        print(json.dumps(score(), ensure_ascii=False, indent=1))
