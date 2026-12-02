"""계획서의 실제 원본 해시에 맞춰 코드 읽기 지도를 생성한다."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/code_reader'))
from make_examples import build

BASE = 'docs/reports/20261105_S15P31E109-427_small_vlm_plan/'
build('S15P31E109-427', '소형 VLM 계획서의 근거·도식·계산기는 어떻게 연결되는가?', [
    ('evidence', '1. 기존 시험 목록과 검수 상태를 대조한다', BASE+'capture-evidence.cjs', 'const first=', 30,
     '두 시험 목록의 실제 영상 식별자 교집합과 Dataset의 개별 검수 상태를 읽습니다. 영상 파일이나 라벨을 수정하지 않고 근거 스냅샷을 만듭니다.',
     '기존 선택 JSON과 Dataset 메타데이터', 'evidence.json의 목록·해시·집계', '새 실험 결과와 기존 자료의 재집계를 구분합니다.',
     '중복 10개를 제외하면 나머지는 독립 시험 자료인가요?', '아닙니다. 다른 실험 노출 이력도 확인해야 독립 홀드아웃이라고 부를 수 있습니다.'),
    ('compatibility', '2. 제공자 설정으로 이식 조건을 확인한다', BASE+'capture-model-metadata.py', 'def capture(model_id):', 24,
     '공식 저장소의 리비전을 조회한 뒤 그 커밋의 설정만 읽습니다. 모델 폭·층·비전 출력과 토크나이저 파일 식별자를 기록하며 가중치를 받거나 모델을 실행하지 않습니다. 원고의 호환성 판단을 위한 근거 수집입니다.',
     '공식 Hugging Face API와 고정 커밋 config.json', 'model-metadata.json의 설정·해시·제공자 리비전', '같은 계열 이름만으로 가중치와 LoRA가 호환된다고 판단하지 않습니다.',
     '이 설정 파일을 읽으면 27B가 실제 GPU에 들어가는지 알 수 있나요?', '아닙니다. 구조는 알 수 있지만 실제 적재·활성값·처리량은 모델 실행으로 별도 확인해야 합니다.'),
    ('source', '3. 계획서 원고를 읽는다', BASE+'index.template.html', '<!doctype html>', 38,
     '원고가 본문의 원본이며 글꼴·스타일·도식은 빌드 토큰으로 연결합니다. 생성 HTML을 직접 고치면 다시 만들 때 변경이 사라집니다.',
     '한국어 원고와 삽입 토큰', '10절의 제안서 본문', '비용 승인 전 계획과 실행 후 결과를 혼동하지 않게 합니다.',
     'HTML을 열면 GPU 작업이 시작되나요?', '아닙니다. 문서 탐색과 로컬 예산 계산만 제공하며 자원을 생성하는 API가 없습니다.'),
    ('bundle', '4. 공용 움직임과 글꼴·도식을 내장한다', BASE+'build.cjs', 'let html=', 17,
     '공용 움직임 런타임과 원고·스타일·스크립트·SVG를 합칩니다. 치환 함수의 콜백은 삽입된 자바스크립트의 달러 문법을 원문 그대로 보존합니다. 정적본은 스크립트를 제거합니다.',
     '원고·CSS·JS·SVG·Pretendard·근거 스냅샷', '단일 HTML 2종과 해시 명세', '팀원이 의존성을 설치하지 않고 파일을 전달받아 읽게 합니다.',
     '본문이 참조하는 Git 커밋은 언제 결정되나요?', 'evidence.json의 git_head로 고정됩니다. 문서를 다시 빌드해도 근거 스냅샷을 바꾸지 않으면 같은 기준입니다.'),
    ('budget', '5. 시간 가정을 예산으로 계산한다', BASE+'app.js', 'function updateBudget()', 16,
     '교사·학생 GPU 시간에 가정 단가를 곱하고 준비 비용을 더합니다. 상한을 넘으면 초과액을 표시하며 실제 결제나 GPU 호출은 하지 않습니다.',
     '슬라이더의 시간과 고정 가정 단가', '예정 비용·남은 예산·초과 안내', '팀원이 비용 상한과 시간 가정의 관계를 검토합니다.',
     '예비비가 남으면 그만큼 자동으로 사용하나요?', '아닙니다. 300달러는 최대 한도이며 중단 조건에 따라 더 적게 사용할 수 있습니다.'),
    ('export', '6. 도식을 글꼴과 함께 저장한다', BASE+'app.js', "document.querySelectorAll('[data-export]')", 19,
     '선택한 SVG를 복제하고 문서의 내장 Pretendard를 붙여 로컬 Blob 파일로 저장합니다. 원본 도식이나 외부 서버를 바꾸지 않습니다.',
     '도식 선택과 내장 글꼴 CSS', '독립적으로 전달할 수 있는 SVG', '발표 자료에서도 같은 한글 글꼴과 선 도식을 유지합니다.',
     '별도 assets의 SVG와 저장 버튼 결과는 무엇이 다른가요?', 'assets의 SVG는 옆의 글꼴 파일을 참조하고, 저장 버튼은 글꼴 데이터를 SVG 안에 담습니다.')
], [
    {'from':'evidence','to':'bundle','kind':'data_flow','source_ids':['bundle'], 'explanation':'빌드가 근거 스냅샷의 기준 Git 커밋을 원고에 삽입합니다.'},
    {'from':'source','to':'bundle','kind':'data_flow','source_ids':['bundle'], 'explanation':'빌드가 index.template.html을 읽고 토큰을 실제 내용으로 치환합니다.'},
    {'from':'bundle','to':'budget','kind':'embeds','source_ids':['bundle'], 'explanation':'빌드가 app.js를 HTML에 삽입하고 브라우저가 나중에 실행합니다.'},
    {'from':'bundle','to':'export','kind':'embeds','source_ids':['bundle'], 'explanation':'같은 app.js 안의 SVG 내보내기 코드를 내장합니다.'}
])
