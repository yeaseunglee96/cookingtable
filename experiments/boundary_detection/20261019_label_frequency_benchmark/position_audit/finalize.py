"""Add concrete findings and check the immutable source and generated links."""
import csv
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
OUT=HERE/'output'
RUN=HERE.parent/'runs/20261019_fixed_labels_v1'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    with (OUT/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


scores=read('score_plateau_audit.csv')
old=read('historical_observation_frames.csv')
zero=sum(int(r['selected_zero_scores']) for r in scores)
fraction=lambda method:sum(int(r['selected_exact_local_maxima']) for r in scores if r['method']==method)/sum(int(r['selected_count']) for r in scores if r['method']==method)
report=OUT/'report.md'
text=report.read_text(encoding='utf-8')
if '## 6. 구체적인 사례와 추가 검사' in text:raise ValueError('Do not append findings twice')
text+='''
## 6. 구체적인 사례와 추가 검사

청경채볶음 216초 영상(`03c4a9ca683f`)의 같은 요청 예산에서:

- 균일은 약 9.39초 간격으로 후보 22개를 놓았다.
- HSV 앞뒤 5초는 `70.5, 71.5, 72.5, 73.5, 74.5, 75.5, 76.5, 77.5초`에 8개를 놓았다. 그 주변의 정답 경계는 72.5초 하나다. 이 구간 다음 후보는 163초이므로 **후보 간 공백이 85.5초**다. 83·110.5·113·115.5·120초의 정답 경계는 그 사이에 있다. 등간격 커버리지라기보다 한 변화 주변에 예산을 중복 사용한 사례다.
- 전체 HSV는 `6, 9, 12.5, 14, 15.5, 16.5, 21.5, 51.5, 72.5, 103.5, 115.5, 119.5, 162, 163, 170, 175.5, 181, 194, 197, 200, 201.5, 212.5초`에 22개를 놓았다. 같은 개수라도 위치가 다르다.
- PELT는 15개만 놓았다. 적은 실제 후보 수를 점의 간격이 넓다는 이유로 균일 방식과 동일시하면 안 된다.

![청경채볶음 전체 타임라인](03c4a9ca683f_timeline.svg)

PMSC 5초와 지속항 제거 설정의 위치는 ±0.5초 일대일 일치 F1이 평균 **95.6%**이고, 5편은 정확한 시각도 모두 같다. 이는 정답 성능 F1이 아니라 **두 설정끼리의 위치 일치도**다. 일부 방법군은 비슷한 점수 구조를 공유하므로 서로 독립적인 방법처럼 개수를 강조하면 안 된다.

'''
text+=f"이번 기본 조건에서 점수 방식이 선택한 0점 후보는 **{zero}개**다. 따라서 전부 0점이라 앞에서부터 채워진 것이 전체 결과의 원인은 아니다. 선택 후보 중 엄밀한 국소 최대점 비율은 전체 HSV **{100*fraction('hsv_full'):.1f}%**, HSV 앞뒤 5초 **{100*fraction('hsv_tw5'):.1f}%**, Lab 앞뒤 5초 **{100*fraction('lab_tw5'):.1f}%**다. 이는 점수 곡선의 기하학적 최대점 여부이며 실제 행동 사건 여부를 뜻하지 않는다. 앞뒤 평균 창은 넓은 봉우리를 만들 수 있고 현재 순위 선택은 그 중간 사면도 여러 번 선택한다.\n\n"
assert all(r['mandatory_10s_anchors']==r['anchors_present'] for r in old)
text+=f"과거 저장 관측 선택 **{len(old):,}조건**을 확인하니 모두 공통 10초 안전망을 포함했다. 안전망 자체는 최종 관측 프레임의 **{100*min(float(r['anchor_fraction']) for r in old):.1f}–{100*max(float(r['anchor_fraction']) for r in old):.1f}%**다. 그 뒤 균일 채움으로 추가된 비율은 이 저장 파일만으로는 직접 구분하지 않았으므로 이 숫자를 전체 균일 생성 비율로 해석하지 않는다.\n\n"
text+='**해석 수정:** 앞서 “23개 방법”이라고 소개한 것은 23개 설정이다. 동일 수식인 두 설정을 하나로 세면 22개이며, 비슷한 변형도 별도로 구분해 읽어야 한다. 이 감사는 기존 점수와 예측을 고치거나 순위를 재산정하지 않았다. 다음 검출기 비교는 중복 설정을 제외하고, 국소 최대점 선택과 관측 커버리지 정책을 분리하는 것이 적절하다.\n'
report.write_text(text,encoding='utf-8')
provenance=json.loads((OUT/'provenance.json').read_text(encoding='utf-8'))
assert sha(RUN/'predictions.json')==provenance['predictions_sha256']
assert sha(RUN/'protocol.json')==provenance['protocol_sha256']
assert sha(HERE/'audit.py')==provenance['audit_script_sha256']
missing=[]
for link in re.findall(r'\]\(([^)]+)\)',text):
    if not link.startswith('http') and not (OUT/link).exists():missing.append(link)
assert not missing,missing
stats=read('per_video_method_positions.csv')
assert len(stats)==32*23*4
assert len(read('pairwise_position_overlap.csv'))==32*23*22//2
assert all(float(r['gap_cv'])<1e-10 for r in stats if r['method']=='uniform')
viewer=json.loads((OUT/'viewer_validation.json').read_text(encoding='utf-8'))
checks=dict(status='passed',per_video_method_budget_rows=len(stats),source_predictions_unchanged=True,source_protocol_unchanged=True,
            audit_source_unchanged=True,viewer_logic_checks=viewer['render_and_zoom_checks'],local_report_links_valid=True,
            visual_review=['03c4a9ca683f_timeline.png','method_overlap.png'],
            finalizer_sha256=sha(Path(__file__)))
(OUT/'validation.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'artifact_hashes.json').write_text(json.dumps({p.name:sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='artifact_hashes.json' and p.suffix!='.png'},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(checks))
