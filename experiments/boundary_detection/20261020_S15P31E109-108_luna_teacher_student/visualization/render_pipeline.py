"""Render the verified execution pipeline with bundled-project Pretendard.

This is a read-only snapshot of sibling run metadata. It never edits a run.
Run with the repository's Python environment (Pillow is required).
"""
from __future__ import annotations

import collections
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
REPO = BASE.parents[2]
FONT_DIR = BASE.parent / "20261020_S15P31E109-105_s1_cross_benchmark" / "validation"
FONT = FONT_DIR / "PretendardVariable.ttf"
W, H = 3600, 3200
BG, INK, MUTED = "#F3F6FA", "#182C40", "#52677A"
TEAL, BLUE, ORANGE = "#087C80", "#3259B4", "#A35B13"
image = Image.new("RGB", (W, H), BG)
draw = ImageDraw.Draw(image)
checks = []


def font(size, bold=False):
    f = ImageFont.truetype(str(FONT), size)
    if bold:
        f.set_variation_by_name("Bold")
    return f


def text(x, y, value, size=40, fill=INK, bold=False, max_width=None):
    f = font(size, bold)
    if max_width is not None:
        actual = draw.textlength(value, font=f)
        checks.append({"text": value, "width": actual, "limit": max_width})
        if actual > max_width:
            raise ValueError(f"Text exceeds card width: {value!r}: {actual}>{max_width}")
    draw.text((x, y), value, font=f, fill=fill)


def lines(x, y, values, size=40, gap=60, fill=INK, max_width=900):
    for i, value in enumerate(values):
        text(x, y + i * gap, value, size=size, fill=fill, max_width=max_width)


def card(x, y, w, h, color, eyebrow, title, body, footer=None):
    draw.rounded_rectangle((x, y, x+w, y+h), radius=32, fill="white", outline="#D7E1EA", width=3)
    draw.rounded_rectangle((x+30, y+30, x+w-30, y+100), radius=17, fill=color)
    text(x+55, y+43, eyebrow, 32, "white", True, w-110)
    text(x+45, y+133, title, 53, INK, True, w-90)
    lines(x+45, y+224, body, size=39, gap=59, max_width=w-90)
    if footer:
        draw.line((x+45, y+h-104, x+w-45, y+h-104), fill="#DFE6ED", width=2)
        text(x+45, y+h-77, footer, 31, color, True, w-90)


def arrow(points, color=BLUE, width=9):
    draw.line(points, fill=color, width=width, joint="curve")
    x, y = points[-1]
    px, py = points[-2]
    if abs(x-px) > abs(y-py):
        direction = 1 if x > px else -1
        tri = [(x, y), (x-direction*27, y-17), (x-direction*27, y+17)]
    else:
        direction = 1 if y > py else -1
        tri = [(x,y), (x-17,y-direction*27), (x+17,y-direction*27)]
    draw.polygon(tri, fill=color)


captured = {}


def load(path):
    raw = path.read_bytes()
    captured[path] = raw
    return json.loads(raw.decode("utf-8"))


state, config, cohort = [load(BASE / p) for p in ("state.json", "config.yaml", "cohort.json")]
selection = load(BASE / "student/model_selection.json")
counts = collections.Counter(j["status"] for j in state["jobs"].values())
splits = collections.Counter(v["split"] for v in cohort["videos"])
reviewed = sum(v["human_reviewed_segment_count"] for v in cohort["videos"])
teacher_videos = sum(v["split"] == "train" and v["teacher_eligible"] for v in cohort["videos"])
now = datetime.now(timezone(timedelta(hours=9)))
stamp = now.strftime("%Y-%m-%d %H:%M:%S KST")
selected = selection["selected_auxiliary"]
row = next(r for r in selection["rows"] if r["run"] == selected)
val = next(r for r in row["val_metrics"] if r["tolerance_s"] == 1.0)
stream_name = selection["latest_continuation"]
stream = next(r for r in selection["rows"] if r["run"] == stream_name)

# The diagram is deliberately about execution and evidence, rather than a model illustration.
text(110, 75, "720p Teacher → 전이 검출 Student", 82, INK, True)
text(114, 190, "오늘의 실행 파이프라인  ·  S1 경계 후보 검출 + S2 관측 프레임 선택", 43, MUTED)
draw.rounded_rectangle((2740, 75, 3485, 225), radius=25, fill=INK)
text(2780, 100, "S15P31E109-108", 42, "white", True)
text(2780, 163, "학습 → 17:40 최종 평가 → Git 공유", 31, "#C9DDEB")

