# AI50 전용: Git 근거로 고른 Gemma 임베딩과 TCN·KTS 신호 결합

[S15P31E109-134](https://ssafy.atlassian.net/browse/S15P31E109-134), Parent Epic1 / 대표 Story31. **준비·실행 중, 성능 미확정. 로컬 미커밋·미공유.**

사용자 요청에 따라 기존32편은 이번 학습·정규화·검증·테스트에 사용하지 않는다. 과거 임베딩 모델을 고르기 위한 역사적 결과만 읽었다. 데이터는128의 AI50 동결50원본/65클립/354.18분이며 미검수 AI의 reviewed:false를 유지한다. 사람 정답 정확도를 측정하는 실험이 아니다.

## 임베딩 선정

Git 커밋 `652095c5f6d73b644e8b3c0dd8daacc33c645292`의 동일32편·동일4후보/분 비교를 감사했다. Gemma KTS F1±5초57.76%, CLIP KTS52.23%;±3초53.41%/44.31%다. DINO의별도41편54.3%는관측A지표라경계F1과직접비교하지않았다. 보편적으로최고라는뜻은아니며 이번경계검출질문에가장직접적인Git기록의상위인코더를선택했다.

선택: **google/embeddinggemma-2**, revision `914f7f89142e33e77833254d9c9b90c3cef7303b`,768D,전체native프레임,280이미지토큰. 원래Robotable wrapper와가중치가PC에없어공식SentenceTransformer구현으로고정revision을내려받아새추출한다. 과거FP32조건에서상위였던가중치를고르되실제새추출은아래사전정밀도점검후공식권장BF16계산/FP32저장으로변경했다. 옛특징캐시의bitwise재현이라고주장하지않는다. [선정감사](encoder-selection.json),[Git 원문CSV](git-ranking-evidence.csv),[공식 모델 카드](https://huggingface.co/google/embeddinggemma-2/blob/914f7f89142e33e77833254d9c9b90c3cef7303b/README.md).

전체추출전,실제첫16프레임으로엄격FP32→TF32허용→BF16의정밀도/메모리를측정했다. BF16의엄격FP32대비최소cos0.9998438/최대절대차0.003299로사전진단기준(cos>0.999,maxerror<0.01)을통과했다.32배치최대GPU allocated3.36GB,초기encoder5.513초/32프레임. 수치일치가조리검출성능동등을보장하지는않는다. 이변경은검증/테스트라벨을보고고른것이아니다. 원래모델선정조건과이번실행정밀도를구분한다. 원시점검은smoke_strict16.json/smoke_tf32.json/smoke.json/bf16-parity.json에보존했다.

## 고정 실험 조건

- 외부 TRAIN30원본45클립/검증16/개발테스트4와6수집그룹 비중첩을 보존한다. 기존 최종4원본은 결과가 이미 노출돼 이제 개발 확인 자료로 명시한다. 선택·튜닝에는 사용하지 않는다.
- TRAIN의 수집그룹은 하나이므로 strict group OOF는 불가능하다. 이번은 **원본OID4fold crossfit**이며 같은원본의모든편집클립을제외한다. 수집그룹의상관은남는다.128의미실행KTS결정을조용히바꾸는것이아니라제약을완화한별도실험이다.
- Gemma TCN과128과같은차분TCN을TRAIN의원본crossfit으로새학습한다. 원본128모델의in-sampleTRAIN점수를결합학습에사용하지않는다. 전체TRAIN으로같은차분분기를다시학습해검증/테스트에사용한다.
- 입력곡선: Gemma TCN확률1 + KTS곡선5 + AI50차분TCN확률1 =7채널. KTS는전역2/4/8후보·분DP반복도,국소2/4/8초분할이득,인접Gemma변화량이다.
- 절제비교: Gemma곡선만문맥학습,기존6채널문맥,7채널같은시점,7채널±7초문맥. 인코더는고정하며전체학습모델은28개(16crossfit+4fullbase+8meta),400updates씩총11200updates예산이다.
- TRAIN만통계계산. base최종400step고정,meta검증BCE선택. 검증16의F1±1초로임계값을선택하며±3초보조지표도기록한다. 선택/코드/모델해시를동결한뒤개발테스트4를추론한다.
- 영상은기존AI50과동일한실제PTS를확인하며전체프레임으로새추출한다. 기존224letterbox에서Gemma를계산한것처럼대체하지않는다.닫힌unknown구간·미라벨구간·클립양끝마스크와fractional목표를그대로보존한다.
- 인코더 API/유료생성호출0. 모델가중치무료다운로드와로컬GPU추론은실행한다. 새라벨생성·검수플래그변경·Gitpush/merge없음.

## 실행

추출은전용`runtime/Scripts/python.exe`,학습은기존`C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe`를사용한다. 이전완료파일/Run을덮어쓰지않는다.동일fingerprint의완료특징은검증후재사용한다.

```powershell
runtime/Scripts/python.exe extract.py --smoke
runtime/Scripts/python.exe extract.py
C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe pipeline.py --run ai50_signals_v1
```

특징/PTS/인코더메타와hash는features/,초기실행실패·네트워크복구는download로그및model-download-receipt.json,추론·평가·분할·가중치는runs/ai50_signals_v1/에남긴다. 실제완료/검증전성능향상을주장하지않는다.
