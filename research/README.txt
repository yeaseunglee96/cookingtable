로보터블 영상 실험과 DB 작업 이어가기

1080p 영상 5개를 직접 구간 라벨링하기 (2026-10-14)

저장소 루트에서 start-labeling.cmd를 더블클릭하거나:
python tools/manual_labeling/bootstrap.py

필요 도구는 Git LFS, Python 3.12+, Node.js 20+, 실행 중인 Docker Desktop입니다.
API 키나 모델 호출 없이 사람 라벨링을 시작합니다. 현재 영상만 다운로드하고
수동 DB 이력을 복원한 뒤 브라우저를 엽니다. 기존 DB와 라벨은 보존합니다.
다른 컴퓨터에서 "라벨링부터 할게"라고 요청하면 AGENTS.md의 절차를 따릅니다.
PC를 옮기기 전 checkpoint.py export 후 Git으로 저장 이력을 공유합니다.
전체 안내: tools/manual_labeling/README.md

2026-10-13 추가 결과

불고기 986초 전체 구간의 77개 조건 비교:
experiments/boundary_detection/all_methods_20261013/report.html 및 ranking.csv
docs/reports/pdf/all_methods_completed_20261013/benchmark_completed.pdf
경계 F1 ±5초 + 6개 비어 있지 않은 조리 구간 IoU + 1-복원 실패율을 동일 가중치로 합산합니다.
빈 팬 구간까지 포함하면 출력 구간은 8개이며, 개발 참조는 사람 정답이 아닙니다.
PDF 원본 코드가 제공되지 않은 방법은 명시적인 재구현입니다.

불고기 라벨 영상 확인:
docs/reports/bulgogi_label_review/index.html
구간 행은 시작 5초 전~끝 5초 후, 시작/끝 버튼은 해당 경계 ±5초를 재생합니다.
로컬 서버: python experiments/archive/legacy/scripts/serve_bulgogi_label_review.py
주소: http://127.0.0.1:18765/docs/reports/bulgogi_label_review/index.html

1080p 원본의 개별/4장/9장 및 축소 해상도 입력 비교:
experiments/image_packing/1080p_packing_20261013/report.html
원본 영상과 features/*.npy는 Git LFS로 공유합니다.
프레임 PNG와 합성 입력은 재생성 가능한 캐시이므로 Git에서 제외합니다.
all_methods_benchmark.py의 features/methods/prepare는 로컬 입력을 만들며 run은 유료 모델 호출입니다.

팀 영상 10개의 별도 S1 다섯 방법 비교:
experiments/boundary_detection/s1_five_methods_20261013/report.html 및 summary.json
이 실험은 불고기 VLM 완주 랭킹과 다른 범위이며, 라벨된 창의 경계 F1을 평가합니다.

토큰 DB 추가 스냅샷 (기존 기본 스냅샷과 별도 보존):
db/snapshots/usage_20261013/checkpoint.json
python tools/handoff/handoff.py restore-db --checkpoint db/snapshots/usage_20261013/checkpoint.json --database robotable_usage_copy
기존 29개 테이블을 보존하고 호출/회차/재시도 토큰 테이블과 집계 뷰를 추가했습니다.
기존 DB에 영수증 재수집: python tools/handoff/sync_token_usage.py
회차 조회: db/queries.usage.sql 및 recipe_pilot.model_usage_by_round
캐시 토큰은 입력의 부분집합이며 미측정 사용량은 NULL입니다.

이 체크포인트의 기본 DB에는 팀 LFS 영상 10개의 전환 분석과 그 보정 이력만 포함합니다.
DB 이름은 robotable_research입니다. robotable_demo는 합성 예시 전용 DB입니다.
초기 FC06 및 중간 조리 판독은 db/archive/20261013_initial_experiments에 백업했습니다.
과거 실험 파일은 비교 근거로 보존하지만 기본 DB 복원에는 포함하지 않습니다.

다른 컴퓨터에서 처음 시작하기 (저장소 루트, PowerShell)

필요 도구: Git + Git LFS, Docker Desktop (Linux 컨테이너), Node.js, Python 3.12.
새로 영상을 분석할 때에는 ffmpeg/ffprobe와 로그인된 Codex CLI도 필요합니다.
과거 통계 실험에는 scipy 1.12.0이 추가로 필요합니다.
과거 NVDEC/GPU 상주 비교 실험은 NVIDIA GPU, CUDA 지원 PyTorch와 PyNvVideoCodec이 필요합니다.
현재 Luna 라벨링/DB 복원에는 이 선택 의존성이 필요하지 않습니다.

git clone https://lab.ssafy.com/s15-final/S15P31E109.git
cd S15P31E109
git lfs install
git lfs pull
python -m pip install -r research/requirements.txt
npm --prefix db run db:up
python tools/handoff/handoff.py restore-assets
python tools/handoff/handoff.py restore-db

restore-assets는 무손실 프레임/실험 이미지를 원래 상대 경로에 복원하고 SHA256을 검사합니다.
같은 이미지의 중복 경로는 하드 링크를 사용하며, 지원되지 않는 환경에서는 복사합니다.
restore-db는 새 robotable_research DB를 만들고 스키마, 데이터, 제약조건, 트리거를 복원합니다.
이전 PC의 file:// 자산 URI는 로딩 전에 새 저장소 경로로 바뀝니다. 원본 덤프는 변경하지 않습니다.
이미 같은 이름의 DB가 있으면 덮어쓰지 않습니다. 확인하거나 새 이름을 선택하세요.

python tools/handoff/handoff.py check-db
python tools/dataset/audit_lfs_transitions.py --final --offline
python tools/handoff/handoff.py restore-db --database robotable_research_copy

새 스냅샷의 행 내용·제약·재개 검증 (검증용 새 DB를 만들고 성공하면 삭제):
python tests/legacy/check_research_checkpoint.py
로컬 파일 해시는 check-db에서 검사하며 검증 DB에서 중복 계산하지 않습니다.

모델 입력 합성 이미지까지 필요한 경우 (프레임 복원 후):
python tools/handoff/handoff.py restore-sheets

원본 PNG 프레임과 배치별 위치/시점 매핑으로 합성 입력을 재생성합니다.
Pillow 버전을 고정했으며, 원래 입력 PNG의 SHA256까지 비교합니다.
원본 해상도의 임시 디코딩 PNG와 실행 캐시는 다시 만들 수 있어 저장하지 않습니다.
큰 자산은 research/assets/*.zip, data/**/*.mp4, db/snapshots/*.sql.gz에 Git LFS로 관리합니다.

결과 확인

experiments/archive/reference_labels/lfs_transition_windows_20261012/final_audit.json: 최종 범위/DB 무결성/토큰 검증
experiments/archive/reference_labels/lfs_transition_windows_20261012/video_results.csv: 영상별 처리량과 구간/전환 수
각 영상 폴더의 labels_corrected.json: 보정 후 1초 간격 라벨
annotations_corrected.json: 연속 행동/상태 구간
transition_events_corrected.json: 다음 행동 판단용 행동 시작/상태 변화 후보
latest_annotation_sets.json: DB에서 사용해야 할 최신 보정 세트 ID
selection.json: 전체 영상의 10초 간격 스크리닝과 상세 처리 구간 선정 근거
attempt_*/receipt.json, result.json, prompt.txt: 각 호출의 사용량/출력/프롬프트와 재시도 이력
experiments/image_packing/luna_packing_integrated_20261012: 기존 원본/해상도/패킹 비교 실험 통합 결과
db/snapshots/checkpoint.json: 덤프 해시와 29개 테이블의 복원 기준 행 수
research/database_cleanup_verification.json: 초기 실험 제외 및 보존된 전체 행 내용의 일치 검증
db/archive/20261013_initial_experiments/README.txt: 정리 전 백업과 기존 PC 이전 안내

