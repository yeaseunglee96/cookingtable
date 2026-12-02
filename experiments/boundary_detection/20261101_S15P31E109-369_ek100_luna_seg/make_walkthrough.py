"""S15P31E109-369: 코드 따라 읽기 자료(tools/code_reader/lessons/S15P31E109-369.json)를 현재 파일 해시와 함수 줄 범위로 만든다.
함수 이름으로 줄 범위를 찾으므로 코드가 바뀌면 다시 실행하면 된다. 설명 문장은 아래 STEPS에 사람이 쓴다.
실행: python make_walkthrough.py
"""
import hashlib
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
REL = HERE.relative_to(REPO).as_posix()


def span(file, name):
    lines = (HERE / file).read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if re.match(rf"\s*def {re.escape(name)}\(", l))
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = start
    for j in range(start + 1, len(lines)):
        l = lines[j]
        if l.strip() and (len(l) - len(l.lstrip())) <= indent and not l.lstrip().startswith(("#", ")")):
            break
        end = j
    while end > start and not lines[end].strip():
        end -= 1
    return start + 1, end + 1


SOURCES = {
    "select": ("select_and_download.py", "select"),
    "ek-gt": ("ek_eval.py", "gt_boundaries"),
    "co-gt": ("robotable_gt.py", "boundaries"),
    "label": ("run_luna.py", "label_video"),
    "grid": ("run_luna.py", "grid_images"),
    "ask": ("run_luna.py", "ask"),
    "keys": ("evaluate_runs.py", "keys"),
    "pred": ("ek_eval.py", "pred_from_keys"),
    "score": ("ek_eval.py", "score"),
    "boot": ("compare.py", "main"),
    "s1": ("s1_signals.py", "scores"),
}

STEPS = [
    ("select", "EK100 영상 고르기와 받기", ["select"],
     "공식 validation 영상 중 3~10분·59.94fps를 참가자당 1편씩 seed로 뽑습니다. 받은 파일은 md5를 공식 목록과 대조합니다.",
     "data/EPIC_100_validation.csv, video_sizes.csv", "selection_dev.json·selection_heldout.json, local-data/ek100_work/videos/*.MP4",
     "정답이 사람 주석인 영상을 개발·확인으로 나눠, 고른 조건을 처음 보는 영상에서 한 번만 판정하려고",
     "왜 참가자당 1편인가요?", "같은 사람·같은 부엌 영상이 섞이면 비슷한 장면이 반복돼 결과가 부풀기 때문입니다.", ["ek-gt"]),
    ("ek-gt", "EK100 주석을 경계로 바꾸기", ["ek-gt"],
     "행위 시작 시각을 1초 안에서 묶어 action 정답으로, 주 대상(noun_class)이 바뀌는 행위 시작을 object 정답으로 만듭니다. 앞뒤 1초는 뺍니다.",
     "행위 목록(start, stop, verb, noun_class)", "{'action': [초...], 'object': [초...]}",
     "EK100 주석은 1~2초짜리 손동작까지 달려 있어 두 수준을 함께 봐야 하기 때문",
     "stop 시각은 왜 안 쓰나요?", "다음 행위 시작과 거의 겹치고(간격 중앙값 0.3~3.6초) 행위 사이 빈칸은 주석이 비어 있는 경우가 많아서입니다.", ["co-gt"]),
    ("co-gt", "회사 정답 시트를 경계로 바꾸기", ["co-gt"],
     "한국어 시간 표기(1분5초, 56~1분 5초 등)에서 각 행의 시작만 읽어 첫 행을 뺀 시작 시각을 경계로 씁니다.",
     "Dataset/Robotable_given_answers/sheets/*.csv", "경계 초 목록과 (시작, 라벨) 쌍",
     "우리와 같은 고정 화각 영상의 사람 정답이라 제품 기준에 가장 가까워서",
     "오타 행(끝이 시작보다 앞)은 어떻게 되나요?", "시작만 읽기 때문에 영향이 없습니다. 원본 셀은 고치지 않습니다.", ["label"]),
    ("label", "영상 하나를 Luna로 판독하기", ["label", "grid"],
     "1fps 프레임을 batch초씩 묶어 차례로 Codex에 보냅니다. --grid이면 여러 초를 한 장 격자로 붙이고 칸 왼쪽 위에 초를 적습니다. 앞 호출의 대상 이름과 직전 6초 라벨을 글로 넘깁니다. 형식이 틀리면 한 번만 다시 묻고, 그래도 틀리면 그 초를 실패로 둡니다.",
     "frames_1fps_640/<영상>/*.jpg, 지시문", "runs/<실행>/<영상>/labels.json, 호출별 receipt.json",
     "Codex 호출마다 붙는 고정 입력(약 1만 토큰)이 비용 대부분이라 호출 수를 줄이는 것이 핵심이기 때문",
     "격자 칸이 너무 작으면?", "AI100처럼 넓은 화각에서는 손이 작아져 라벨이 크게 달라졌습니다(S15P31E109-370 기록).", ["ask"]),
    ("ask", "Codex 헤드리스 호출 한 번", ["ask"],
     "짧은 판독 지시문·도구 끔·저장소 밖 빈 폴더로 실행해 고정 입력을 줄입니다. 이벤트에서 토큰과 시간을 영수증으로 남기고, 할당량·인증 오류로 실제 실패했을 때만 새 요청을 멈춥니다.",
     "프롬프트 글, 이미지 경로", "응답 JSON, receipt.json(토큰·시간·반환 코드)",
     "실제 사용량을 추정하지 않고 기록하기 위해",
     "실제 모델 이름은?", "이벤트에 없어 요청 이름(gpt-6-luna)만 남기고 실제 모델은 미확인으로 둡니다.", ["keys"]),
    ("keys", "초 단위 라벨을 경계 키로 바꾸기", ["keys", "pred"],
     "수준(action·verb·family·object·core)에 따라 초마다 키를 만들고, 키가 바뀌는 두 표본의 중간(t-0.5초)을 경계로 둡니다. core는 손 이동·도구·물·기타 묶음을 앞 구간에 붙입니다(사후 규칙).",
     "labels.json", "예측 경계 초 목록",
     "회사 정답은 조리 상태 전환만 세고 손 이동은 세지 않아 오탐이 많았기 때문",
     "core는 결과를 보고 만든 규칙 아닌가요?", "맞습니다. 그래서 요리 A에서 고르고 B에서 따로 확인한 값만 판정에 씁니다.", ["score"]),
    ("score", "채점과 무작위 기준선", ["score", "boot"],
     "팀 공용 일대일 매처로 ±1·2·3초 F1을 영상 합계로 내고, 같은 개수의 무작위 경계 200회 평균을 함께 냅니다. compare.py는 두 조건의 차이를 영상 단위 부트스트랩 2,000회로 구간을 냅니다.",
     "예측·정답 경계", "runs/eval_*.json, 비교 JSON",
     "경계가 많을수록 우연히 맞는 수도 늘어서, 무작위 대비로 봐야 하기 때문",
     "왜 영상 단위로 다시 뽑나요?", "같은 영상 안의 경계들은 서로 독립이 아니라서 영상을 단위로 뽑아야 구간이 과하게 좁아지지 않습니다.", ["s1"]),
    ("s1", "토큰 0 기준: S1 CLIP 변화 점수", ["s1"],
     "1fps CLIP 임베딩에서 앞 w초와 뒤 w초 평균의 코사인 거리를 경계 점수로 쓰고, 분당 d개를 2초 간격으로 고릅니다.",
     "emb/<모델>/<영상>.npy", "runs/s1_clip_w*_d*/<영상>/pred.json",
     "판독 없이 얼마나 되는지 알아야 판독의 값어치를 말할 수 있어서",
     "EK100에서는 왜 S1이 더 좋았나요?", "머리 착용 카메라는 행위가 바뀔 때 시선과 화면이 함께 크게 바뀌어서로 보입니다(가설, 따로 검증하지 않음).", []),
]


