# 실험 목록과 연구 흐름

## 처음 보는 분을 위한 핵심 실험 5개

S2(프레임 선별) 연구의 주요 흐름입니다. "시뮬레이션에서 좋아 보인 절감 규칙이 실제 모델에서도 통하는가"를 차례로 확인했습니다. 수치는 각 폴더 README에서 그대로 옮겼습니다.

| # | 실험 | 질문 | 결과 | 결론 |
|---|---|---|---|---|
| 1 | [S2 오라클 예산](frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/README.md) | 프레임을 덜 보내도 경계를 찾을 수 있나 (판독이 완벽하다고 가정한 시뮬레이션, 모델 호출 0) | 적응형+S1 규칙: 분당 23.1장으로 ±5초 재현율 98.8%. 1fps는 분당 60.1장으로 99.8% | 프레임을 약 2.6배 줄일 수 있다는 가설 |
| 2 | [S2·S3 동시 실험](frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net/README.md) | 실제 Gemini 판독에서 쓸 기준 조건 정하기 (팀 실험) | 기준 조건 m2_n8_b0의 ±5초 경계 F1 0.709 | 이후 비교의 기준선 |
| 3 | [절감 제안의 실제 검증](frame_sampling/20261027_S15P31E109-239_s2_proposal_real/README.md) | 시뮬레이션에서 고른 절감 조건이 실제로도 괜찮나 | 16편, Gemini 310회. 토큰 약 22% 절감, F1 0.709→0.683 (차이 −0.026, 95% 신뢰구간 −0.047~−0.005) | 채택하지 않음 |
| 4 | [실패 원인 분석과 재검증](frame_sampling/20261028_S15P31E109-282_s2_margin_only/README.md) | 왜 놓쳤나, 원인만 피하면 되나 | 놓친 경계 24개 중 미관측 13·판독 오류 9·매칭 2. 재검증(Gemini 617회)에서 토큰 −16%, 짧은 구간 재현율 0.851→0.770 | 기각 제안. 시뮬레이션이 손실을 약 2배 과소평가 |
| 5 | [앱 단계 판독](frame_sampling/20261105_S15P31E109-432_app_read_steps/README.md) | 앱에서 쓸 단계 판독 방식 정리, Gemini와 Claude Sonnet 비교 | 9편 기준 ±5초 일치 평균 Gemini 0.941, Sonnet 0.867. Sonnet이 편당 약 5배 빠르고 토큰은 절반 | 설명용 비교 (정답 채점 아님) |

주의: 정답은 팀원 개인이 검수한 라벨이고, 모두 개발용으로 이미 본 영상이라 독립된 최종 평가가 아닙니다. S1(전이 후보 검출) 쪽 대표 결과는 아래 "대표 결과부터 보기"를 참고하세요.

실험은 주제별로 찾고, 초기 실행과 참조 초안은 archive/에 보관합니다. [index.csv](index.csv)는 실험/지원 기록의 목적, 저장 위치, 상태, 참조 라벨 성격, 대표 결과와 의존 실험을 정리합니다. 실험 폴더의 원래 이름은 유지했습니다.

처음 읽는 팀원은 **[벤치마크 자료 읽기 안내](../docs/handoff/benchmark_guide_20261019.md)**부터 확인하세요. 최신 13편 동일 예산 벤치마크와 40쪽 PDF, 과거 주제별 실험, 원자료·실패 기록·다른 PC에서의 열람 방법을 연결했습니다.

| 폴더 | 내용 |
|---|---|
| boundary_detection/ | 방법 비교, 임베딩/시간 구조와 경계 탐지 |
| frame_sampling/ | 후보 선택, HSV/ROI 조합, 프레임 예산 배정 |
| image_packing/ | 입력 해상도, 시트 장수, 호출 문맥과 비용 |
| preprocessing/ | CPU/GPU 전처리 속도 |
| review_loop/ | 모델 판독, 구간화, 점검과 재관측 |
| archive/pilots/ | 초기 smoke 테스트와 부분 실행 |
| archive/reference_labels/ | 과거 모델/어시스턴트 참조 라벨; 독립 사람 GT 아님 |
| archive/legacy/ | 기존 실행 코드와 보고서 템플릿 |

