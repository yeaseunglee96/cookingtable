# 498 실행 기록

497 결과를 보존한 새 분기 exp/S15P31E109-498-s4-improve. GPU 실행 전 protocol.json·사전 고정·294예시 길이/시각 검사를 완료했다. S3는497 v4를 재사용하며 새 판독·대형 모델 호출을 하지 않는다.

EU-RO-1 카탈로그에서 A4500 20GB가 시간당$0.25로 PRO4000 $0.57보다 저렴하고 가용성 LOW임을 확인했다. 이전 최대할당9.436GiB와 이번 최대2026토큰을 근거로20GB를 선택한다. 실행은$0.35/시간 보수 예약,40분/훈련25분 상한으로 제한한다. 가용성은 생성 시 변할 수 있다.

v1 A4500 생성은 재고 부족으로 거절됐고 Pod는 만들어지지 않았다. v2는 EU-RO-1 PRO4000 $0.57/시간에40분 상한으로 생성됐으며 내부 인증·외부 감시를 유지한다. 실행 prefix s4train498/20261107_v2. 명령: controller.py --attempt v2 --gpu NVIDIA_RTX_PRO_4000_Blackwell --reserved-rate .65 --max-minutes 40 --reuse-s3-prefix s4train497/20261106_v4 (GPU 인수 실제 공백/인용은 아래 최종 실행 기록에 남긴다).

추가 학습 완료:294예시·148단계·632.878초·최대할당10.174GiB. initial→ep1→ep2의 LoRA_B 표본 변화와 기존S3/S4 파일 ETag 불변을 확인했다. 이 시점에는 새 체크포인트 평가 점수를 열지 않았다.

## v2 완료 결과

훈련2바퀴 632.88초, 최대할당 10.174GiB, 선택 base. 실제 가중치 재로딩과 첫 출력/재검토 원문·전체코어·토큰을 점검했다. 신생 Pod1개 삭제·부재 확인, 보수 추정 $0.2374, 이전 포함 $12.0581/$20.

```sh
/home/agent/.local/share/runpod-tools-venv/bin/python controller.py --attempt v2 --gpu 'NVIDIA RTX PRO 4000 Blackwell' --reserved-rate .65 --max-minutes 40 --reuse-s3-prefix s4train497/20261106_v4
python score.py --run v2
python audit.py --run v2
python collect_calls.py --run v2
python export_pdf.py
```

위 상대 명령은 실험 폴더 기준이다. 공급자 청구 원장과 예약단가 추정을 구분하며 원래 인증 파일·키·가중치는 Git에 넣지 않는다.

## v3 안정 형식 완료와 사후 품질 점검

137예시·2바퀴·70단계·285.390초·최대할당9.349GiB. 개발 기준으로ep2를 고른 뒤 기노출 확인4에서 경계F1 .393→.300과 담기 누락을 확인했다. 체크포인트 선택은 바꾸지 않고 신규 가중치의 전체 묶기 교체는 추천하지 않았다. 내용 연구 후보와 실용 파이프라인 추천을 구분했다.

```sh
/home/agent/.local/share/runpod-tools-venv/bin/python controller.py --attempt v3 --code-variant stable --gpu 'NVIDIA RTX PRO 4000 Blackwell' --reserved-rate .65 --max-minutes 30 --reuse-s3-prefix s4train497/20261106_v4
python score.py --run v3
python audit.py --run v3
python collect_calls.py --run v3
python preserve.py --run v3
python export_pdf.py
```

최초129회+재판독28회 중17회 채택, 형식실패0. 원문을 복원해 초기·재판독 결과가 동일하게 조립되는지 검사했다. GPU 입력/코드11개 SHA는v3에서stable/ 세 파일과 나머지 공통 입력을 구분해 확인했다.

기존 경계·문구를 고정하고 신규 모델 제안 합치기와 S3 직접 보존을 비교했다. 단순 보존층은51개 관측·단계 쌍을 추가하고7400→8065자(+9.0%)이며 추가 모델호출0. 정확 문자열 검사100%는 직접 복사 설계의 검사값이고 레시피 사실 정확도가 아니다. press_food cloth 같은 도구·천 대상 준비 후보를 새 음식 행동으로 추가하지 않게 제외했다. 두 회차 신규 Pod2개 삭제·실제 부재와 전체 활성0을 새 조회로 확인했다. 이번 보수 추정$0.4287, 이전 포함$12.249377/$20이다.