처리 기준과 한계

로봇의 다음 행동 전환이 핵심이라는 1차 멘토링 방향에 맞췄습니다.
전체 영상은 10초마다 먼저 확인하고, 의미 있는 행동/상태 전환 후보와 앞뒤 5초를 남겼습니다.
남긴 구간만 1초마다 확인합니다. 긴 대기는 상세 처리에서 제외하되 희소 관찰은 보관합니다.
영상의 원래 시각을 유지하므로 제외한 대기 때문에 시계열이 이어 붙여지지 않습니다.
색/양 등 상태 변화가 있으면 대기 중에도 후보로 남깁니다.
세로 영상은 짧은 변 480px로 종횡비를 유지하고 4열 x 2행으로 8장을 합칩니다.
720x1280 원본은 480x853 프레임, 1920x1706 합성 이미지가 됩니다.
이미 더 작은 스테이크 영상은 640x352 원본 크기를 유지합니다. 확대하지 않습니다.
호출당 새 시점 최대 56개와 앞 문맥 최대 8개를 사용합니다.
넣기/덜어내기의 혼동 후보는 기존 동일 픽셀로 좁은 구간을 재관찰했고 원래 결과도 보존합니다.

모든 신규 결과는 Luna가 만든 proposal/review_correction입니다. 사람의 정답 라벨이 아닙니다.
review_correction이라는 DB 종류도 이 실행에서는 기계 보정이며 사람의 승인과 별개입니다.
자동 review_accept나 training_export를 만들지 않았습니다. 사람의 구간 검토를 이어가세요.
10초 샘플 사이에서 시작하고 끝나는 짧은 행동은 누락될 수 있습니다.
1초 샘플의 경계는 불확실성 구간이며, 색상은 실제 익음/온도를 보장하지 않습니다.
스테이크 영상은 시간 압축 데모여서 영상 1초를 실제 조리 시간 1초로 해석하면 안 됩니다.
희소 스크리닝 프레임 시각은 nominal FPS 근사이며 네이티브 PTS를 가진 상세 프레임과 구분합니다.

새 분석/재개 (완료한 호출은 영수증을 검증하고 재사용)

codex login
python experiments/archive/legacy/scripts/label_lfs_transitions.py all --workers 3
python experiments/archive/legacy/scripts/reobserve_lfs_direction.py --discover --publish --workers 3
python tools/dataset/audit_lfs_transitions.py --final

새 이름으로 복원한 DB를 사용할 때는 실행 전에 설정하세요.
$env:ROBOTABLE_DB = 'robotable_research_copy'

Adminer: http://127.0.0.1:18080/?pgsql=db&username=robotable&db=robotable_research&ns=recipe_pilot
로그인 암호는 새 PC에서 생성된 db/.env의 POSTGRES_PASSWORD입니다. Git에는 저장하지 않습니다.

이 저장소는 재현/개발용 체크포인트입니다. 운영 서버 배치와 사람 검토가 다음 작업입니다.
