# 장면 표본 기반 조리 단계 어휘 후보

영상마다 최대 20개 장면을 Luna로 보고, 재료명에 독립적인 요리 작업·단계·상태 어휘를 수집합니다. HSV는 장면 다양성을 위한 표본 선택에만 사용하며 성능이나 경계 검출 정확도를 평가하지 않습니다.

결과는 [어휘 목록](VOCABULARY.md), [조사 보고서](REPORT.md), [영상별 장면 모음](COVERAGE.md)에 있습니다. 어휘 후보 CSV는 시간 구간 라벨 CSV와 다른 연구용 사전 양식입니다. 사람이 검수한 라벨이나 앱의 고정 허용 목록이 아닙니다.

## 재현

Python 환경에 OpenCV, numpy, Pillow, jsonschema가 필요합니다. 모델 호출은 로그인된 Codex CLI를 통해 gpt-6-luna/medium을 명시하며 다른 모델로 대체하지 않습니다.

순서대로 실행합니다.

```powershell
python research/vocabulary/20261014_luna_scene_survey/run.py prepare --workers 4
python research/vocabulary/20261014_luna_scene_survey/run.py analyze --workers 3
python research/vocabulary/20261014_luna_scene_survey/run.py merge
python research/vocabulary/20261014_luna_scene_survey/audit.py
```

원본 영상은 수정하지 않습니다. 선택 프레임 시각, 출처 OID, 장면 이미지 해시, 실제 프롬프트, 모델 원본 응답과 사용 기록을 보관합니다. 검증 완료한 영상은 재호출하지 않습니다. 원시 응답의 근거 없는 비교용 후보를 제외할 경우 원본을 보존하고 파생 observations.json 및 validated.json에 기록합니다.

inventory.json은 조사 당시의 목록입니다. video/manifest.csv에 없는 로컬 영상도 source.json의 catalog_record를 통해 포함하며 원본 파일 해시가 일치해야 분석합니다.
