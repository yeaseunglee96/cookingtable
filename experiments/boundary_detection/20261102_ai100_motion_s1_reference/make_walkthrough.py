"""코드 따라 읽기 자료(tools/code_reader/lessons/S15P31E109-376-ai100-motion-s1.json)를 만든다. 376 make_walkthrough.py와 같은 방식.
움직임 S1 실험(이 폴더), 듬성 단계 정의 실험(20261102_coarse_stage_definition), 3초 판독 결합 실험(20261102_motion_s1_luna3s_combo)을 함께 다룬다."""
import hashlib
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
COARSE = HERE.parent / "20261102_coarse_stage_definition"
COMBO = HERE.parent / "20261102_motion_s1_luna3s_combo"
WID = "S15P31E109-376-ai100-motion-s1"


def ref(folder, fname, func):
    p = folder / fname
    raw = p.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if re.match(rf"^def {re.escape(func)}\b", l))
    end = next((j for j in range(start + 1, len(lines)) if re.match(r"^(def |class |[A-Z_]+ = |@|if __name__|# ----------)", lines[j])), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return {"path": p.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start + 1, "end_line": end}


SRC = {
    "extract": (HERE, "pipeline.py", "extract"), "motion": (HERE, "pipeline.py", "motion_features"),
    "channels": (HERE, "pipeline.py", "channels"), "train": (HERE, "run.py", "train"), "folds": (HERE, "run.py", "folds"),
    "run": (HERE, "run.py", "run"), "rescore": (HERE, "rescore_rr.py", "main"), "process": (HERE, "pipeline.py", "process"),
    "defs": (COARSE, "stage.py", "definitions"), "agg": (COARSE, "stage.py", "agg_order"), "score": (COARSE, "stage.py", "score"),
    "posthoc": (COARSE, "posthoc_text_only.py", "agg_order_w"),
    "c-mot": (COMBO, "combo.py", "motion_strengths"), "c-l3": (COMBO, "combo.py", "l3"), "c-main": (COMBO, "combo.py", "main"),
}
STEPS = [
    ("extract", "영상에서 1초 1장·1초 4장 프레임 뽑기", "ffmpeg로 1fps 640px 컬러와 4fps 320px 흑백 JPG를 뽑습니다. 파일 번호 n은 n초(4fps는 n/4초)입니다.",
     "AI100 video.mp4(LFS로 받은 실제 파일)", "프레임 폴더와 장 수", "375 판정 B와 같은 입력을 만들려고",
     "왜 두 번 뽑나요?", "CLIP 임베딩은 1초에 1장이면 되지만, 움직임(광류)은 1초 안의 변화를 봐야 해서 4장이 필요합니다."),
    ("motion", "4fps 프레임에서 초마다 움직임 27개 값", "이웃 프레임의 4×4 칸 차이 16개와 전체 차이 1개, Farneback 광류의 크기 평균·90분위와 8방향 히스토그램을 초마다 평균합니다.",
     "4fps 흑백 프레임", "[n, 27] 배열", "임베딩만으로 놓치는 손동작 변화를 잡으려고",
     "가장 느린 단계는요?", "광류입니다. 10분 영상에서 약 36~41초(전체 약 60초 중)가 걸렸습니다."),
    ("channels", "임베딩·움직임을 학습 특징으로 묶기", "CLIP 임베딩의 앞뒤 1~4초 코사인 변화(표준화·순위), Foote 새로움, 움직임 27개와 그 이웃 초 차이를 이어 붙이고 ±3초 문맥을 더합니다.",
     "임베딩 [n,512], 움직임 [n,27]", "[n, 448] (움직임 없으면 [n, 70])", "375 shape_learn.channels와 열 순서를 맞추려고",
     "KTS 특징은요?", "375 판정 B처럼 껐습니다."),
    ("train", "듬성·자세한 층마다 LightGBM 학습", "f5 기준 경계의 분당 2개(듬성)·8개(자세히) 층에서 경계 ±1초를 1로 두고 이진 분류기를 하나씩 300회 학습합니다.",
     "학습 클립 특징, 기준 경계", "모델 두 개", "Luna 1초 판독 기준을 흉내 내는 S1을 만들려고",
     "정답이 사람 검수인가요?", "아닙니다. AI100 Luna 판독으로 만든 기준이며 AI100 정책에 따라 학습·평가에 씁니다."),
    ("folds", "출처 단위 5겹 나누기", "같은 유튜브 출처의 클립이 학습과 예측에 함께 들어가지 않게 source_key를 섞어 다섯 묶음으로 나눕니다.",
     "개발 101클립, source_key", "5개 클립 집합", "개발 점수가 부풀지 않게", "왜 출처로 나누나요?", "한 출처의 클립끼리 화면이 비슷하기 때문입니다."),
    ("run", "채점: f5 bench.py 그대로", "강도 = p_듬성 + 0.5 × p_자세히로 봉우리를 뽑고, f5의 counts·summarize로 분당 1~12개 ±2초 F1과 위치 비율을 냅니다. test는 choice.json이 커밋돼야 돕니다.",
     "강도, 기준 경계", "runs/<단계>/results.json", "f5 벤치마크와 같은 자·같은 분할로 비교하려고",
     "f5 파일이 바뀌면요?", "f5_files_pinned가 기준 커밋과 다르면 멈춥니다."),
    ("rescore", "위쪽 기준을 rr로 바꿔 다시 계산", "저장한 시험 모델로 예측을 다시 만들어 b72 표를 그대로 재현하는지 먼저 확인하고, 같은 예측으로 위쪽 기준만 rr로 바꿉니다.",
     "runs/test/models, f5 rr 판독", "runs/test/results_rr.json", "사전 등록상 주 값이 rr였으나 시험 때 없었으므로",
     "재학습했나요?", "아닙니다. 기준값 교체일 뿐 예측은 같습니다."),
    ("process", "10분 영상 처리 시간", "한 영상을 추출→광류→CLIP→특징→모델까지 단계별 시간을 재며 처리합니다. timing.py가 이것을 3번 부릅니다.",
     "영상 파일, 모델 두 개", "강도와 단계별 시간", "서비스 조건 '10분 영상 10분 이하' 확인", "결과는요?", "2·3회째 60~64초(RTX 4050 Laptop)."),
    ("defs", "듬성 경계 정의 네 가지", "한 판독만 보고 CUR(라벨이 가장 크게 바뀐 곳), AGG(이웃 구간 합치기), OBJ(같은 대상 구간 묶기), S4L(라벨 글을 Luna에 다시 읽힌 큰 단계) 경계를 냅니다.",
     "판독 라벨, 강도, 임베딩, S4-LLM 응답", "{정의: 분당 d개 경계, 자연 개수 경계}", "듬성 기준이 두 판독 사이에서 흔들리는 문제",
     "어떻게 비교하나요?", "같은 정의를 기준 판독과 다시 읽기에 따로 적용해 두 경계끼리 ±2초 F1을 잽니다."),
    ("agg", "이웃 구간 합치기", "분당 12개 세밀 경계에서 시작해, 구간 평균 영상·라벨 글 임베딩이 가장 비슷한 이웃 쌍부터 합칩니다. tau초보다 짧은 구간은 먼저 합칩니다.",
     "강도, 영상·글 임베딩, tau", "없앨 경계 순서", "376 hier.py를 옮김", "왜 결과를 조심해 읽나요?",
     "영상 임베딩이 두 판독에 똑같아서, 일치도가 오른 일부는 판독 안정성이 아니라 공유 특징 덕입니다."),
    ("score", "두 판독 일치도 채점", "정의마다 다시 읽기 경계를 기준 판독 경계와 맞춰 F1, 같은 개수 무작위, 우연 보정 일치도, 지금 정의와의 차이를 클립 부트스트랩으로 냅니다.",
     "개발 또는 시험 클립", "runs/<단계>/results.json", "사전 등록 결정 규칙대로 고르고 한 번 확인하려고",
     "지금 정의 값이 f5와 같나요?", "시험 0.532, 개발 0.482로 f5 위쪽 기준 듬성 값과 같습니다."),
    ("posthoc", "사후 분석: 합칠 비용 바꾸기", "합칠 비용을 라벨 글 거리만, 또는 영상 거리만으로 바꿔 공유 영상 특징의 몫을 잽니다.",
     "같은 입력, 무게(wi, wt)", "runs/posthoc_text_only/*.json", "34 요청: 단서 1 확인", "결과는요?",
     "영상만 0.83 안팎(순환), 라벨 글만 개발 +0.066·시험 +0.041(미확인)."),
    ("c-mot", "결합 실험: 움직임 S1 강도 준비", "개발은 앞 실험과 같은 출처 단위 5겹으로 다시 학습해 겹 밖 예측을, 시험은 앞 실험의 저장 모델(개발 전체 학습)로 예측해 강도 = 듬성 + 0.5 × 자세히를 만듭니다.",
     "클립, 고정 기준 경계, source_key", "{클립: 움직임 S1 강도}(runs/<단계>/motion_strength.npz 캐시)", "결합에 쓸 움직임 강도를 시험 정보 없이 만들려고",
     "왜 개발에서 다시 학습하나요?", "개발 클립 자신이 학습에 들어간 모델로 예측하면 점수가 부풀기 때문입니다."),
    ("c-l3", "결합 실험: 3초 판독 라벨 강도", "실제 3초마다 판독(e3)으로 1초 라벨을 채우고 f5 luna_part(대상·행위 바뀜 + 라벨 글 의미 거리)를 계산합니다. 채우기 near는 가까운 판독, mot는 이웃 판독이 다르면 바뀐 시점을 그 사이 움직임 최고점에 둡니다.",
     "클립, 길이, 채우기 방식, 움직임 강도", "1초마다 라벨 강도", "f5 방법 2의 사진 변화 채우기를 움직임으로 바꿔 보려고",
     "고른 채우기는요?", "mot입니다. 개발 자세히 F1에서 near보다 조금 높았습니다(무게 4에서 0.750 대 0.746)."),
    ("c-main", "결합 실험: 후보 채점과 판정", "결합 강도 = 3초 라벨 강도 + wm × 표준화 움직임 + wc × 표준화 사진 변화(16개 후보)를 f5 bench로 채점합니다. 기준 경계는 고정 파일(bench.FROZEN), 위쪽 기준은 rr입니다. 개발에서 자세히 F1로 고르고, test는 choice.json이 커밋돼야 돕니다.",
     "개발 또는 시험 클립", "runs/<단계>/results.json(표·차이 구간)", "판단 문서 7절 ① '결합 이득을 먼저 재야 함'", "결과는요?",
     "시험 자세히 위치 비율 0.822 [0.773, 0.866]. 움직임 단독 대비 +0.058, f5 방법 2 대비 +0.027(자세히 F1)."),
]


def main():
    sources = {k: ref(*v) for k, v in SRC.items()}
    steps = []
    for i, (sid, title, ex, inp, out, reason, q, a) in enumerate(STEPS):
        steps.append({"id": sid, "title": title, "source_ids": [sid], "explanation": ex, "input": inp, "output": out, "reason": reason,
                      "next": [STEPS[i + 1][0]] if i + 1 < len(STEPS) else [], "question": q, "answer": a})
    edges = [{"from": STEPS[i][0], "to": STEPS[i + 1][0], "kind": "reading_order", "source_ids": [STEPS[i][0]]} for i in range(len(STEPS) - 1)]
    edges += [{"from": "process", "to": k, "kind": "calls", "source_ids": ["process"]} for k in ("extract", "motion", "channels")]
    edges += [{"from": "run", "to": k, "kind": "calls", "source_ids": ["run"]} for k in ("train", "folds")]
    edges += [{"from": "defs", "to": "agg", "kind": "calls", "source_ids": ["defs"]}, {"from": "score", "to": "defs", "kind": "calls", "source_ids": ["score"]}]
    edges += [{"from": "c-main", "to": k, "kind": "calls", "source_ids": ["c-main"]} for k in ("c-mot", "c-l3")]
    edges += [{"from": "c-mot", "to": k, "kind": "calls", "source_ids": ["c-mot"]} for k in ("train", "folds")]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    rels = sorted({s["path"] for s in sources.values()})
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", *rels], cwd=REPO, capture_output=True, text=True).stdout.strip())
    body = json.dumps({"sources": sources, "steps": steps, "edges": edges}, ensure_ascii=False, sort_keys=True).encode()
    dg = hashlib.sha256(body).hexdigest()
    lesson = {"schema_version": "1.0", "id": WID, "title": "AI100 움직임 학습 S1, 듬성 단계 정의, 3초 판독 결합 실험 따라 읽기",
              "jira_url": "https://ssafy.atlassian.net/browse/S15P31E109-376",
              "issues": [{"key": "S15P31E109-376", "url": "https://ssafy.atlassian.net/browse/S15P31E109-376", "relation": "작업"}],
              "snapshot": {"head": head, "dirty": dirty, "digest": dg, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{WID}", "walkthrough_id": WID, "snapshot_digest": dg},
              "limitations": ["정적 읽기 순서와 실험 기록(results.md·runs)을 근거로 만든 자료입니다.",
                              "공용 특징(shared-data/ai100)과 f5 벤치마크 파일은 저장소 밖·다른 브랜치라 이 자료만으로 재실행할 수 없습니다.",
                              "f5 bench.py·375 lab·zeroshot의 내부는 다루지 않습니다.",
                              "Luna 호출(S4-LLM)은 369 run_luna.ask를 그대로 썼으므로 여기서는 설명하지 않습니다."]}
    out = REPO / "tools/code_reader/lessons" / f"{WID}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out, dg[:12], "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