draw.rounded_rectangle((110, 290, 3490, 490), radius=27, fill="#E5EDF5")
text(155, 322, f"고정 데이터   {len(cohort['videos'])}편 · 사람 검수 {reviewed}구간", 45, INK, True)
text(155, 400, f"개별 reviewed:true만 사용   |   출처 그룹 분리: train {splits['train']} / validation {splits['validation']} / test {splits['test']}", 38, MUTED)
text(2150, 330, f"Teacher 대상: train 가로 영상 {teacher_videos}편", 39, TEAL, True, 1270)
text(2150, 402, f"고정 큐 {len(state['jobs'])}개 창 · validation/test는 보조 학습 제외", 35, MUTED, max_width=1270)

text(115, 535, "01  TEACHER  ·  화면을 읽고 보조 데이터를 축적", 36, TEAL, True)
xs, cw = [110, 1260, 2410], 1080
card(xs[0], 605, cw, 590, TEAL, "입력 프레임", "원본 720p · 1fps", [
    "원본 OID 확인 → 시각 타임스탬프 부착",
    "30초 학습 창 + 앞뒤 2초 문맥",
    "종횡비 유지 · 업스케일 금지",
    "720p 이미지마다 SHA-256 보존",
], "원본 프레임 단위로 중단 · 재사용 가능")
card(xs[1], 605, cw, 590, TEAL, "시간순 이미지 판독", "Luna 요청 Teacher", [
    "기존 Codex 세션에서 실제 이미지 확인",
    "빈틈없는 이벤트 구간 + 짧은 설명",
    "조리 이벤트 / 화면 전환 / 불확실 분류",
    "요청 gpt-6-luna · 실제 모델 신원 미노출",
], "actual_model:null / unknown · 별도 유료 API 없음")
card(xs[2], 605, cw, 590, TEAL, "검증과 불변 보관", "AI 보조 신호로만 사용", [
    "스키마 · 구간 연속성 · 이미지 SHA 검증",
    "reviewed:false 유지 · 사람 정답과 분리",
    "cooking_event / both 경계만 양성",
    "shot-only / uncertain 주변 ±1초 제외",
], "기존 reviewed:true 학습 범위와 교집합만 사용")
arrow([(1192, 893), (1245, 893)], TEAL)
arrow([(2342, 893), (2395, 893)], TEAL)

arrow([(2950, 1195), (2950, 1250), (1800, 1250), (1800, 1375)], TEAL)
draw.rounded_rectangle((2055, 1216, 2820, 1284), radius=15, fill=BG)
text(2080, 1225, "새 검증 묶음마다 데이터 버전 추가", 34, TEAL, True)

text(115, 1308, "02  STUDENT  ·  현재·과거 특징으로 전이 자체만 학습", 36, BLUE, True)
card(xs[0], 1385, cw, 620, BLUE, "특징 입력", "MobileNet 기존 캐시 · 1fps", [
    "인코더 원처리 크기: 224×224",
    "현재 특징 e(t)와 |e(t) − e(t−1)|",
    "미래 프레임 특징을 사용하지 않음",
    "Teacher 720p 판독과 해상도 구분",
    "새 720p 인코더 실행·지연 측정은 아님",
], "텍스트 설명은 감사용 · Student는 설명 생성 안 함")
card(xs[1], 1385, cw, 620, BLUE, "비교와 실제 이어학습 두 경로", "32채널 causal TCN", [
    "A: 같은 초기화 · 각 데이터 버전 160step",
    "B: 기존 학습 상태 계승 · 새 배치 +40step",
    "사람 손실 + 0.25 × Teacher 보조 손실",
    "validation 사람 weighted BCE로 선택",
    "선택 best와 재개용 latest를 따로 보존",
], "A와 B의 누적 학습량 구분 · test로 선택 금지")
card(xs[2], 1385, cw, 620, BLUE, "순서대로 추론", "S1 경계 → S2 프레임 선택", [
    "S1: 확률 0.5 이상 · 재검출 간격 2초",
    "S2: 기본 10초 간격 관측",
    "경계 검출 뒤 2초 동안 1초 간격 추가",
    "전체 영상 top-k 없이 시간순 실행",
    "경계 F1 / A 포착 / 실제 선택량 평가",
], "17:40 고정 test 6편 평가 · 비교 정책도 함께 평가")
arrow([(1192, 1690), (1245, 1690)], BLUE)
arrow([(2342, 1690), (2395, 1690)], BLUE)

