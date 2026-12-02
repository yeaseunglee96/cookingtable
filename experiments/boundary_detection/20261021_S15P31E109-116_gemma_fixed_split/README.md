# Teacher–Student 동일22/4/6 분할: Gemma 비인과 TCN

[S15P31E109-116](https://ssafy.atlassian.net/browse/S15P31E109-116), Epic1/Story31. 사용자가 요청한 분할 변경을 기존109/115와 별도 보존한다.

108 `cohort.json`의 실제 전체OID와 source_group에 따라 train22/validation4/test6을 그대로 사용한다. 경계는289/84/46개다. 기존32편/451개개별reviewed:true 라벨과1fps공통시각/고정Gemma캐시를 읽고 원본을 수정하지 않는다. source group은14/4/4개이며 서로 비중첩이다. 원래 teacher 보조 손실/AI단독라벨은 이번 학습에 사용하지 않는다.

109동결비인과32chTCN(dilation1/2/4),입력L2embedding+직전차이,target현재시각±0.5초,400updates/seed,train-only정규화/positiveweight,validation weighted BCE선택을 유지한다. seed104/205/306/407/508의5개모델을 처음부터학습한다. 과거OOF가중치를재사용하지않는다. 5개모델선택과hash를모두동결한뒤test6을추론한다.

주평가는기존Gemma실험과같은2/4/8후보/분과±0.5/1/3/5초이며 주지표4후보/분±1초F1이다. 보조평가는108과같은threshold0.5/refractory2초,S2base10초/burst2초로고정하고S1F1및S2경계포착/프레임수를보고한다. 양쪽지표는정책과후보예산이다르므로분리한다. 원래108과는인과성/TCN구조/target시간정의/Teacher보조손실유무가달라서임베딩만의효과로직접순위를매기지않는다.

기존32편은OOF등에서이미개발노출됐다. 새모델의test6을훈련/정규화/체크포인트선택에서제외하지만새로운미관측최종일반화테스트가되는것은아니다. seed/threshold/모델을test성능으로선택하지않는다. 새인코더/API/다운로드없음.

실행:

```powershell
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-116_gemma_fixed_split/run.py --run fixed_v1
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-116_gemma_fixed_split/verify.py --run fixed_v1
```

실제 상태와 결과는 `runs/fixed_v1/protocol.json`, `selection_freeze.json`, `report.md`, `verification.json`의 기록으로 확인한다.

산출물은로컬미커밋/원격미공유다. index.csv는다른세션선점을존중해수정하지않고pending등록자료를이폴더에보존한다. 기존109/115/108결과와라벨·캐시는불변이다.
