# 고정 영상 표현은 같은 원본의2D 표현보다 경계를 잘 구분하는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 가용8편 제한 회차 완료, 다음 사용자범위 AI100으로 전환 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1; 다음AI100 Task -200 |
| 질문 | 단순 지속성proxy 실패 뒤 사전학습video 표현의 후보filter가 개선되는가 |
| 대상 | 실제원본있는8편·163경계·3source그룹; 나머지8포인터는 사전제외 |
| 정답 성격 | B 개인 사람 검수·human_reviewed_personal; 개별reviewed:true만 사용 |
| 평가 층 | 시간경계 후보filter; Kinetics 행동분류 정확도/의미판독 미측정 |
| 판독 주체 | R3D18 KINETICS400_V1 고정512특징 vs 같은RGB창 MobileNet576 frame평균; 새학습0 |
| 매칭 · 허용 오차 | 동일8편·동일최대개수1:1±1/3/5초; 주±3초·Hungarian검산 |
| 예산 | parent후보258개×offset2×side2=1032창,유효1020창×16frames; 각encoder16320frame visits;12gate조건×3sourcefold |
| 기준선 · 상한 | 같은8편 frozenMobile/rescue를재계산;16편 pooled점수와 분리; 후보pool 밖 FN52의 구제는 시험안함 |
| 개발 · 평가 분할 | 기노출가용8의unknown6편한그룹+known2그룹; outer제외fit에서만선택,최종봉인 |
| 코드 · 자료 | 로컬미커밋작업본; video_compare_v1실패→source/샘플링정책변경v2; artifact_manifest_video.json |
| 모델 · 비용 | 공식weights다운로드1회 133546016bytes; 새패키지0/전역변경0/API·agy·RunPod0; 금액미측정 |

![같은 RGB창의 두 표현 비교](figures/video_flow.svg)

그림1.다른입력예산/전처리/사전학습차이를고정1fps모델의우월성으로단순해석하지않는다.

## 요약

쉽게 말하면: 실제영상이있는8편에서같은RGB창을고정video encoder와2D frame평균에넣었다.3D규칙은fit조건을통과하지못해부모결과를그대로썼고,2D규칙은precision이올랐지만recall과F1이떨어졌다.현재보충방법을넘는개선은확인하지못했으며결과와실패를보존하고사용자가요청한AI100 테스트로전환한다.

## 1. 질문과 범위

