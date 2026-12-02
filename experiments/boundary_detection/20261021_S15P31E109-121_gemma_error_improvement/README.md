# Gemma 분할점 누락·과검출 원본 영상 분석과 개선

**최신 결과: 기존 이상 재현율 + 과검출 감소 목표를 현재 개발 테스트6편에서 달성.** [최종 문맥 판별 보고서](runs/context_gate_v5/report.md): TP30/FP65/FN16, 재현율65.22% (기존29/72/17,63.04%). 잃었던9개 중5개 복구·4개 잔여. 검증은 기존42개 유지·추가검출을 우선해 FP46→57로 늘었으며 새 최종 일반화 성능이 아니다. 새 라벨 없는 진입점 `predict_context.py`; 5개 기존TCN+5개 단계TCN+5개 소형문맥판별기, 고정개수 없음. 선택판별기 재학습·확률192배열·독립96매칭·라벨없는6편 재현 PASS. 이 후속 작업의 새 소형트리모델60개·유료API0. 아래 기록은 각 시점의 실패/중간 결과로 보존한다.

**최신 후속 결과:** [고정 개수 제거·단계 구분 학습 보고서](runs/stage_decode_v2/report.md). 새 `predict_stage.py`는 라벨 없이 변수 개수로 추론한다. 같은 단계 안의 큰 변화를 hard negative로 하고 1·4·8초 단계 쌍 보조학습을 추가했다. 새15모델·6000updates. 테스트 TP23/FP59/FN23, 재현율50.0%로 종전 TP29/FP72/FN17 대비 과검출은 줄고 재현율은 낮아졌다. 동시 성능 목표 미달. 과거 보고서·run은 보존한다.

**현재 결과: 원본 89개 오류 분석과 4가지 개선 실험 완료. 테스트에서 재현율 상승·과검출 감소의 동시 목표는 미달했다. 기존 모델 유지, Jira 진행 중.** 새 모델 45개·10,500updates, 유료 호출 0.

[결과 보고서](report.md) · [89개 개별 영상 관찰](audit_cases.md) · [측정 요약](outcome.json) · [1차 독립 검증](verification.json) · [후속 독립 검증](followup_verification.json)

실행 순서: audit.py → cache_scores.py → observations.py → decode.py → train.py → localize.py → segment.py → verify.py 및 verify_followup.py → report.py. 각 run 디렉터리는 덮어쓰지 않는다. 실행 Python은 torch/CUDA/OpenCV/NumPy/SciPy/Pillow/Matplotlib/NetworkX가 있는 로컬 computer_vision 환경이다. 대표 8초 원본 발췌는 clips.py로 생성했다. 인코더 캐시·정규화 입력의 출처는 기존 116 protocol과 새 각 run protocol에 기록했다.

[S15P31E109-121](https://ssafy.atlassian.net/browse/S15P31E109-121). 기준은116 fixed_v1의Gemma5seed/분당4개/±1초(TP29/FP72/FN17)다. 원본89오류맥락을실제원본의전후샘플프레임으로직접확인하고,수치선택과시각관찰을구분한다. 모든관찰은에이전트샘플프레임검토이며새사람검수나전체영상재생/물리적정확PTS검증이아니다.

원본team경로는LFS포인터지만이미로컬Git LFS캐시에원본바이트가있다. 전체OID를해시검증해캐시원본을읽으며원본team파일/라벨/검수플래그를수정하지않는다. 새모델API/유료호출/인코더다운로드없음.

개선은22훈련/4검증/6테스트고정분할을보존하고,설정선택은훈련/검증만사용한다. 테스트6편은기존결과와이번오류분석에서이미노출된개발자료이며후속개선수치를새로운미관측최종일반화로해석하지않는다. 모든유한실험설정/판정규칙은해당후속test수치를계산하기전에동결한다. baseline89오류/원본예측은불변이다.

전체OID/라벨해시/예측SHA/최대일대일매칭/할당모호성/실제프레임증거는runs/baseline_audit에보존한다. 오류를발견해도과거결과나사람라벨을고치지않는다. 실패/향상없음도기록한다.