draw.rounded_rectangle((110, 2070, 1750, 2420), radius=28, fill="#E6EDF9")
draw.rounded_rectangle((1800, 2070, 3490, 2420), radius=28, fill="#E1F0ED")
text(155, 2100, "A  controlled160 · 동일 조건 비교", 46, BLUE, True)
lines(155, 2180, ["새 보조 데이터 버전마다 같은 초기화로 160step", "baseline과의 비교 · validation 기준 선택 모델 보존", f"현재 선택: {selected} · best step {row['best_step']}"], size=38, gap=65, max_width=1545)
text(1845, 2100, "B  stream · 실제 가중치 이어학습", 46, TEAL, True)
lines(1845, 2180, ["새 Teacher 배치마다 상태를 계승하여 +40step", "모델 · optimizer · scheduler · RNG · 순서/cursor 계승", f"latest {stream_name}: {stream['last_step']}step / best {stream['best_step']}step"], size=38, gap=65, max_width=1595)

draw.rounded_rectangle((110, 2490, 3490, 2755), radius=28, fill=INK)
text(155, 2520, "03  언제 중단해도 이어서: 큐 + 원자적 체크포인트 + 이력", 48, "white", True)
text(155, 2607, "Teacher   state / queue / events / 입력·응답 해시     |     Student   모델 · optimizer · scheduler · RNG · epoch · 순서 · cursor", 36, "#D1E2EE", max_width=3260)
text(155, 2678, "재개 동일성 검증 완료 · portable 데이터로 집에서 재개 · archive 기반 helper로 새 Teacher 보조 데이터도 준비", 36, "#D1E2EE", max_width=3260)

text(115, 2830, "생성시각 기준 상태 스냅샷 · 실시간 대시보드 아님", 36, ORANGE, True)
other = sum(v for k, v in counts.items() if k not in {"teacher_validated", "ready", "pending"})
text(115, 2900, f"Teacher 검증 {counts['teacher_validated']} / 준비 {counts['ready']} / 대기 {counts['pending']} / 기타 진행 {other}    ·    선택 {selected}", 37, INK, True)
text(115, 2967, f"선택 validation F1±1초 {val['f1']:.4f} · 사용 {len(row['teacher_jobs'])}개 창 / stream latest는 {len(stream['teacher_jobs'])}개 창    |    최종 test 17:40 이후", 37, MUTED)
text(115, 3040, f"생성: {stamp}    |    원본: config.yaml · cohort.json · state.json · student/model_selection.json", 31, MUTED)
text(115, 3094, "상세 경로와 재생성: visualization/README.md    ·    글꼴 Pretendard    ·    후속 생성은 별도 snapshot으로 보존", 31, MUTED)

out = HERE / "snapshots" / now.strftime("%Y%m%d_%H%M%S")
out.mkdir(parents=True, exist_ok=False)
png = out / "pipeline.png"
image.save(png, optimize=True, dpi=(200, 200))
inputs = [BASE / "config.yaml", BASE / "cohort.json", BASE / "state.json", BASE / "student/model_selection.json"]
source_dir = out / "sources"
source_dir.mkdir()
for p in inputs:
    (source_dir / ("student_" + p.name if p.parent.name == "student" else p.name)).write_bytes(captured[p])
receipt = {
    "generated_local": now.isoformat(), "png": str(png.relative_to(HERE)),
    "width": W, "height": H, "font": str(FONT.relative_to(REPO)),
    "input_sha256": {str(p.relative_to(REPO)): hashlib.sha256(captured[p]).hexdigest() for p in inputs},
    "source_snapshot_directory": "sources/",
    "snapshot": {"teacher_jobs": dict(counts), "selected": selected, "val_f1_1s": val["f1"], "latest_stream": stream_name, "stream_latest_step": stream["last_step"], "stream_best_step": stream["best_step"], "test_evaluations":selection["test_evaluations"]},
    "text_width_checks": len(checks), "text_overflow": False,
    "png_sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
    "visual_qa": "Pending explicit view_image inspection; see README QA record.",
}
(out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(png)
