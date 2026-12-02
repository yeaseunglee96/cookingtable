"""S15P31E109-376 코드 따라 읽기 자료(tools/code_reader/lessons/S15P31E109-376.json)를 만든다. 375 make_walkthrough.py와 같은 방식."""
import hashlib
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
REL = HERE.relative_to(REPO).as_posix()


def ref(fname, func):
    p = HERE / fname
    raw = p.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if re.match(rf"^def {re.escape(func)}\b", l))
    end = next((j for j in range(start + 1, len(lines)) if re.match(r"^(def |class |[A-Z_]+ = |[A-Z_]+\.update|@)", lines[j])), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return {"path": f"{REL}/{fname}", "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start + 1, "end_line": end}


SRC = {
    "split": ("sim.py", "ai100_split"), "uniform": ("sim.py", "uniform"), "its": ("sim.py", "its"),
    "fill": ("sim.py", "fill_s1"), "refine": ("sim.py", "refine"), "run": ("sim.py", "run"),
    "boot": ("boot.py", "main"), "agg": ("hier.py", "agg_order"), "twf": ("hier.py", "twfinch_levels"),
}
STEPS = [
    ("split", "AI100을 출처 단위로 개발·시험으로 나누기", "같은 유튜브 출처의 클립이 개발과 시험에 함께 들어가지 않게 출처(source_key)를 섞어 절반씩 나눕니다.",
     "370 selection_ai100.json", "{ai100_dev, ai100_test} 클립 목록", "AI100에서 고른 방식을 처음 보는 출처로 확인하려고",
     "왜 클립이 아니라 출처로 나누나요?", "한 출처에서 잘라낸 클립끼리는 화면이 비슷해 시험 점수가 부풀 수 있기 때문입니다."),
    ("uniform", "일정 간격으로 읽기(U)", "k초마다 한 초를 읽었다고 가정합니다. 마지막 초는 항상 넣습니다.", "길이 n, 간격 k", "읽은 초 집합",
     "가장 단순한 기준이자 현재 권장안(U3)", "실제로는 어떻게 읽히나요?", "369 run_luna.py --every 3과 같습니다. 호출당 120장이면 영상 6분을 한 번에 읽습니다."),
    ("its", "S1 강도 분포로 읽을 곳 고르기(I, BOLT)", "S1 강도를 0~1로 바꿔 alpha제곱한 분포의 누적합에서 같은 간격 분위수 초를 고릅니다. alpha=0이면 균등, 클수록 S1 봉우리에 몰립니다.",
     "S1 강도, 예산, alpha", "읽은 초 집합", "377 논문 정리의 프레임 선택 아이디어", "왜 채택하지 않았나요?",
     "AI100·EK100에서 Luna 재현도는 높았지만 EK100 사람 점수가 −0.029 [−0.047, −0.012] 내려갔습니다."),
    ("fill", "읽지 않은 초 채우기(F, Timestamp)", "이웃 판독 두 초의 라벨이 다르면 바뀐 시점을 그 사이 S1 최고점에 두고, 같으면 앞 라벨로 채웁니다.",
     "읽은 초의 라벨, S1 강도", "1초마다 채운 라벨", "가장 가까운 판독으로 채우면 바뀜이 항상 가운데 놓이는 문제를 줄이려고",
     "채우기만으로 얼마나 달라지나요?", "AI100 개발에서 U4 0.693→0.700, I4a1 0.726→0.743처럼 재현도가 조금 올랐습니다."),
    ("refine", "바뀐 곳만 다시 읽기(R·RS·RO)", "K초마다 읽고, 이웃 판독이 다르면 그 사이를 반씩(또는 S1 최고점부터) 다시 읽어 1초까지 좁힙니다.",
     "라벨, K", "읽은 초와 라운드 수", "VideoAgent식 2단 읽기를 흉내", "왜 예산을 못 맞췄나요?",
     "Luna 라벨이 분당 약 22번(대상만 9~11번) 바뀌어 다시 읽을 구간이 너무 많았습니다(45~59%)."),
    ("run", "재현도·라벨 일치도·사람 점수 재기", "전체 판독 결합 경계와 줄인 판독 결합 경계를 분당 1~12개에서 ±2초 F1로 비교하고, EK100이면 사람 주석 주 점수도 냅니다. 'real:종류'는 실제 다른 판독과 비교합니다.",
     "자료 이름, 설정 목록", "runs/sim_*.json", "같은 기준으로 모든 방식을 비교하려고", "재현도 1.0이 목표인가요?",
     "아닙니다. 다른 설정으로 전부 다시 읽혀도 0.70~0.72라 그 정도가 실질적 천장입니다."),
    ("boot", "사람 점수 차의 신뢰 구간", "영상을 복원 추출해 2000번 다시 계산한 주 점수 차의 2.5·97.5 백분위입니다.", "자료, 설정", "runs/boot_*.json",
     "작은 차이가 우연인지 가리려고", "얼마 차이부터 의미가 있나요?", "구간이 0을 포함하지 않으면 우연이 아니라고 봅니다. 잠금 판정은 하한 > −0.02를 '유지'로 미리 정했습니다."),
    ("agg", "짧은 조각 줄이기: 이웃 구간 합치기", "세밀한 경계(분당 12개)에서 시작해 내용(영상·라벨 글 평균 임베딩)이 가장 비슷한 이웃 쌍부터 합칩니다. 짧은 구간은 비용을 낮춰 먼저 합칩니다.",
     "강도, 임베딩, tau", "없앨 경계 순서", "굵은 굵기의 2초 조각 문제", "결과는요?",
     "EK100 분당 2개에서 5초 미만 조각이 25%→9%로 줄었지만 사람 F1이 0.02~0.05 내려갔습니다. EK100 정답 자체가 짧은 행위라서입니다."),
    ("twf", "TW-FINCH 계층 군집", "시간 가중 거리의 1-최근접 이웃 연결 요소를 반복해 세밀→굵은 계층을 만듭니다.", "초별 특징", "단계별 초 라벨",
     "377 논문 1순위", "기존 방식보다 나았나요?", "아닙니다. EK100 개발에서 모든 굵기에서 기존 봉우리 방식보다 낮았습니다."),
]


def main():
    sources = {k: ref(*v) for k, v in SRC.items()}
    steps = []
    for i, (sid, title, ex, inp, out, reason, q, a) in enumerate(STEPS):
        steps.append({"id": sid, "title": title, "source_ids": [sid], "explanation": ex, "input": inp, "output": out, "reason": reason,
                      "next": [STEPS[i + 1][0]] if i + 1 < len(STEPS) else [], "question": q, "answer": a})
    edges = [{"from": STEPS[i][0], "to": STEPS[i + 1][0], "kind": "reading_order", "source_ids": [STEPS[i][0]]} for i in range(len(STEPS) - 1)]
    edges += [{"from": "run", "to": k, "kind": "calls", "source_ids": ["run"]} for k in ("uniform", "its", "fill", "refine")]
    edges += [{"from": "boot", "to": "run", "kind": "calls", "source_ids": ["boot"]}]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", REL], cwd=REPO, capture_output=True, text=True).stdout.strip())
    body = json.dumps({"sources": sources, "steps": steps, "edges": edges}, ensure_ascii=False, sort_keys=True).encode()
    dg = hashlib.sha256(body).hexdigest()
    lesson = {"schema_version": "1.0", "id": "S15P31E109-376", "title": "Luna 판독 줄이기 흉내와 굵기 조각 실험 따라 읽기",
              "jira_url": "https://ssafy.atlassian.net/browse/S15P31E109-376",
              "snapshot": {"head": head, "dirty": dirty, "digest": dg, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": "/read/S15P31E109-376", "walkthrough_id": "S15P31E109-376", "snapshot_digest": dg},
              "limitations": ["정적 읽기 순서와 실험 기록(README·runs)을 근거로 만든 자료입니다.",
                              "실제 Luna 판독은 369 run_luna.py(--every 3)를 그대로 썼으므로 여기서는 설명하지 않습니다.",
                              "프레임·임베딩은 저장소 밖(local-data)이라 이 자료만으로 재실행할 수 없습니다."]}
    out = REPO / "tools/code_reader/lessons/S15P31E109-376.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out, dg[:12], "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