def main():
    sources = {}
    for sid, (f, fn) in SOURCES.items():
        a, b = span(f, fn)
        raw = (HERE / f).read_bytes()
        sources[sid] = {"path": f"{REL}/{f}", "sha256": hashlib.sha256(raw).hexdigest(), "start_line": a, "end_line": b}
    steps = [{"id": i, "title": t, "source_ids": s, "explanation": e, "input": inp, "output": out, "reason": r,
              "question": q, "answer": ans, "next": nx} for i, t, s, e, inp, out, r, q, ans, nx in STEPS]
    edges = [{"from": STEPS[k][0], "to": STEPS[k + 1][0], "kind": "reading_order", "source_ids": STEPS[k][2]} for k in range(len(STEPS) - 1)]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", REL], cwd=REPO, capture_output=True, text=True).stdout.strip())
    body = json.dumps({"sources": sources, "steps": steps, "edges": edges}, ensure_ascii=False, sort_keys=True).encode()
    digest = hashlib.sha256(body).hexdigest()
    lesson = {"schema_version": "1.0", "id": "S15P31E109-369", "title": "사람 정답으로 잰 Luna 판독 영상 분할과 격자 판독 비용 절감 따라 읽기",
              "jira_url": "https://ssafy.atlassian.net/browse/S15P31E109-369",
              "snapshot": {"head": head, "dirty": dirty, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": "/read/S15P31E109-369",
                         "walkthrough_id": "S15P31E109-369", "snapshot_digest": digest},
              "limitations": ["실행 관찰이 아니라 코드 정적 읽기와 실제 실행 결과 파일을 근거로 썼습니다.",
                              "fusion.py·snap.py·ensemble.py·learned_boundary.py는 사후 시험이라 읽기 순서에서 뺐습니다(README·log.md 참고).",
                              "영상·프레임·임베딩은 라이선스 때문에 저장소 밖(local-data)에 있어 서버에서 열 수 없습니다."]}
    out = REPO / "tools/code_reader/lessons/S15P31E109-369.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out, digest[:12], "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
