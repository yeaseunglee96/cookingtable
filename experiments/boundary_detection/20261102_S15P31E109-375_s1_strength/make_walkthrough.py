"""S15P31E109-375 코드 따라 읽기 자료(tools/code_reader/lessons/S15P31E109-375.json)를 만든다.
함수 줄 범위는 현재 파일에서 `def 이름`부터 다음 최상위 정의 직전까지 찾고, 파일 전체 바이트 SHA-256을 고정한다.
"""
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
    end = next((j for j in range(start + 1, len(lines)) if re.match(r"^(def |class |[A-Z_]+ = |@)", lines[j])), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return {"path": f"{REL}/{fname}", "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start + 1, "end_line": end}


SRC = {
    "dataset": ("lab.py", "dataset"), "pick": ("lab.py", "pick"), "curve": ("lab.py", "curve"),
    "cos": ("scorers.py", "cos_change"), "luna-change": ("lab.py", "luna_change"),
    "text-change": ("zeroshot.py", "luna_text_change"), "lfuse": ("run_iter.py", "lfuse"),
    "locked": ("locked_eval.py", "main"), "motion": ("motion.py", "features"), "channels": ("shape_learn.py", "channels"),
    "fit": ("shape_learn.py", "fit"), "export": ("export_ai100.py", "main"),
}
STEPS = [
    ("dataset", "개발·잠금 자료와 사람 정답 만들기", "EK100 공식 주석에서 행위 시작(action)과 대상 바뀜(object) 두 층의 정답 시각을 만들고, 개발 23개와 잠금 35개를 나눕니다. 371 구간은 원본 시각에서 창 시작을 빼서 클립 시각으로 옮깁니다.",
     "369 selection_*.json, 371 selection_stable_*.json, EPIC_100_*.csv", "{영상: {duration, refs{action, object}, participant}}", "모든 방법을 같은 정답·같은 분할로 비교하려고", "잠금 세트는 왜 함수만 있고 개발 중에 부르지 않나요?", "사전 등록 규칙상 적용 대상을 커밋한 뒤 한 번만 점수를 계산하기 때문입니다."),
    ("cos", "S1 강도: 앞뒤 평균 임베딩의 코사인 거리", "초 i-0.5의 강도는 앞 w초 평균과 뒤 w초 평균 임베딩의 코사인 거리입니다. 누적합으로 계산해 영상 길이에 비례하는 시간으로 끝납니다.", "1fps CLIP B/16 임베딩 [n, 512]", "초별 강도 s[n]", "토큰 없이 로컬에서 도는 출발점(371과 같음)", "창 w를 3으로 늘리면 무엇이 바뀌나요?", "짧은 흔들림보다 몇 초 이어지는 바뀜에 강도가 실립니다(개발 0.533→0.541)."),
    ("pick", "굵기 파라미터: 분당 d개 봉우리 고르기", "강도가 높은 초부터 2초 간격 억제를 지키며 d×분 개를 고릅니다. 이 d가 앱이 고르는 굵기입니다.", "강도 s, 개수 k, 간격 gap", "경계 시각 목록(초-0.5)", "모델은 강도만 내고 굵기는 앱이 정하도록", "최소 간격을 굵기에 비례해 키우면?", "EK100 점수는 내려갔습니다(16회차). 쇼츠 표시 규칙으로만 씁니다."),
    ("curve", "굵기 곡선과 주 점수", "d ∈ {2…20}마다 ±2초 일대일 매칭 F1을 두 층에서 재고, 각 층 최고값의 평균을 주 점수로 씁니다. 같은 개수 무작위 기준선도 함께 냅니다.", "영상별 강도, 자료", "요약(F_action, F_object, main, 고른 d)과 곡선", "굵기와 상관없이 방법을 비교하려고", "왜 무작위 기준선이 높게 나오나요?", "EK100 행위 경계가 분당 9개로 촘촘해 ±2초에서 우연히 맞기 쉽기 때문입니다."),
    ("luna-change", "S3 결과를 바뀜 지시로", "Luna 1초 라벨(verb·object)을 369 규칙의 키로 바꾸고, 앞 초와 다르면 1을 둡니다. 0.5fps 판독은 가까운 초 라벨로 채웁니다.", "runs/<판독>/<영상>/labels.json", "바뀜 지시 c[n]", "S1이 못 보는 '무엇을 하는지'의 바뀜을 쓰려고", "왜 대상(object) 바뀜에 더 큰 가중을 주나요?", "굵은 층 정답이 대상 바뀜이고, 개발에서 대상 2 : 행위 1이 가장 좋았기 때문입니다."),
    ("text-change", "라벨 문장의 의미 거리", "verb·object 문장을 CLIP 글 인코더로 임베딩해 앞뒤 2초 코사인 거리를 냅니다. 'pan'과 'frying pan' 같은 동의어 바뀜은 작게 잡힙니다.", "Luna 라벨 문장", "의미 거리 강도", "이진 바뀜의 잡음을 줄이려고(개발 +0.004)", "설명(desc) 문장 전체를 쓰면 어떻게 됐나요?", "더 나빴습니다(개발 0.567 대 대상 이름 0.585). 설명은 같은 동작에서도 표현이 자주 바뀌기 때문입니다."),
    ("lfuse", "S4 결합: 최종 강도", "S1 z점수 + 2×3×(평활한 대상 바뀜 + 0.5×행위 바뀜) + 라벨 의미 거리 두 개. kinds로 판독 종류(120장 1fps·0.5fps·18장)를 고릅니다.", "S1 강도, 바뀜 지시, 의미 거리", "초별 최종 강도", "잠금 세트에서 출발점 대비 +0.041로 확인된 방식", "Luna 라벨만 쓰면 안 되나요?", "S1이 위치를 1초 단위로 잡아 주고, 라벨이 없는 곳의 순서를 정해 줍니다. S1을 빼거나 반으로 줄이면 개발 점수가 내려갔습니다."),
    ("locked", "잠금 세트 한 번 적용", "선언 파일(final_A·A2)에 고정한 방법과 d로 잠금 세트를 채점하고, 출발점 대비 영상 단위 쌍 부트스트랩 2,000회 95% 구간을 냅니다.", "final_A.json 등", "runs/locked_final_*.json", "개발 반복 노출과 분리된 판정", "잠금 세트를 여러 번 썼는데 괜찮나요?", "판정마다 대상을 먼저 커밋했고(A·A2·B), 각 판정은 서로 다른 질문(최고 방법·비용 절감·토큰 0 S1)입니다. 결과를 보고 고른 설정은 없습니다."),
    ("motion", "토큰 0 S1 개선: 4fps 움직임 특징", "4fps 320px 흑백 프레임의 이웃 차이(4×4 칸)와 Farneback 광류 크기·방향을 초 단위로 평균합니다.", "frames_4fps_320g/<영상>", "초당 27차원", "1초 사진에 없는 손 움직임 시작·멈춤", "왜 원본 영상을 다시 받았나요?", "1fps 사진에는 움직임이 없어 4fps 프레임이 필요했고, 원본은 다 쓰고 지운 뒤였기 때문입니다. 처리 후 다시 지웠습니다."),
    ("channels", "학습 특징 묶기", "변화 곡선(창 1~4, z·순위), 선택적으로 KTS·Luna·움직임 채널을 쌓고 ±3초 문맥을 붙입니다.", "임베딩·움직임", "[n, D] 특징", "곡선 모양과 움직임을 함께 학습하려고", "값의 크기가 다른 곡선을 어떻게 섞나요?", "영상 안에서 z점수와 순위(백분위)로 바꿔 크기를 맞춘 뒤 쌓습니다."),
    ("fit", "LightGBM 학습(final_B)", "학습 구간의 사람 정답 ±1초를 양성으로 두 머리(action·object)를 학습합니다. obj_first = p_object + 0.5 p_action을 강도로 씁니다.", "학습 구간 72개", "두 부스터", "잠금 B에서 +0.016(움직임 없으면 0)", "학습 구간을 더 모으면?", "약 50개에서 포화했습니다(20회차)."),
    ("export", "AI100 적용 내보내기", "370의 120장 라벨을 재사용해 129클립 강도와 분당 1·2·4·6·8·12개 경계를 JSON으로 씁니다. 새 판독 호출은 없습니다.", "AI100 프레임·370 라벨", "runs/ai100_strength/<clip>.json", "앱 굵기 슬라이더에 바로 쓸 형식", "AI100 결과는 맞는지 확인했나요?", "아닙니다. AI100에는 사람 정답이 없어 정확도 주장은 없습니다. EK100 잠금 세트에서 확인한 방식을 그대로 적용만 했습니다."),
]


def main():
    sources = {k: ref(*v) for k, v in SRC.items()}
    steps = []
    for i, (sid, title, ex, inp, out, reason, q, a) in enumerate(STEPS):
        st = {"id": sid, "title": title, "source_ids": [sid], "explanation": ex, "input": inp, "output": out, "reason": reason,
              "next": [STEPS[i + 1][0]] if i + 1 < len(STEPS) else []}
        if q:
            st["question"], st["answer"] = q, a
        steps.append(st)
    edges = [{"from": STEPS[i][0], "to": STEPS[i + 1][0], "kind": "reading_order", "source_ids": [STEPS[i][0]]} for i in range(len(STEPS) - 1)]
    edges += [{"from": "lfuse", "to": "cos", "kind": "calls", "source_ids": ["lfuse"]},
              {"from": "lfuse", "to": "luna-change", "kind": "calls", "source_ids": ["lfuse"]},
              {"from": "lfuse", "to": "text-change", "kind": "calls", "source_ids": ["lfuse"]},
              {"from": "curve", "to": "pick", "kind": "calls", "source_ids": ["curve"]},
              {"from": "channels", "to": "motion", "kind": "calls", "source_ids": ["channels"]},
              {"from": "export", "to": "lfuse", "kind": "calls", "source_ids": ["export"]}]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", REL], cwd=REPO, capture_output=True, text=True).stdout.strip())
    body = json.dumps({"sources": sources, "steps": steps, "edges": edges}, ensure_ascii=False, sort_keys=True).encode()
    dg = hashlib.sha256(body).hexdigest()
    lesson = {"schema_version": "1.0", "id": "S15P31E109-375", "title": "강도 점수형 S1과 S1→S4(Luna 라벨 결합) 따라 읽기",
              "jira_url": "https://ssafy.atlassian.net/browse/S15P31E109-375",
              "snapshot": {"head": head, "dirty": dirty, "digest": dg, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": "/read/S15P31E109-375", "walkthrough_id": "S15P31E109-375", "snapshot_digest": dg},
              "limitations": ["코드를 실행 관찰해 만든 자료가 아니라 정적 읽기 순서와 실험 기록(README·iterations.jsonl)을 근거로 했습니다.",
                              "verify.py(S2·S3 후보 검증), s4_llm.py, learn.py(TCN), zeroshot 대상 이름 확률 등 채택하지 않은 경로는 단계에서 뺐습니다.",
                              "프레임·임베딩·움직임 특징은 저장소 밖(local-data)이라 이 자료만으로 재실행할 수 없습니다."]}
    out = REPO / "tools/code_reader/lessons/S15P31E109-375.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out, dg[:12], "dirty" if dirty else "clean", {k: (v["start_line"], v["end_line"]) for k, v in sources.items()})


if __name__ == "__main__":
    main()
