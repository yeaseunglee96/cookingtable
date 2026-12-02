# 다변량 영속 상태 변화점 실험

고정 카메라 김치우동 영상 3편에서 신규 S1 후보 검출 방법을 기존 균일·HSV 기준선과 비교합니다.

## 실행

```powershell
python run_experiment.py --repo-root C:\Users\SSAFY\Desktop\S15P31E109_clean
```

`labels.codex.csv`는 사람 확정 정답이 아닌 시각 검토 초안입니다. 결과는 개발용 비교로만 사용합니다.

이 실험은 외부 모델을 호출하지 않으며 기존 실험 결과를 수정하지 않습니다.
