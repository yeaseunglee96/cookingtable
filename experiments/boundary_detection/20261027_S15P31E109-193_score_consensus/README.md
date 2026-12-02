# 검수 개발 자료의 S1 점수 합의 회차

Jira [S15P31E109-193](https://ssafy.atlassian.net/browse/S15P31E109-193). 이번 사용자 지침의 개별 `reviewed:true` 조건을 적용했다. AI100 미검수 참조는 이번 회차에 사용하지 않았다.

[보고서](report.html) · [원고](report.md) · [전체 결과](runs/consensus_v2/results.json) · [독립 검산과 불확실성](verification.json).

검수16편, 286경계, 6출처 그룹에서 점수 결합6조건을 비교했다. ±3초 F1 50.2646→50.8609%, TP+2/FP−3/FN−2. 출처 단위 bootstrap95% 범위 −2.414~+2.180pp로 안정적 개선 확인은 아니다. 독립 최종평가와 운영 승격은 하지 않았다.

실행:

```powershell
python experiments/boundary_detection/20261027_S15P31E109-193_score_consensus/run.py --run 새로운ID
python experiments/boundary_detection/20261027_S15P31E109-193_score_consensus/summarize.py
python experiments/boundary_detection/20261027_S15P31E109-193_score_consensus/reader.py
```

코드 읽기: http://127.0.0.1:8873/read/S15P31E109-193 (이 PC의 서버가 필요). 공유 reader와 index는 다른 세션의 선점을 보존했다. 이 폴더의 `lessons/`는 이번 회차 전용이며 기존 lesson을 덮어쓰지 않는다.

입력은 기존 human_dev/frozen_v3 캐시와 reviewed_resume 로더다. 모델 학습·encoder 재현·전체 영상 디코드·유료/API/RunPod 호출은 없다. 현재 원본8편 SHA와 나머지8편 LFS 포인터의 OID/크기를 확인했다. 캐시 생성 속도를 현재 추론 속도로 보고하지 않는다.

`consensus_v1`은 라벨·특징 해시만 검사한 초기 실행이다. 기존 로더가 미디어 검사를 생략해도 full_sha256_verified를 쓴 오표기를 verification.json에 정정했다. `consensus_v2`는 실제 미디어 검사를 추가했고 경계 점수는 동일했다. 둘의 실행 소스는 각 protocol SHA와 일치하는 `executed_source.py`로 보존했다.

보고서 생성 중 Python 모듈 이름 `run` 충돌을 발견해 명시적 파일 로딩으로 수정했다. 초기 summarize 실행과 그에 따른 HTML 빌드는 실패했으며, 수정 후 재생성·내용 검사·DOM 검증이 통과했다. 브라우저 검사용 websocket-client가 없어 첫 QA가 실패했고 현재 Python 환경에 설치한 뒤 통과했다. 초기 GitLab API는 현재 Git 인증으로 PRIVATE-TOKEN/Basic 모두 HTTP401을 반환했다. Git 원격 읽기와 API 인증은 별도로 기록한다.

다음 회차의 후보는 출처별 FP/FN 회귀 사례를 확인하고 별도 동결한다. 이번 코드가 종료된 뒤 백그라운드 모델 개선은 실행되지 않는다. reader는 읽기 전용 서버다.