[사례·gate회차](case_report.html)에서단순proxy6조건이전foldfallback이라표현가설을바꿨다.[EfficientGEBD 원문](https://arxiv.org/html/2407.12622v1)의선택2.2/2.3은시간·공간표현을함께다루는동기다.이번R3D18은원문CSN/DiffMixer와다르고encoder/head학습도없으므로논문재현이아니다.개별checkbox·CSV·원본·최종분할은변경하지않았다.

## 2. 정답 자료

사전고정한실원본8편과정확한라벨경로다.나머지8편은이번new-video실험에포함하지않았고새로운다운로드를하지않았다.아래8편/163참조만으로baseline과rescue도다시계산했다.16편/286참조의기존결과를대조숫자로붙이지않았다.

| 전체OID | source그룹 | 개별사람검수JSON |
|---|---|---|
|sha256:03c4a9ca683fe81a4134a6f30a52eacab1e8b9c3b0543f8ee93acfcf7b6db86a|url:https://www.youtube.com/watch?v=zsDQ1FKTFqk|Dataset/annotations/sha256-03c4a9ca683f/labels_고지혁.json|
|sha256:07562391322b05b4b5fa0be99a7f5dd8de5cfcc41a1e0a1d72859c752d010b0f|unknown_source_all|Dataset/annotations/sha256-07562391322b/labels_진미리.json|
|sha256:237df28acd313e676c74de0d16fd33226ba29ac8ab1727f1118c146d19151152|unknown_source_all|Dataset/annotations/sha256-237df28acd31/labels_진미리.json|
|sha256:42eb79bb7b8dfce838c662cf5adc4da21905272e0bd9e94b31c6c7f0e5d1d503|unknown_source_all|Dataset/annotations/sha256-42eb79bb7b8d/labels_진미리.json|
|sha256:a4662d08597e50899023956edbc257d29e84ec06aaed7b4ede75aa18a6ccec28|unknown_source_all|Dataset/annotations/sha256-a4662d08597e/labels_진미리.json|
|sha256:ae125f5dd5b32f1aa21948581ccab38826c860652cd6a1b67954f1b757b630d9|unknown_source_all|Dataset/annotations/sha256-ae125f5dd5b3/labels_진미리.json|
|sha256:d9d173a08b13c39eefcc5441db23bf0e38eb29ee893da8de2ef88d64a8d04717|unknown_source_all|Dataset/annotations/sha256-d9d173a08b13/labels_진미리.json|
|sha256:dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46|url:https://www.youtube.com/watch?v=5qbePpD4MsI|Dataset/annotations/sha256-dccab305e722/labels_진미리.json|

CSV/review/audit·특징hash와개별reviewed를재검증했다.새clip문맥이검수coverage를벗어나거나clipedge이면해당video feature를미측정으로두고parent예측을보존한다.그reference를FN분모에서삭제하지않는다.1032후보side창중유효1020개,미측정12개다.

## 3. 방법과 비교 대상

[공식Torchvision0.22 R3D18 문서](https://docs.pytorch.org/vision/0.22/models/generated/torchvision.models.video.r3d_18.html)와설치된torchvision0.22.1+cu128의enum/전처리를확인했다.실제weights URL은 [공식download](https://download.pytorch.org/models/r3d_18-b3b3357e.pth),SHA256는 `b3b3357ead25631ec9c57362ff2128a92d0427e01e2cd184951a44380c3f2e9d`다.먼저batch1/2smoke에서유한512출력과VRAM을확인하고batch2를고정했다.

기존FFmpeg7.1의CUDA표면decode→0.065초이상간격선택→hwdownload→bilinear171×128resize를쓰며선택된실제PTS를저장했다.두encoder모두그RGB의동일112center crop을입력받는다.R3D는공식mean/std,2D는ImageNetmean/std를쓴다.2D112입력은보통224인MobileNet의표준크기재현이아닌matched-pixel대조다.모델capacity·pretraining·정규화도달라순수temporal convolution효과만분리한인과실험이아니다.

각parent후보전후±1.5/3초center에서1초16frame을추출하고pre/post embedding cosine거리로filter한다.각표현×offset2×quantile5/10/20%=12조건이다.모든기존예측을보존한이전gate와달리이번에는parent후보전체를거를수있다.두표현은동일후보pool/RGB시간범위/조건수/정책을쓴다.새encoder가보지않은pool밖FN은여전히남는다.

## 4. 측정 방법

outer source그룹을제외한fit후보의valid거리만으로quantilethreshold를정한다.fitP가parentfitP보다2pp이상높고fitR이fixedMobilefitR이상인조건중precision/F1/recall/고정순서로선택,없으면parentfallback이다.outer점수로재선택하지않는다.unknown6편을held하면fit은known2편뿐인극소조건이므로내부결과의대표성·안정성에강한한계가있다.새원본8점수의학습용fit정책은in-sample이며nested검증이라고부르지않는다.

batch2·FP32·TF32off·기존torch2.7.1+cu128/RTX4050 Laptop6GB를사용했다.오프라인미래최대3.5초+선택framejitter와추가decode/encoder비용이있다.기존cached-head속도와같은조건비교가아니다.

## 5. 결과

| 같은8편 방식 | P (%) | R (%) | F1 (%) | TP/FP/FN | FP/유효분 | 짧은누락 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|---:|---:|---|
|fixed_mobile|42.358|59.509|49.490|97/132/66|3.474|50.56|1회·가용8/3그룹|
|ungated_rescue|43.023|68.098|52.732|111/147/52|3.868|41.57|1회·가용8/3그룹|
|matched112_mobile|46.445|60.123|52.406|98/113/65|2.974|49.44|1회·가용8/3그룹|
|r3d|43.023|68.098|52.732|111/147/52|3.868|41.57|1회·가용8/3그룹|

R3D는3fold모두parentfallback이어서3D개선이아니다.matched2D는parent대비P+3.422pp/R−7.975pp/F1−0.325pp의tradeoff다.영상표현이일반적으로무효라는반증이아니라현재후보거리filter·작은그룹·전처리조건의개선미확인이다.

| 표현 | outer그룹 | fit/held 편 | 선택 | 사유 |
|---|---|---:|---|---|
|matched112_mobile|unknown_source_all|2/6|{'representation': 'matched112_mobile', 'offset_s': 3.0, 'q': 0.1}|fitconstraints_satisfied|
|matched112_mobile|url:https://www.youtube.com/watch?v=5qbePpD4MsI|7/1|{'representation': 'matched112_mobile', 'offset_s': 1.5, 'q': 0.1}|fitconstraints_satisfied|
|matched112_mobile|url:https://www.youtube.com/watch?v=zsDQ1FKTFqk|7/1|{'representation': 'matched112_mobile', 'offset_s': 3.0, 'q': 0.2}|fitconstraints_satisfied|
|r3d|unknown_source_all|2/6|parent fallback|no_feasible_gate_parent_fallback|
|r3d|url:https://www.youtube.com/watch?v=5qbePpD4MsI|7/1|parent fallback|no_feasible_gate_parent_fallback|
|r3d|url:https://www.youtube.com/watch?v=zsDQ1FKTFqk|7/1|parent fallback|no_feasible_gate_parent_fallback|

실측decode 90.858초,R3D입출력포함forward 47.039초,2D 4.612초.원본읽기/두encoder/캐시저장wall합 143.861초다.이는새feature가없던회차의선택clip추출비용이며OS/driver cache를비운cold수치가아니다.모델load/warmup 2.723초와최초weightsdownload/load21.201초는별도다.초기후보생성은기존캐시를읽었으므로원본→최종S1전체파이프라인RTF가아니다.torch최대allocated 270.21MiB이며NVDEC/driver포함총VRAMpeak는측정하지않았다.

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 관측과처리 |
|---|---|---|
|v1 sampling실패|기타|최근접각target선택의half-frame tie/반올림으로16요청→11distinct,중복excess5.첫실패는저장PTS+원래source순서로사후재구성한것이며원본failure는보존|
|v2 sampling정책변경|기타|neareststart+연속16선택으로변경,assert16distinct/maxgrid오차<0.04유지.동일8편분모유지하며새run/source/hash로기록|
|rawRGB미기록|관측 안 함|당시1020clip의rawRGBhash는없다.공유tensor구축source·동일PTS/cacheidentity와후술대표8검증의범위를구분|
|3Dfallback|신호 무반응|fitP/R조건을만족한R3D거리gate없음.원문video모델전체나fine-tuning효과를시험한것은아님|
|작은fit/source편중|기타|3그룹중unknown6/known1/known1이라한outer의fit2편만남음.단순fold이름이독립일반화증거는아님|

## 7. 다음 단계에 주는 것

동일거리threshold를무의미하게확장하지않는다.고정표현의작은정규화classifier를다음가설로원문탐색했지만새사용자가AI영상100편테스트를요청해사람16편linear학습은**구현/실행하지않았다**.pending_hypotheses.json에읽은범위와미실행계획을남겼다.

현재모든GPU/검증process는종료됐고자료를보존한안전경계다.다음Task S15P31E109-200에서최신AI100manifest/129clip·미검수AI참조·closedguards·기존분할/노출·원본캐시가용량을먼저감사한다.그자료를사람정답/독립최종평가로승격하지않는다.새사용자범위가현재우선이며본인체크·원본은그대로다.

## 8. 한계

가용성으로선택한개발8편이고16편전체/새촬영일반화를대표하지않는다.같은개발데이터를여러번본후가설을추가한노출이있다.작은3source와in-sample fit선택,서로다른backbone/pretraining/norm이함께작용한다.기존부모pool밖FN52에대한densevideo검출은하지않았고의미분류도측정하지않았다.

Torchvision라이브러리의BSD3-Clause는 [공식LICENSE](https://github.com/pytorch/vision/blob/v0.22.1/LICENSE)에서확인했다.[공식모델안내](https://docs.pytorch.org/vision/0.22/models.html)는pretrainedweights와trainingdataset의조건이별개일수있음을명시한다.일괄라이선스확인완료라고표시하지않으며weights는Gitignored로컬runtime에만있고재배포/운영배포하지않았다.

## 9. 재현

run마다source snapshot/모델SHA/정확subset/참조hash를보존했다.실패v1→정책변경v2와samplingverifier를연결한다.verification_video_features.json은1020clip의실PTS16distinct·연속index·span1.000–1.001초·최대grid오차0.033334초,34256decodeframes,cachehash·모든savedfit/held/finalHungarian·그룹/quantile선택을PASS했다.

별도input_pairing_verification_v1은8원본prefix각16frame에서실제두modelprehook입력을역mean/std→×255→round/clamp uint8로복원해원RGB/3D/2D의SHA를대조,PASS했다.이는사후대표8clip의양자화후byte동등검증이며당시1020전체rawRGBhash를소급생성한것이아니다.1020PTS검증과8RGB검증을분리한다.원본byte/검수체크·benchmarkcache는변경하지않았다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
|2026-10-26|v1실패의component재구성|targets/indices/actualPTS/11distinct/중복5/maxdelta를사후addendum으로보존|
|2026-10-26|neareststart連続16のv2|샘플링정책변경·source/failedhash연결,품질지표를본뒤조건변경아님|
|2026-10-26|저장PTS검증59window정정|메시지84는오기,실제verification_video_sampling.json의59를원본대로보존|
|2026-10-26|대표8RGB후검증범위명시|1020전체동등입력의사후확정으로과장하지않음|
|2026-10-26|AI100최신지시로범위전환|사람16/8결과·실패보존,새미검수AI실험은-200에서분리|
