# 같은 비인과 TCN에서 Gemma·MobileNet 임베딩 비교

Jira: [S15P31E109-109](https://ssafy.atlassian.net/browse/S15P31E109-109), 대표 Story31, Epic1.

질문: 특징 추출기와 시간 검출기가 함께 달랐던 Gemma+KTS / MobileNet+TCN 비교를 분리한다. 두 기존 고정 임베딩을 1fps로 맞추고 같은 비인과 TCN, 원본 그룹 분할, seed, crop 순서, 업데이트 수, 검증 선택 및 경계 후보 예산으로 재학습한다. 32편은 이미 개발 노출된 자료이며 독립 최종 평가가 아니다. 입력 차원과 첫 projection의 파라미터 수 차이, 원래 인코더의 해상도/전처리/장치 차이는 유지하며 공개한다. 다른 세션의 Gemma B/C/D 실험과 경로·실행을 분리한다.

## 입력과 동결

- MobileNet: 기존108 `student/datasets/human_v1/data.npz`의 normalized embedding + absolute previous difference. 기존 frozen ImageNet MobileNetV3-small 224×224 캐시.
- Gemma: unified `runs/20261019_unified/features/*.egemma2_280tok_full_1fps_fp32.npz`의 frames/timestamps. 저장소에서 Gemma라고 부르는768차원/full-frame/FP32/token280 특징. 새 모델 추론/다운로드/API 없음.
- 정답:105 `contract/cohort.json`, 기존 CSV 및 개별 reviewed:true JSON. 영상 전체OID, CSV/review SHA,451개 플래그와 밀리초 CSV 반올림을 확인하며 원본 수정 없음.
- 비인과TCN은 현재 앞뒤7초의 특징 문맥을 볼 수 있다. 입력 특징의 직전 차분까지 포함하면 가장 먼 입력 영상은 과거8초다. 첫/마지막 sample은 BCE와 후보에서 제외. target은 현재 sample ±0.5초 내부 시작 경계 존재 여부다. 순간 half-second 경계가 두 sample에 포함될 수 있는 규칙을 양쪽에 동일 적용한다.
- 각 source group을seed917로 섞어4fold, test=k/validation=(k+1)%4/train=나머지. 정규화와positive weight는 train만. checkpoint는 validation weighted BCE만으로 선택. 각 fold/seed에서 양쪽crop/영상sample 순서 동일.

`config.yaml`은 JSON 문법의 YAML1.2다. Run은 입력·소스·환경·분할·설정 SHA를 학습 전에 protocol.json에 고정한다. 커밋/푸시 권한을 새로 추정하지 않으며 로컬 소스 snapshot으로 재현성을 남긴다. 결과를 보기 전 만든 설정을 바꾸면 별도 run을 사용한다.

## 캐시 끝점 차이

최초 matched_v1 입력 검사는 학습 전에 중단됐다. 두 영상(aa528944a4a3,e65db103d9c6)에서 Gemma 마지막 sample이 각각1개 많았다. 32편 공통 prefix 시각은 정확히 같고 길이 차이는1이하였다. 원본 캐시를 보존하고 양쪽에 공통인 시각만 사용하며 생략 시각은 protocol에 공개한다. failed_source.py/failure.json을 보존했고 실제 학습은 별도 matched_v2로 진행한다.

## 실행과 검증

저장소 루트에서:

```powershell
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/run.py --run matched_v2
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/verify.py --run matched_v2
```

저장된 OOF 점수를 seed 평균한 뒤 같은2/4/8후보/분·±0.5/1/3/5초 최대일대일 매칭으로 평가한다. 주 지표는 사전고정4후보/분±1초 F1이다. seed별 결과도 공개한다. KTS와 기존105 수치는 별도참고이며 이번 학습기와 같은 실험으로 섞지 않는다. 별도 verify.py가 graph matching, aggregate, split, normalizer, crop order 및 checkpoint replay를 확인한다. 원본 영상 추론시간과 인코더 성능 자체의 인과분리는 측정하지 않는다.

현재 상태와 결과는 `runs/<run>/protocol.json`, `progress.json`, `report.md`, `verification.json`의 실제 기록을 따른다.