## 대표 결과부터 보기

- [최신 S1 동일 예산 13편 벤치마크](boundary_detection/20261016_S15P31E109-31_weekend/README.md) · [40쪽 시각 해설 PDF](boundary_detection/20261016_S15P31E109-31_weekend/output/pdf/s1_benchmark_illustrated_guide.pdf): 사람 검수 플래그 기반 참조, 31조건·3예산. S1 관측 기회와 3편 S2 탐색 결과를 구분합니다.
- [77조건 전체 영상 방법 비교](boundary_detection/all_methods_20261013/report.html): 불고기 개발 영상 1편, 어시스턴트 참조, 77조건 완료.
- [다섯 S1 방법 × 영상 10개](boundary_detection/s1_five_methods_20261013/report.html): 모델 제안 참조, 관측된 구간에서 평가.
- [스테이크 ROI 임베딩](boundary_detection/steak_roi_embeddings_20261013/RESULTS.md): 어시스턴트 검토 참조, 독립 사람 검수 전.
- [1080p 해상도·묶음 비교](image_packing/1080p_packing_20261013/report.html): 모델 출력 일치도, 일부 무효 출력 보존.
- [자동 검토 루프 완료 기록](review_loop/single_video_review_loop_fc06_session_luna/report.html): 모델 루프·DB 저장 완료, 사람 채택 없음.

## 연결된 실험

- 후보·예산 진단: fixed_camera_pilot → hs_v_ablation → pan_full_hsv → fc06_budget_diagnosis.
- 초기 불고기 점검: bulgogi_smoke → bulgogi_continuous → bulgogi_luna / bulgogi_tracked. smoke와 continuous는 서로 다른 시작 시점의 클립입니다.
- 자동 검토: single_video_review_loop_fc06(백엔드 실패) → single_video_review_loop_fc06_session_luna(후속 실행 완료).
- 입력 방식: lfs_packing_benchmark / 480p_pack4_vs8 / qhd4_native → luna_packing_integrated. 1080p_packing은 별도의 후속 비교입니다.
- 다영상 S1 비교는 archive/reference_labels/lfs_transition_windows의 기계 참조를 사용합니다.

## 지원 자료의 위치

영상 후보/수집 기록은 ../research/collections/, 방법론 선택은 ../research/decisions/methodology_review/, 프로젝트 분석은 ../docs/analysis/project_analysis/, DB 초안은 ../db/prototypes/recipe_schema_v1/, DB 점검은 ../docs/audits/, 인수인계 기록은 ../docs/handoff/에 있습니다. DB 초안을 현재 DB 스키마에 덮어쓰지 않았습니다.

## 새 실험

주제 폴더 아래 YYYYMMDD_JIRA키_실험명/을 만들고 README.md, run.py, config.yaml, runs/실행ID/를 둡니다. 인덱스에 목적, 상태, 대표 결과와 참조 라벨 성격을 등록합니다. 같은 연구 질문의 반복 실행은 runs/ 아래 쌓고, 다른 질문이나 실험 조건 체계가 되면 새 폴더로 구분합니다.

영상과 사람 라벨은 ../video/의 경로로 참조합니다. 실행 기록에는 코드 커밋, 영상 OID, 라벨 해시, 파라미터와 실행 명령을 남깁니다. historical JSON/JSONL/CSV/프롬프트/호출 기록은 원본을 보존하며, 과거 경로는 ../tools/dataset/legacy_paths.json으로 복원합니다. index의 recorded_result는 완료 여부를 추정하지 않은 상태입니다.

## 용량과 검증

이번 정리는 파일 이동과 안내 개선입니다. 프레임/입력 이미지와 SQLite 실행 캐시는 삭제하지 않았습니다. 과거 호출 증거와 재생성 가능한 캐시를 확인한 뒤 용량 정리는 별도 작업으로 진행합니다.

    python tools/dataset/validate_experiments.py
    python -m unittest discover -s tests -p test_experiment_layout.py
    node --test tests/test_recorded_paths.cjs

[이동과 검증 기록](../docs/experiment_migration.md)
