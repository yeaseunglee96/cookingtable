# S1 자료 Git 공유 · S15P31E109-102

2026-10-20 사용자 요청에 따라 최신 원격 master에 현재 미공유 자료를 결합했다. 기존 작업 폴더·사용자 라벨·다른 세션의 진행 중 실험은 유지한다. 실행 당시의 소스 HEAD·코드 해시·로컬/미공유 상태 기록은 역사적 증거이므로 새 커밋 상태로 일괄 덮어쓰지 않는다.

## 바로 읽는 자료

- [S1 실험·최종 결과](../../../experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation/README.md)
- [S1 개선 조사](../../../research/decisions/20261020_s1_improvement_audit/README.md)
- [소형 모델 상세 파이프라인](../../../experiments/boundary_detection/20261020_s1_model_explainer/small-fusion-pipeline.png)
- [팀 공유 한 장 파이프라인](../20261020_S15P31E109-92_s1_pipeline/s1-pipeline-v3.png) · [편집 SVG](../20261020_S15P31E109-92_s1_pipeline/s1-pipeline-v3.svg)
- [검수 목록](label_review_checklist.md) · [현재 워크스페이스 규칙 사본](workspace_rules.md)
- [소형 모델 실행 묶음](../../../research/assets/S15P31E109-91-small-model.zip)

코드·현재/과거 실행의 작은 메타데이터·보고서·최종 소형 인코더와 학습 head는 직접 공유한다. 실행 가능한 소형 묶음에는 MobileNet 특징 인코더도 있다. 큰 비교군의 사전학습 DINOv2 가중치는 포함하지 않으며 원래 프로토콜의 모델 ID·revision·해시로 별도 준비한다.

## 전체 실행 근거의 손실 없는 아카이브

[전체 근거 ZIP](../../../research/assets/S15P31E109-91-full-evidence.zip)은 LFS로 보관한다. Task91의 최종·과거·실패 실행,체크포인트,OOF,특징,상세 선택·판정 JSON,Task90의 완료된 paper_top10과 필요한 동결 특징 의존성을 원래 바이트로 보존한다. 큰 JSON·중간 가중치·특징은 기본 체크아웃에 풀지 않아 Git 이력과 탐색을 가볍게 유지한다.

[evidence_manifest.json](evidence_manifest.json)에 원래 경로·바이트 수·SHA256·아카이브 해시와 제외 사유가 있다. 동일 내용은 객체 하나로 묶고 복원할 경로는 모두 유지한다. 검증용 ZIP 압축 해제 복사본과 Python 캐시는 새 공유 대상에서 제외했으며 로컬 원본은 삭제하지 않았다. 환경·자격증명은 공유하지 않는다. 과거v1 지표 오류와 정정 근거도 보존했고 공식 결과는v2를 사용한다.

저장소 루트에서 실행한다.

```powershell
git lfs pull --include="research/assets/S15P31E109-91-full-evidence.zip,research/assets/S15P31E109-91-small-model.zip"
python docs/handoff/20261020_S15P31E109-102_publication/restore_evidence.py --verify-only
python docs/handoff/20261020_S15P31E109-102_publication/restore_evidence.py
```

학습 당시 동결한 검수 CSV·JSON 84개도 원본 바이트로 ZIP에 보존했다. 기존 Git 파일은 줄바꿈이나 이후 수정으로 당시 해시와 다를 수 있으므로, 기본 복원은 현재 라벨을 덮어쓰지 않고 실험 자료만 복원한다. 당시 라벨까지 재현하려면 비어 있는 별도 폴더를 지정한다.

```powershell
python docs/handoff/20261020_S15P31E109-102_publication/restore_evidence.py --root C:/s1-frozen-evidence
```

현재 저장소에 라벨까지 복원하는 `--include-references` 옵션도 있으나, 다른 파일이 이미 존재하면 보존하고 오류로 멈춘다. 최신 아카이브 해시·경로 목록은 `evidence_manifest.json`과 ZIP 내부 `MANIFEST_v2.json`이 기준이다. `preparation_receipt.json`은 라벨 스냅샷을 추가하기 전 준비 단계의 기록이며, 추가 결과는 `frozen_reference_snapshot.json`에 있다.

현재 파일과 해시가 같으면 건너뛰고, 다른 파일이 있으면 보존한 채 오류로 멈춘다. 일부만 복원할 때는 `--select experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation/runs/20261020_final41_s1_v1/`처럼 접두사를 지정한다. Windows에서는 짧은 체크아웃 경로를 사용하면 깊은 과거 실행 경로의 도구별 경로 길이 제한을 피할 수 있다.

원영상은 기존 manifest와 LFS를 사용한다. 전체 원영상을 이 ZIP에 중복 저장하지 않는다. 영상의 원출처,개인 검수와 합의 상태,공통32와 확장41 코호트 구분은 그대로다.

## 공유 상태와 범위

청경채의 새 사람 검수 CSV/JSON과 기존 프로젝트·초안·관찰 이력을 함께 보존한다. 체크는 실제 값 그대로이며, AI 초안을 사람 검수로 승격하지 않는다. 새 검수 CSV와 JSON은 플랫폼별 줄바꿈 변환으로 동결 해시가 바뀌지 않도록 해당 경로에 바이트 보존 속성을 적용한다.

index.csv는 기준 HEAD·로컬·최신 원격을 행/필드별로 비교해 결합하며 원격의 다른 실험 행을 제거하지 않는다. 진행 중인 다른 세션의 segmentation_search 파일은 복사·수정하지 않는다. 워크스페이스 규칙은 여기 사본을 남기며 다른 PC의 에이전트 설정을 자동 변경했다고 주장하지 않는다.

Git 커밋·푸시와 LFS 검증의 실제 결과는 Jira102 및 별도 게시 영수증에 기록한다. 이 문서 작성만으로 원격 게시 성공을 추정하지 않는다.
