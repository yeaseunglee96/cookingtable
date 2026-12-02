
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Render a deterministic Korean one-page overview of all 30 DB tables."""
from pathlib import Path
import re
from PIL import Image, ImageDraw, ImageFont

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUTPUT = ROOT / 'db/docs/db-structure-summary-20261013.png'
W, H = 2800, 1980
im = Image.new('RGB', (W, H), '#f2f5fa')
d = ImageDraw.Draw(im)
INK, MUTED, BLUE, GREEN = '#15253e', '#58677d', '#2463c7', '#087b6c'

def font(size, bold=False, code=False):
    name = 'consola.ttf' if code else ('malgunbd.ttf' if bold else 'malgun.ttf')
    return ImageFont.truetype('C:/Windows/Fonts/' + name, size)

def text(x, y, s, size=28, color=INK, bold=False, code=False):
    d.text((x, y), s, font=font(size, bold, code), fill=color)

def wrapped(x, y, s, width, size=26, color=MUTED, gap=8):
    f = font(size)
    lines = []
    for paragraph in s.split('\n'):
        line = ''
        for char in paragraph:
            if d.textlength(line + char, font=f) > width:
                lines.append(line); line = char
            else:
                line += char
        lines.append(line)
    for line in lines:
        d.text((x, y), line, font=f, fill=color)
        y += size + gap
    return y

common = [
    ('vocabulary_version', '어휘 사전의 버전·승인 상태'),
    ('vocabulary_term', '행동·상태·재료의 정의와 판정 기준'),
    ('vocabulary_alias', '같은 의미를 나타내는 다른 표현'),
    ('vocabulary_track', '용어를 구간·이벤트·상태에 배정'),
    ('pipeline_run', '실행 단계·설정·모델·시간·토큰 이력'),
    ('model_call_usage', '호출·회차·재시도별 실측 토큰'),
]
groups = [
    ('01', '영상과 증거 이미지', '영상·프레임 사용', BLUE, [
        ('video', '원본 영상 경로·해시·길이·해상도'),
        ('frame_sample', '추출 프레임 시각·해시·축소 정보'),
        ('sample_roi', '프레임의 관심 영역 이미지 (현재 미사용)'),
    ]),
    ('02', '어디를 볼지 선택', '선택 프레임 사용', BLUE, [
        ('scan_signal', 'HSV 등 영상 변화 측정값'),
        ('transition_candidate', '변화 신호로 찾은 전환 시점·점수'),
        ('selected_sample', '분석에 선택한 프레임과 선택 이유'),
    ]),
    ('03', '무엇이 보였는지 관찰', '현재 사용', BLUE, [
        ('model_response', '모델이 반환한 원본 응답'),
        ('observation', '관찰 내용·시간 범위·근거 종류'),
        ('observation_sample', '관찰을 실제 프레임·ROI에 연결'),
    ]),
    ('04', '관찰을 라벨로 정리', '현재 사용', BLUE, [
        ('annotation_set', '라벨 묶음의 종류·버전·부모 세트'),
        ('annotation_fact', '같은 사실에 속한 라벨을 묶는 ID'),
        ('annotation', '구간·이벤트·상태와 시각 불확실성'),
        ('annotation_evidence', '라벨을 뒷받침하는 관찰에 연결'),
    ]),
    ('05', '검토하고 정답 확정', '아직 데이터 없음', '#7656b3', [
        ('coverage_interval', '사람이 확인한 시간 범위·관찰 방식'),
        ('review_decision', '라벨별 승인·거절과 검토자 기록'),
        ('adjudication_source', '합의 정답에 사용한 원본 세트 연결'),
    ]),
    ('06', '레시피 단계와 비교', '아직 데이터 없음', '#7656b3', [
        ('recipe_version', '기준 레시피의 버전'),
        ('recipe_step', '필수·선택·조건부 단계와 수행 조건'),
        ('recipe_step_relation', '단계의 선후 관계·병행 허용 여부'),
        ('recipe_step_alignment', '영상 라벨과 레시피 단계의 대응'),
        ('recipe_step_assessment', '수행·누락·판단 불가·조건 위반 판단'),
    ]),
    ('07', '평가하고 학습용 추출', '아직 데이터 없음', '#7656b3', [
        ('evaluation_result', '제안·정답 매칭 수·경계 오차·평가 조건'),
        ('training_export', '학습 데이터 경로·해시·입력 시각 제한'),
        ('training_input_sample', '학습 데이터에 사용한 프레임 연결'),
    ]),
]
names = [name for name, _ in common] + [name for g in groups for name, _ in g[4]]
schema_names = re.findall(r'CREATE TABLE (?:IF NOT EXISTS )?(\w+)\s*\(', (ROOT/'db/schema.sql').read_text(encoding='utf-8'))
assert len(names) == 30 and set(names) == set(schema_names), 'Table coverage mismatch'

text(80, 52, 'Robotable DB 구조 한 장 요약', 64, bold=True)
text(83, 143, 'robotable_research  /  recipe_pilot', 33, MUTED, code=True)
text(2110, 66, 'PostgreSQL · 30 tables', 32, BLUE, bold=True)
text(2110, 117, '2026.10.13 체크포인트 기준', 25, MUTED)

d.rounded_rectangle((80, 209, 2720, 293), radius=20, fill=INK)
text(114, 229, '영상·프레임  →  선택  →  모델 관찰  →  라벨·보정  →  사람 검토  →  레시피 비교  →  평가·학습', 31, '#ffffff', bold=True)

d.rounded_rectangle((80, 325, 2720, 535), radius=22, fill='#e6eefb')
text(108, 343, '공통 기준과 실행 이력 — 모든 처리 단계가 참조', 32, BLUE, bold=True)
for i, (name, desc) in enumerate(common):
    x = 108 + i * 435
    if i:
        d.line((x - 18, 410, x - 18, 506), fill='#c8d7ed', width=2)
    text(x, 408, name, 29, INK, code=True)
    wrapped(x, 457, desc, 395, 26)

card_w, card_h, gap = 636, 514, 32
for index, (number, title, state, color, tables) in enumerate(groups):
    x = 80 + (index % 4) * (card_w + gap)
    y = 571 + (index // 4) * (card_h + gap)
    d.rounded_rectangle((x, y, x + card_w, y + card_h), radius=24, fill='#ffffff', outline='#dce3ee', width=2)
    d.rounded_rectangle((x + 24, y + 24, x + 91, y + 84), radius=13, fill=color)
    text(x + 34, y + 29, number, 34, '#ffffff', bold=True)
    text(x + 108, y + 31, title, 32, bold=True)
    text(x + 28, y + 100, state, 23, color, bold=True)
    d.line((x + 28, y + 145, x + card_w - 28, y + 145), fill='#e7ebf3', width=2)
    for j, (name, desc) in enumerate(tables):
        ty = y + 166 + j * 66
        text(x + 28, ty, name, 27, INK, code=True)
        text(x + 28, ty + 33, desc, 24, MUTED)

x, y = 80 + 3 * (card_w + gap), 1117
d.rounded_rectangle((x, y, x + card_w, y + card_h), radius=24, fill='#e4f4ef', outline='#bdded2', width=2)
text(x + 28, y + 27, '현재 저장된 범위', 36, GREEN, bold=True)
text(x + 28, y + 89, '팀 영상 10개 · 프레임 27,761개', 28, bold=True)
text(x + 28, y + 139, '라벨 세트 40개 · 전체 라벨 28,976개', 26)
text(x + 28, y + 190, '최신 보정 결과', 27, GREEN, bold=True)
text(x + 28, y + 235, '구간 9,363개 / 전환 이벤트 4,794개', 27)
wrapped(x + 28, y + 300, '현재 라벨은 모델 제안·기계 보정입니다.\n사람 검토·레시피 비교·학습 내보내기 데이터는 아직 없습니다.', card_w - 56, 26)
text(x + 28, y + 453, '전체 라벨 수에는 보정 전후 이력이 포함됨', 22, MUTED)

d.rounded_rectangle((80, 1674, 2720, 1888), radius=22, fill='#ffffff')
text(108, 1695, '증거 추적', 29, BLUE, bold=True)
text(283, 1695, '라벨 annotation  →  관찰 observation  →  프레임 frame_sample  →  원본 video', 31)
text(108, 1756, '보정은 새 세트와 부모 연결로 이력을 남깁니다. 영상·이미지 파일은 외부 자산으로, DB에는 경로·해시·시각을 저장합니다.', 27, MUTED)
text(108, 1815, '단계 누락 판단: recipe_step_assessment에서 “못 봄(not_sampled)”과 “검토 후 실제 누락(confirmed_absence)”을 구분합니다.', 27, GREEN, bold=True)
text(82, 1922, '구조: db/schema.sql  |  토큰 포함 백업: db/snapshots/usage_20261013/checkpoint.json  |  회차별 토큰: model_usage_by_round', 23, MUTED)
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
im.save(OUTPUT, dpi=(300, 300))
print(OUTPUT)
