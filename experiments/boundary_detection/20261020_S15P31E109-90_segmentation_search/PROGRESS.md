# 60 completed runs; W61 v2 running; startup failure preserved; primary 1s 85% unmet

The [fixed-policy combination feasibility audit](diagnostics/20261020_hybrid_feasibility_v1/README.md) passed exact fractional optimization,independent count DP and96bipartite matching replays. Even GT-assisted hard per-video routing among ten saved F1/IoU policies is bounded at58.72%F1. Pruning only the five F1 policies is bounded at84.89%(309matchable boundaries);adding IoU policies expands the relaxed bound to90.31%(345). These are oracle limits,not detector performance;no oracle choices enter future scores. This rules out simple routing as the whole85%solution and motivates boundary-level score-pattern matching with richer candidate evidence. No new detector run,frame decode,model or paid call. Completed summary remains53runs;actual best F152.37%,separate-policy observed IoU59.59%.

W53 passed [publication validation](runs/20261020_wave53_reciprocal_profiles32/publication_validation.json). Main boundary F1 remains52.37%and reproduces all32old F1 timestamp arrays (same-policy IoU52.48%). The observed conditional reverse1/interval_iou point high is59.5924%,with same-policy boundary F144.78%;do not merge these distinct policies. The separate main IoU policy is58.44%. [Readable interpretation](runs/20261020_wave53_reciprocal_profiles32/interpretation.md).

Compared with previous observed best IoU59.0027%,the point gain is0.5897percentage points;the descriptive conditional paired-group bootstrap delta range is-1.60to+3.58points. Matched one-way already gives59.5240%,so reverse1 adds only0.0684points with a range including zero. This is not an established general improvement. Primary1sF185% remains unmet.

Reverse1F1-selected dense-video F1 rises54.48to56.21%,while sparse-video F1 falls45.88to38.87%. Singleton hits rise56to69/107,but extra FP reduce overall F1. [Strata and assignment bounds](runs/20261020_wave53_reciprocal_profiles32/strata/report.md). [Fixed-parameter transfer](runs/20261020_wave53_reciprocal_profiles32/matched_transfer/report.md) shows severe recall loss without reselection;its policy-key schema failure and separate192row audit recovery are preserved without changing original numeric files or restarting the detector.

All4numeric and29postprocess steps passed.32original-frame sheets were reviewed:22direct case inspections over20distinct new image hashes,10published exact-image reuses. Extra reverse1review is explicitly posthoc. All4viewers and scientific plots checked;agent observations are not human GT review or full video playback. Completed summary:53runs/109main/226conditional policy rows,no detector currently running. Human451segments/419boundaries unchanged;new encoder/head training and paid API calls zero. Continue the authorized1s/85% research on fixed human density;development exposure remains explicit.

W53 is running at source `d767517c`:matched one-way versus reverse1/3/7 support on frozen joint75 descriptors,[2738fixed settings](RECIPROCAL_SEARCH_PROTOCOL.md),87616held-out output rows planned. [Live-verified launch](pipeline_receipts/20261020_wave53_reciprocal_profiles32_launch.json). No completed W53 detector result yet.

[Four-query pilot](diagnostics/20261020_reciprocal_pilot_v1/README.md) checked16native old curves and144reverse samples;the [actual adapter](diagnostics/20261020_reciprocal_adapter_v1/receipt.json) verified128reference exclusions,64exact old control arrays and16candidate interpolations. Six kernel/grid tests passed. No new encoder/head,video decode or paid API call. Reverse support may lose repeated legitimate actions;the matched unfiltered control is retained.

[Candidate-support oracle](diagnostics/20261020_candidate_support_v1/README.md) supports404/419boundaries from6807candidates,relaxed F1 ceiling98.18% ignoring scores/spacing/caps. This is not detector performance. At least310TP are needed for85% even with0FP;current210TP/173FP remains far below that requirement. No oracle locations/counts enter scoring. Completed summary remains52runs/107main/216conditional policies.

W52 passed [publication validation](runs/20261020_wave52_occupancy_motifs32/publication_validation.json) and [original-frame review](runs/20261020_wave52_occupancy_motifs32/standard_frame_review_validation.json). The six signed/unordered occupancy-motif conditions score F1 46.21-49.04%,below the unchanged52.37% baseline. Color/signed gains20TP but adds116FP;singleton hits rise56to66/107,yet sparse-video F1 falls45.88to39.62%. The24review sheets distinguish quiet-state timing,visible missed additions,and meaningful subactions inside broad human labels. Twelve sheets were directly inspected;twelve verified identical prior reviews were reused. These are agent observations,not human GT review.

[Readable interpretation](runs/20261020_wave52_occupancy_motifs32/interpretation.md),[density/frequency assignment bounds](runs/20261020_wave52_occupancy_motifs32/strata/report.md),[all condition results](runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md). Four numerical steps passed;postprocessing preserves a Windows260-character log-path failure after18steps and a successful two-step recovery. The detector was not restarted. All64actual main endpoint arrays exactly match the old policies.

Completed summary:52runs/107main policy rows/216conditional policy rows,no detector currently running. Human451segments/419boundaries unchanged;paid API calls zero. Current best boundary F152.37% and separate-policy interval IoU59.00% remain unchanged;85% unmet. Research continues on fixed human density and +/-1s one-to-one matching. Repeated development exposure limits generalization claims.

W52 is running at code `1debcc2c` with the [frozen grid](OCCUPANCY_MOTIF_SEARCH_PROTOCOL.md) and [live-verified launch snapshot](pipeline_receipts/20261020_wave52_occupancy_motifs32_launch.json). It compares signed versus unordered occupancy motifs in 2,066 configurations on the unchanged 32-video cohort. Its four-step numerical pipeline is followed by analysis and actual original-frame error review. No completed W52 performance is claimed yet; 51 completed runs, 105 main policy rows and 202 conditional policy rows remain the completed summary.

The [score preflight](diagnostics/20261020_occupancy_scores_v1/README.md) passed: 1,536 curves / 1,705,152 native values; 4,608 native samples checked by direct distances (maximum error 1.20e-13), all 330,156 candidate values and 3,301,560 mixtures checked. Unchecked native distance points are explicitly distinguished. Eight source tests and four CLI checks passed. No new video decode, model forward or paid API call.

Signed occupancy temporal-motif preparation passed the [full-cache preflight](diagnostics/20261020_occupancy_motifs_v3/README.md): 32 caches / 35,524 source frames / 384 descriptor tables / 417,456 complete-context vectors independently reconstructed with direct bin slice means (maximum error 0.0). All 128 group/fold-excluded reference pools and 64 exemplar bank pairs checked. Five kernel tests passed; earlier numerical-equality test and two input-schema preflight failures are preserved. This is not a new detector result; 51 completed runs and best F1 52.37% remain unchanged. No model/paid calls or new video decode. Next: validate fold-excluded signed versus unordered nearest-example scores before freezing the benchmark grid.

W51 completed 2,066 configurations / 66,112 held-out prediction records on the unchanged 32-video development cohort. The main F1-selected policy exactly reproduces the previous policy: precision 54.83%, recall 50.12%, F1 52.37%, with same-policy interval IoU 52.48%. New color/background change conditions reach F1 41.17?45.23%; none improves the baseline. The separate global best interval-IoU policy remains W46 center75 at 59.00% (its boundary F1 is 44.62%). These are different policies. The 85% targets remain unmet.

[Interpretation](runs/20261020_wave51_border_changes32/interpretation.md), [publication validation](runs/20261020_wave51_border_changes32/publication_validation.json), and [full comparison](summary/comparison.md). All 24 pipeline steps passed, with 512 selected metric rows, 474 independent utility optima, 384 independently reconstructed saved score curves, and 27 frame-review sheets (13 directly inspected / 14 hash-verified prior reviews). These are agent observations, not human review. Paid API calls: zero. Human reference labels and their density are unchanged.

Summary: 51 completed runs, 105 main policy rows, 202 conditional policy rows, no detector currently running. Repeated development exposure limits generalization claims; none of these results is an independent final evaluation. Continue the authorized local search toward 85%.

## Earlier progress (historical snapshots)

W51? [?? ??](pipeline_receipts/20261020_wave51_border_changes32_launch.json)?????. ?? `3d03694a`??32?/2066??/66112heldout???????,?????27188???6932????????/???????.32??????15???????384????/1536??/10752????????????. ????????????????????????/?????????. ?F1/IoU???????50????52.37%???????1?85%???0 ??.

?? ?? [?? ?? ?? ??](diagnostics/20261020_border_change_adapter_v1/README.md)???0?55.01??????.384???/1705152signed/426288???1536??330156??10752??2311092???????????????2.22e-16??.32?????/15????????????proxy?2066???????????. ?????/P/R/F1/IoU???run??,50?????52.37%???????1?85%???0 ??.

?? [3??/15?? ??? ??](diagnostics/20261020_border_occupancy_visual_v1/review.md)?????. ????????????????????????????. ?/?????????????????proxy?2066?????????. ??3?????15???????????????????. ???????384???/1536??/10752?????????. ???/F1/IoU/??run????,50?????52.37%???????1?85%???0 ??.

???? [??32? ??????](feature_sets/20261020_border_occupancy_4fps_v1/README.md)???0?2414.77??????.35524???SHA/??EMA???96????288????1152??????????????2.97e-8??. ??FFmpeg/??????????????????????. ??3?????????????????????????????????. ???/????run??,50?????52.37%???????1?85%???0 ??.

?????? [??? ?????](diagnostics/20261020_frequency_assignment_v1/interpretation.md)?????.768?/24?????1?128??216min/max witness?????.1????hit???56~57/107?W50 ??3? 67~68/107?????TP?????????.2~4?/?5??1?????????,??F1?FP+96???52.37?51.56%?. ??????????/???????????/?F1????. ???/??/???0,???run????. ??????????1?85%???????.

????/????? [24?? ?????](BORDER_CHANGE_PIPELINE_PROTOCOL.md)?????. ??/???/???????????24???????????. ??????/????/????????????????. ??????????????????????????Git/????????????????. ??32?/35524????????????????????????/??run??,50?????52.37%???????1?85%???0 ??.

?? [32? ?? ?? ??](feature_sets/20261020_border_occupancy_4fps_v1/README.md)???0?2418.30??????.35,524???/12??/426,288??32NPZ/????SHA???????????????. ????????PID2908?????/????????????. ???????/????????????????. ??3????????????????F1/IoU???run??,??52.37%?50?????????1?85%???0 ??.

??? [????/?????? ??](BORDER_CHANGE_REVIEW_AND_TOLERANCE.md)?????. ????????/q95???/???????????????,?/????/?????18??????1/?3?1152??????.3??/3CLI???????????????/????/??????????. ????????????????bootstrap???????????????. ?????????????????????????/??run??,50?????52.37%??1?85%???0 ??.

?? ? [??/?? ??](BORDER_CHANGE_RUN_VALIDATION.md) ?CLI?????.66112?????512??????utility/NetworkX P/R/F1?64????/?????16528??/64??/16???????. 2??/2CLI?????????????????????. ??64/448??????NetworkX??????????. ????/??/?????????????????run??,??52.37%???????1?85%???0 ??.

? ?? ??? [?? ?? ??](BORDER_CHANGE_SEARCH_PROTOCOL.md)? ????. heldout????????????? ?3?????23???2???CLI?????. ??2066??/66112heldout????64/????448????64??????????. ??????????3????????????????????????????. ?????????????????/??/??run???. ?????50?????52.37%??1?85%???0 ??.

? ?? ??? [?? ?? ?? ??](BORDER_CHANGE_VERIFICATION_PROTOCOL.md) ??? ????. ???? ??convolution/??????scalar??? ????3??? ???20???3???CLI? ????. 240??????40?????1???? ?? ?? ??? ????. ?? ?? ?384???/1,536??/10,752?? ??? ????? ??? ??? ???? ???????/??/F1/IoU ????. ??32?????????????? ???? ??52.37%?50????1?85%???0? ????.

?? ???? [?? ?? ??](diagnostics/20261020_border_frozen_controls_v1/README.md)? ??32??? ????. ?? `cc2e345f`,??0?2.41???256fold/query??? scalar ?? ??0???64?? ?? ???????? ?? ? ??8???/64??????. ???? ??/????/??/F1/IoU? ??????? ???. ???????? ??? ???? ??52.37%?50??????????0??1?85%??? ????.

?? ?? [??? ??](BORDER_CHANGE_ADAPTER_PROTOCOL.md)?2,066??(??2??/??????48/?6???336)? ????. ??13+?4=17???2????? ????. ???? ????????? ???? ??? ?????? ???. ????? ??PID? ??? ? ??3??? ???? ?????? ????? ??????????Git??? ?????. ?? ???????/?F1/IoU/??run? ?? ???????52.37%?85%?????0 ??.

?? [?? ??? ?? ??](BORDER_CHANGE_KERNEL_PROTOCOL.md)? 6??? ??7??,?13??? ????. 40?????????????=240??? scalar ?/?? ???? ????. ?? ??? ??? ?? ???????? ??? ?/??/???? ?????. ??/q95???? ???? ?? ??????????F1/IoU? ??. ??32????????? ??????? ????. ??F152.37%???50???1?85%???0 ??.

??? [?? ?? ??](BORDER_OCCUPANCY_PROTOCOL.md)? 7?? ???40 scalar ??? ????? FFmpeg ? ? ??? ????. ?? `3d157210`?? ??32?? 4fps?12?? ??? ?? ?? ??? SHA/96??? ?? ??? ?? ?? ???. [?? ??](pipeline_receipts/20261020_border_occupancy_launch.json)? ??? ????. ??/??? ???? ? ????? ???0??. [? ?? ??? ??? ??](review_border_occupancy.py)? ??? ???? ?? ?? ?? ? ????. ?? ? ????F1/IoU??? run? ?? ??50?????F152.37%???IoU59.00%???1?85%??? ????.

누적 oracle v3를 소스 `6fb38a65`에서 종료0·113.79초로 완료했다.44호환실행/3,692,224행의정답선택상한은311/405=76.7901%,TP311/예측391/정답419이다. 정수잔차0·예측개수DP7,946상태·기존부동소수풀이일치,32실제witness의SciPy/NetworkX/greedy매칭과[완료검증](diagnostics/20261020_whole_configuration_oracle_v3/publication_validation.json)을통과했다. [해석](diagnostics/20261020_whole_configuration_oracle_v3/interpretation.md). 이전v2의25실행/1,873,216행/594/805도재현했다. 실제F1로보고하지않으며기존한설정선택을넘는국소경계조합/시각보정/구별정보가다음탐색범위다. 검출50회·최고52.37%·원래사람밀도·유료0·85%목표유지.

누적 전체 설정 oracle v3를 준비했다. [명세](CONFIGURATION_ORACLE_V3_PROTOCOL.md)에 따라W32이후publication완료까지 요구하고같은32편/원본/라벨/경계/fold만포함한다. 새정수풀이·전체예측개수별DP·기존부동소수를120작은무작위표의완전탐색과대조하는6테스트를통과했다. 기존v2의25실행/1,873,216행·594/805상한도동일입력으로재현한다. 아직실제점수표분석전이며50완료검출기/최고52.37%와주1초85%목표는변하지않는다.

W50의4,036설정/129,152예측·독립검산·원본검토·[완료검증](runs/20261020_wave50_retrieved_profiles32/publication_validation.json)을마쳤다. 혼합3그룹F151.56%는기존52.37%보다낮지만denseF155.70%·singleton67/107의회복과sparseF139.05%의손실을함께기록했다.192실행전테스트/640참조순위/256결합배열/2,304직접거리표본과21,504대조배열/8선택을확인했다. 표준24시트6직접·18동일재사용,손익3동일재사용. 고정3초CLIP3 61.49%를주1초51.35%와분리했다. 요약50run/103기본/188조건부,검출기pending없음. 새모델·유료0,원래사람밀도·85%목표유지. 다음은누적설정의정답선택상한으로탐색범위를진단한다. 아래pending기록은당시이력이다.

W47 원래 생산자는종료0·7,807.12초로끝났고기본7단계/추가21단계·원본표본검토·[완료검증](runs/20261020_wave47_anchored_profiles32/publication_validation.json)을마쳤다. warp1/2 F149.04/51.54%,같은2fps대각선50.72%로기존52.37%를넘지못했다. 164실행전테스트·64,512대조배열/24선택·3,072곡선·2,304독립경로표본,표준24시트6직접/18동일재사용·손익3직접과사후1/3초896행을남겼다. 초기CP949관측실패후재시작하지않았고영수증의W41잔여설명문구는실제W42소스/SHA근거와별도정정했다. 요약49run/101기본/176조건부,W50만검토대기,최고F1/별도IoU·85%목표·유료0·원래사람분할은유지한다. 아래실행중기록은당시이력이다.

W50을 `af3d487e`에서 실행했다. [시작](pipeline_receipts/20261020_retrieved_profiles_launch.json)과 [추가 감시](pipeline_receipts/20261020_retrieved_extra_launch.json),[프로토콜 관측 전 생산자 ID](pipeline_receipts/20261020_retrieved_producer_identity.json)를 보존했다. 생산12600/기본감시18272/추가감시27832가 정확한 PID·생성시각·명령으로 살아 있다. W47원래3프로세스/지연실행소스도유지했다. 아직새점수나완료run을추가하지않는다. 실행중예측/곡선/로그는완료자료로커밋하지않는다.

W50 실제어댑터 [검증](diagnostics/20261020_retrieved_loader_v1/README.md)을 소스 `3151041f`에서 통과했다.종료0·19.73초,256결합배열재현오차0·640참조순위/선택·676기존명세·512대조곡선키와원래은행/풀일치다. 새native곡선·F1/IoU·경계는만들지않은연결검증이다. W47원래생산자는당시122/128쿼리,3프로세스를재시작하지않았다.

W50 검색 참조 제한의 실제 벤치 소스를 준비했다.192단위 테스트(추가8개),12새소스 문법,8CLI검사를 통과했다. 4,036설정/129,152예측/3,072곡선과640독립참조순위·2,304직접거리표본 검산을 연결했다. [명세](RETRIEVED_PROFILE_PROTOCOL.md),[mix3/DINO3사전표본계획](RETRIEVED_REVIEW_PLAN.md). 아직새어댑터실제입력검증/전량실행전이며 W47원래생산자는당시120/128쿼리였다. 현재완료48회와최고값은유지한다.

영상 단위 참조 검색의6단위·3문법·CLI검사를 통과하고 소스 `f47609d9`를 공유한 뒤 실제 캐시 연결을 확인했다. [진단](diagnostics/20261020_video_reference_retrieval_v1/README.md)은 32편/17,762프레임의64벡터와640참조 선택을 scalar로 재현했다. 자기 원본·바깥 검증fold 제외,전체입력/라벨SHA불변과 요청1/3/7그룹이 모두 존재함을 확인했다. 13.84초 wrapper종료0이며 새 경계·성능·모델·유료호출0이다. 다음은 동일joint75표현/선택격자에서 참조 풀 제한만 바꾸는 벤치다. W47의원래3프로세스는 유지,당시110/128쿼리였다.

W49 후보 선별6규칙의 동등672설정 비교를 완료했다. 4,036설정/129,152예측,512기존곡선·21,504선별마스크와 독립 제한utility/매칭을 검산했다. 새5조건 F1 51.54/48.42/48.11/51.11/48.89%로 all52.37%를 넘지 못했다. 경계 수를 줄이면 dense·희귀한 실제 전환도 사라졌다. [완료 검증](runs/20261020_wave49_event_candidates32/publication_validation.json)과 [해석](runs/20261020_wave49_event_candidates32/interpretation.md),24표준시트10직접/14동일재사용 및3손익직접검토를 남겼다. ±3초 고정정책896행도 확인했고 재선택·GT변경·새모델·유료호출0이다. 요약48run/99기본/164조건부,W47원래프로세스는 유지한다. 아래 시작/준비 기록은 당시 이력이다.

W49 전체 후보 선별 벤치를 `a6fac30b`에서 시작했다. [생산/기본 검증](pipeline_receipts/20261020_event_profiles_launch.json)과 [추가 검증](pipeline_receipts/20261020_event_extra_launch.json)의 정확한 PID·생성 시각·명령을 확인했다. W47 원래 생산/검증 프로세스도 살아 있으며 재시작하지 않았다. 생산 중인 예측·곡선·로그는 완료 증거로 커밋하지 않는다. 사용자 요청에 따라 검증과 프레임 검토를 끝낸 결과는 Git에 계속 반영한다. 현재 완료47회·최고 F1 52.37%·별도 IoU59.00%를 유지한다.

W49실제 [점수어댑터](diagnostics/20261020_event_archive_loader_v1/README.md)통과.소스9bd0a5d8에서종료0·2.24초,512원본native/후보/중립/보간재생·512은행/128풀일치·192기존연결타임스탬프정확재현을확인했다.원격18경로가앞서sourcepush가거부됐지만전체경로·기존파일충돌·로드된공용코드/라벨겹침0을확인하고미공유준비커밋1개만rebase해공유했다.184단위/480독립규칙대조/9CLI까지확인한준비단계이며전량벤치새성능은아직없다.계산중W47은재시작/소스변경없이유지했다.

W49동등격자 코드를준비했다. [사전규칙](EVENT_PROFILE_PROTOCOL.md),[검토계획](EVENT_REVIEW_PLAN.md),[184검사](pipeline_receipts/20261020_wave49_preparation_validation.json).원래all672설정/동결4정책의676명세를보존하고6규칙별672씩4,036설정·129,152예측을비교한다.새특징/NN계산없이512기존곡선만읽으며스칼라기하검산480합성경우·13소스문법·9CLI 통과.원래후보마스크21504요약과모든출력·선택제한utility/경계매칭을검사하도록연결했다.실제로더192원래프로토타입재현과전량벤치는아직대기다.새규칙F1이나완료run은추가하지않았고W47원래소스와프로세스는유지한다.

후보선별의 [실제연결](diagnostics/20261020_event_candidate_integration_v1/README.md)을소스9d7fe191에서종료0·2.14초로확인했다.181테스트후W42joint75의기존F1설정을고정해32대조배열을정확재현했고,6규칙×32영상192개결과의멤버십·양수utility·간격·상한·범위를검사했다. 경계수all383/peaks353/prom025327/prom050312/episode_peak338/episode_start336개다. 원래후보부분집합일뿐최종타임스탬프부분집합은아니다.질의GT경계/개수미사용·라벨SHA불변·새모델/디코딩/유료0이며,새정확도평가/완료검출run은아니다. W47은원래PID/소스로계속계산한다.

후속선택규칙의181테스트(추가6개)를통과했다. [고정규칙](EVENT_CANDIDATE_KERNEL_PROTOCOL.md):기존양수후보all,국소최대peaks,prominence.025/.05,양수후보열구간의대표/시작을기존DP앞에서비교한다. 평탄한높은반응에서임의중간점·반복점을만들지않고,불규칙시각의plateau는시간중앙을쓴다. 현재실제점수연결/새성능은아직없으며 [32편연결계획](EVENT_INTEGRATION_PROTOCOL.md)을소스공유후수행한다. 초안언어수정전181검사영수증·원본초안과쓰기전명령실패는보존했고,같은수치소스를한국어프로토콜과다시검사한v2를현재준비근거로쓴다. 새모델·유료·영상디코딩0,W47생산과감시소스는바꾸지않았다.

최신 고정 정책의 [±1초/±3초 진단](diagnostics/20261020_selected_tolerances_v1/report.md)을 소스3d98a184에서 종료0·2.58초로 마쳤다.175테스트(추가3개/900소형 그래프),18정책×32영상×두허용오차1,152독립매칭·±1초576행 재현·144집계다. 예측·라벨·설정 선택은 그대로이며±3초 최고60.47%(중심 결합),joint75 60.10%다. 사람 밀도 세 층과FP/분·영상 평균F1도 함께 남겼다. 사후18개수상한은 별도 항등식/정수 반올림으로 검산했다. 중심 결합83.99%,참조1/3/7개78.20/79.75/81.39%는 실제 성능이 아니라 영상별 개수 고정 시의 낙관 상한이다. 위치와 개수를 함께 개선해야 한다는 근거이며85%목표나원래정답을바꾸지않는다. 새검출기run·모델·유료0,완료47회와W47원래실행은그대로유지한다.

W48완료:4,036설정/129,152예측,새집계F147.39~49.94%로기존52.37%미달.참조1개TP+33/FP+188·1회hit56→68/107,참조3개TP+17/FP+139·1회hit61/107이다.기본F150.67%·별도IoU58.90%,별도IoU정책자체F144.93%다. [해석](runs/20261020_wave48_paired_profiles32/interpretation.md),[완료검증](runs/20261020_wave48_paired_profiles32/publication_validation.json),[손익표본](runs/20261020_wave48_paired_profiles32/recall_tradeoff_cases/review.md).172테스트·448선택경계/384utility/3,072곡선/660,312보간/2,304거리·집계표본검사,21,504기존예측·지표/5,376학습/8선택정확재현과32,288순위/56선택/14집계통과.원래재현검사기의24상수메타데이터오류를보존하고v2에서8개로정정했다.생산은재시작하지않았다.

표준24시트중12직접·12동일검증재사용,손익3직접검토.실제조작디테일과같은행동내부반복·경계경쟁·.125초지연손실을구분해남겼다.생산/두감시모두종료0성공근거를확인했고,원격4개문서만앞선push거부는겹침/충돌0확인뒤미공유수정커밋1개만rebase해반영했다.요약47완료/97기본/152조건부행,W47시간정렬만pending으로유지한다.사람451구간·419경계·±1초·유료0,최고F152.37%·별도IoU59.00%·85%미달을그대로둔다.아래는당시기록이다.

W48을c5818d2b에서실행했다.생산5440·기본감시22516·추가감시23516의생성시각·전체명령·실제실행을확인했다.기존W47생산23776·감시28000·추가14244도그대로살아있으며모든생산/감시의의존소스와32라벨SHA가불변이다. [초기검사](pipeline_receipts/20261020_paired_initial_pipeline.json),[시작영수증](pipeline_receipts/20261020_paired_profiles_launch.json),[추가감시](pipeline_receipts/20261020_paired_extra_launch.json),[실행확인](pipeline_receipts/20261020_paired_startup_validation.json).W48초기512은행·128참조풀·6,807후보·256결합배열검사통과.이시점W47 10/128·W48 16/128진행,완료46회/95기본/140조건부행은그대로이며두실행은pending이다.4,036설정/129,152예측/3,072곡선씩비교하고새인코더·헤드·유료0을유지한다.

W48 [실제 로더](diagnostics/20261020_paired_loader_v1/README.md)통과:소스fdf8a621·종료0·9.74초,320결합배열별칭과512기존곡선정확일치,첫held-out영상864native/147후보의5집계계산·보간확인,독립15표본오차2.78e-16미만.현재전체검출기실행/성능은아직없으며 [표본계획](PAIRED_REVIEW_PLAN.md)을먼저정했다.paired3과groupmean을점수와무관하게검토하고기존대조의21,504예측을전량재생할예정이다.W47생산과두감시의소스는그대로유지한다.

W48의집계변경만비교하는전량코드를준비했다. [사전규칙](PAIRED_PROFILE_PROTOCOL.md),[172검사](pipeline_receipts/20261020_wave48_preparation_validation.json).기존joint75+5짝/그룹집계,동일672격자씩4,036설정/129,152저장예측을계획한다.676기존명세일치·전체172테스트·새8소스문법검사를통과했고실제로더검증을다음으로둔다.새4fps모든곡선보간·held-out2,304native표본집계·21,504기존예측/5,376학습/8선택정확재생검사도연결했다.이단계는아직실행완료/F1이아니며W47의원래소스를바꾸지않았다.

후속참조집계를소스49b17846에서표본검증했다. [방법](PAIRED_REFERENCE_KERNEL_PROTOCOL.md),[입력검증](diagnostics/20261020_paired_reference_integration_v1/README.md).5합성검사후고정첫held-out질의26참조전량·두window·두배경·세시각에서joint75거리와60개새집계값을독립스칼라계산했다.최대거리2.36e-14·집계8.89e-16·기존전역점수7.78e-16미만,종료0·10.22초.참조공동거리에따른1/3/7개선택과원본그룹평균/중앙값을준비한단계이며전량벤치/새성능은아니다.기존before/after의상위참조투표·은행수균형과의차이와한계도명시했다.W47원래프로세스와실행소스는그대로유지했다.

W47 추가 분석·검토 큐를 소스42000596에서PID14244로연결했다. 원래생산23776·감시28000을유지하고세프로세스의정확한생성시각·명령·실행과소스해시불변을확인했다.128질의중2개완료·세번째영상정렬곡선계산중이며새성능은아직없다. [사전 검토 계획](ANCHORED_REVIEW_PLAN.md):같은2fps대각선대조를포함한다섯쌍비교,두정렬조건을점수와관계없이모두원본프레임검토한다.기본감시종료0·검증성공후에만추가검사를진행하며자동재시작·Git쓰기·사람검수표시는없다. [추가 시작 기록](pipeline_receipts/20261020_anchored_extra_launch.json),[실행 검증](pipeline_receipts/20261020_anchored_extra_startup_validation.json).CLI/문법검사만통과한단계이며추가파이프라인전체완료검증은아직아니다.

W47을 소스1d6d6d2b에서 시작했다. 생산23776/감시28000의 실제 명령·생성 시각과 현재 실행을 확인했다. 초기512은행 재구성·128참조 풀의외부fold/원본그룹 제외·6,807검증 후보·256결합 배열·32라벨 SHA 통과.4,036설정/129,152예측/3,072곡선 예정이며 완료 성능은 아직 없다. [시작 기록](pipeline_receipts/20261020_anchored_profiles_launch.json),[초기 검증](pipeline_receipts/20261020_anchored_initial_pipeline.json). launch 보조 코드의CP949 읽기 오류는 프로세스 시작 후 기록 단계에서 발생했고,같은 원래PID를 확인해 재시작 없이 복구했다. 완료46회/95기본/140조건부 행을 유지하며 W47은pending으로 요약한다. 유료0·사람451구간/419경계 유지.

W47 실제 입력 연결도 통과했다. 소스f019adf9,종료0·13.67초,64결합 배열 정확 일치·첫 held-out 영상26참조/12조건/세 시각의 독립 전체 경로 검산을 마쳤다. 거리 최대 오차1.43e-14 미만,대각선 기존 점수 오차6.67e-16 미만이다. 실제 한 참조 쌍의81,216거리 계산만 측정했고 전체 시간이나 새 F1로 표시하지 않는다. [연결 검사](diagnostics/20261020_anchored_integration_v1/README.md). 다음은 전체32편4,036설정 실행이며 검수451구간·419경계와 유료0을 유지한다.

W47은 실제 속도 차이를 허용하는 중심 고정17lag 정렬을 기존 joint75와 연결한다.2fps 질의 대각선 대조와band1/2를 같은 커널로 비교하고 참조4fps·512은행·128그룹 제외·검수 라벨을 유지한다.164테스트 통과. [사전 규칙](ANCHORED_PROFILE_PROTOCOL.md),[단위 검사](pipeline_receipts/20261020_wave47_preparation_validation.json). 공용 인덱스는 이번 선점 성공 후 본인 W46 완료 메모만 추가했고 원래 거부 영수증·W46 완료 검증 해시는 보존했다. 아래는 당시 기록이다.

W46 완료:4,036설정/129,152예측,중심F150.84%·별도 IoU59.00%,큰 변화49.69%·57.01%,주변 대비47.08%·55.63%.경계 F1 최고52.37%는 유지하고 별도 IoU 관찰 최고는59.00%로+0.33%p다. 그 정책의 경계 F1은44.62%이며 최고F1과 다른 선택이다. [해석](runs/20261020_wave46_regional_joint32/interpretation.md),[완료 검증](runs/20261020_wave46_regional_joint32/publication_validation.json),[손익3시트](runs/20261020_wave46_regional_joint32/recall_tradeoff_cases/review.md). 중심은 기존 joint75보다TP17개·FP74개 증가,촘촘 recall45.63→48.75%,1회 hit56→64/107이다. 중심 단독과 비교하면TP3개 증가·FP51개 감소했다.

154사전 테스트,448선택 정책·영상 경계 행/384utility/256결합 배열/3,072곡선/660,312보간/2,304native 거리 표본 검증. 기존64,512예측·지표/16,128학습 집계/24선택과32,288순위/56선택/14집계를 확인했다. 표준16시트 중 새3개·동일 이미지13개,손익3시트 직접 확인.46완료 실행/95기본 정책 행/140조건부 행,pending0으로 요약을 갱신하고59.00% IoU 정책의 자체 F144.62%도 함께 표시했다. 공용 index 선점은 S15P31E109-102가 점유해 거부돼 직접 수정하지 않았고 [미반영 영수증](pipeline_receipts/20261020_wave46_index_deferred.json)을 남겼다. 원격915e1be1의597경로는 입력/소스와 겹침0·충돌0 확인 후 반영했고32라벨 SHA·검증 소스 해시를 다시 확인했다. 원래451구간·419경계 보존,새 인코더·헤드·유료 호출0이다. 다음은 중심 고정 시간 정렬의 실제 은행 연결이며 아래는 당시 진행 기록이다.

W46 실행을 유지하며 후속 거리 후보의 수학·합성 실행성을 확인했다. [중심 고정 국소 시간 정렬](diagnostics/20261020_anchored_kernel_synthetic_v1/README.md)은 기존 전체 영상 DTW 전이와 달리17lag의 가운데를 반드시 같은 가운데와 맞춘다.160단위 검사와65,536합성 쌍×band0/1/2×3회 출력 일치·중심 비용 하한·폭 확대 비용 단조성 확인. band0 L2 오차1.07e-14 미만,중앙 시간0.1087/0.2446/0.3532초다. 실제 영상 특징·라벨·점수는 쓰지 않았으며 새 검출기 완료/F1이 아니다. W46의 소스·입력·점수는 그대로고 원래 생산 프로세스가98/128질의까지 진행함을 확인했다.

W46을 커밋d0cb6c4b에서 시작했다. 생산 PID29812/감시 PID15280의 생성 시각·명령과 초기512은행/128그룹 제외/6,807검증 후보·256결합 배열을 확인했다. [시작 기록](pipeline_receipts/20261020_regional_joint_launch.json),[초기 검사](pipeline_receipts/20261020_regional_joint_initial_pipeline.json).154테스트,실제384원시/256결합 배열·1536기존 곡선 대조 후 시작했으며 내용 비중0.75는 이전 W42에서 고정했다.4,036설정/129,152예측/3,072곡선의 비교가 진행 중이다. 새 인코더·헤드 학습·유료 호출0이며46회 완료나 새 점수는 아직 없다.


W46 실제 로더 검증 통과:384원시 프로파일 배열 직접 일치,256결합 배열 독립 재구성 오차0,총640보관 배열 확인,기존 W42의1536 native/후보 곡선 정확 일치. [검사 기록](diagnostics/20261020_regional_joint_loader_v1/README.md). source59933132,검사11.55초·종료0이며 참조 은행512개·참조 풀128개를 유지했다.154테스트와 실제 입력 연결을 확인한 단계이며 새 영상 점수·예측·모델·유료 호출0이다. W46 완료 성능은 아직 없다.

W46 구현 준비:기존 W42 joint75의 내용 비중0.75를 고정하고 전체 활동과 세 지역 내용을 최근접 사례 선택 전에 결합한다. 단일 입력2개와136차원 결합4개,동일672설정씩4,036설정/129,152예측 계획이다. [사전 규칙](REGIONAL_JOINT_PROTOCOL.md).154테스트가 통과했고 기존 W42 세 대조와2020설정 ID/명세가 같다. 실제 로더640배열/1536기존 곡선 검증 뒤 실행하며,현재 W46 새 성능은 없다.

W45 완료:4,036설정/129,152예측,중심F147.61%·별도 IoU55.36%,큰 변화F148.33%·55.27%,주변 대비F145.80%·54.41%로 최고치를 넘지 못했다. 전체16영역 대비 TP/FP 변화0/+20,+8/+31,+5/+74다. 촘촘 recall과1회 문자열 hit는 조금 늘었지만 전체 F1은 낮아졌다. 기본 선택은 기존 활동F149.70%/별도 IoU57.46%다. [해석](runs/20261020_wave45_local_profiles32/interpretation.md),[완료 검증](runs/20261020_wave45_local_profiles32/publication_validation.json),[손익3시트](runs/20261020_wave45_local_profiles32/recall_tradeoff_cases/review.md).

151테스트,448선택 경계 행/384utility/3,072곡선/660,312보간/2,304native 거리 표본 검증. 기존64,512예측·지표/16,128학습 집계/24선택 재현과32,288순위/56선택/14집계를 확인했다. 표준16시트 중 새1개·동일 이미지15개,손익3시트 직접 확인. 첫 검사기의3360상수 실패와 원래 감시의 의도 종료15는 남기고 생산 재시작 없이 v2가 종료0 검증을 마쳤다.45완료 실행/93기본 정책 행/128조건부 행,pending0으로 요약 갱신. 새 인코더·학습 헤드·유료 호출0,원래451구간·419경계 유지. 지역 단독 대체는 보류하고 전체 활동과 사례 선택 전 결합을 다음으로 둔다. 아래는 당시 진행 기록이다.

W45 생산 PID33044는 원래 생성 시각/명령 그대로46/128질의까지 진행했다. v2 초기512은행/128그룹 제외/6,807검증 후보 및4032＋동결4격자 검사가 통과했고151테스트도 통과했다. 수정 감시 PID29848이 같은 생산 PID를 기다린다. [v2 초기 검사](pipeline_receipts/20261020_local_profiles_initial_v2_pipeline.json),[수정 감시 시작](pipeline_receipts/20261020_local_profiles_repair_launch.json). 첫 검증 실패와 종료15의 원래 감시는 그대로 보존했다. 새 모델·유료 호출0,실제 생산 재시작0,W45 완료/성능은 아직 없다.


W45의 첫 초기 검증이4032개 실제 격자와 남아 있던3360개 고정 상수 때문에 실패했다. 첫 검증기·로그·상태를 보존하고 감시 프로세스만 의도 종료했으며 실제 생산 PID33044는 유지했다. [실패 보존 기록](pipeline_receipts/20261020_local_profiles_verifier_v1_failure_preservation.json). 별도 v2 검사 함수와 repair 감시 소스를 준비했고5/6표현·격자 누락 회귀 검사를 추가했다. 수치 예측이나 설정을 바꿔 유리한 결과를 고르는 수정이 아니다. W45 완료/성능은 아직 미확인이다.

W45 로더 통합 대조 통과:실제 여섯 표현의384프로파일 배열과1536기존 native/후보 곡선이 직접 원본과 정확히 같다. 지역 캐시의 fixed4 프로파일64배열도 유지했다. [검사 기록](diagnostics/20261020_local_profile_loader_v1/README.md). source591f6b55,검사6.91초·종료0,새 점수/예측/모델/유료 호출0이다.150테스트와 함께 실제 입력 연결을 확인한 단계이며 새 지역 검출 성능은 아직 없다.

후속 W45는 검증된 지역 캐시의 중심4·큰 변화4·양수 중심/주변 대비를 실제 경계 벤치에 연결한다. 기존 세 대조와 같은68차원/672설정씩,동결4조건을 더한4,036설정·129,152예측·3,072곡선 계획이다. [실행 전 규칙](LOCAL_PROFILE_PROTOCOL.md). 새 로더의384입력 배열/1536기존 곡선 직접 대조를 먼저 하고,기본 정책과 center4를 시각 검토 대상으로 고정한다. 새 모델·헤드·유료 호출 없이 기존 사람 디테일을 유지한다. W45는 아직 미실행이다.

W44 완료:3,364설정/107,648예측,전체 화면 fixed F149.18%·별도 IoU56.74%,assignment F148.48%·별도 IoU56.59%로 최고치를 넘지 못했다. 기본 F149.02%/별도 IoU57.46%다. 크롭 assignment보다TP13개·FP17개 감소,촘촘 recall50.63→48.13%,1회 문자열 recall63.55→57.94%. 같은 위치 비용은F1+0.54%p이므로 입력 전체화의 효과가 모든 조건에서 같지는 않다. [해석](runs/20261020_wave44_view_profiles32/interpretation.md),[완료 검증](runs/20261020_wave44_view_profiles32/publication_validation.json),[직접 확인한 손익3시트](runs/20261020_wave44_view_profiles32/recall_tradeoff_cases/review.md).

148테스트,384선택 경계 행/320utility/2,560곡선/550,260보간/1,920native 거리 표본 검증. 기존64,512예측·지표/16,128학습 집계/24선택 정확 재현과26,912순위/48선택/12집계를 확인했다. 표준16시트 중 새3개·기존 같은 이미지13개,별도 손익3시트를 확인했다. 사람 검수·전체 재생이 아니다.44완료 실행/91기본 정책 행/116조건부 행과 pending0으로 요약을 갱신했고 상위17,778이미지 forward도 요약에 따로 연결했다. 원래 사람451구간·419경계 보존,이 수치 단계의 새 인코더·학습 헤드·유료 호출0. 전체 화면 대체는 보류하고 검증된 지역 집계의 실제 검출 비교를 다음으로 둔다. 아래는 실행 중 남긴 당시 기록이다.

W44 실제 실행을 커밋 `63deac8f`에서 시작했다. 생산 PID31548/감시 PID31916의 생성 시각·명령과 초기512은행/128그룹 제외/6,807검증 후보를 확인했고148테스트가 통과했다. [불변 시작 기록](pipeline_receipts/20261020_view_profiles_launch.json),[초기 입력 검증](pipeline_receipts/20261020_view_profiles_initial_validation.json). 다섯68차원 표현을 동일672설정씩 비교하고 동결4정책을 더한3,364설정이며107,648예측/2,560곡선이 예상된다. 새 인코더·학습 헤드·유료 호출0,상위 원시 이미지 forward는 별도 기록이다. 실행 중 소스/캐시를 변경하지 않고 완료 예측·독립 검증·원본 표본 검토를 기다린다. 새 점수나44회 완료는 아직 없다.

전체 화면 내용 프로파일 파생102.15초·독립 검사62.07초가 모두 종료0으로 끝났고 대기 작업도 종료했다.32편·17,762원본/35,524보간 시점,128비용 배열·70,280최적 대응·192프로파일 검증 통과. 원시 비용 최대 오차6.67e-16 미만,정규화/프로파일 오차0이다. [특징 완료 안내](feature_sets/20261020_letterbox_content_profiles_v1/README.md),[공유 전 검증](feature_sets/20261020_letterbox_content_profiles_v1/publication_validation.json). 사전에 고정한 W43의4장면에서 원본 시트 검토 해시를 재사용하고 새 과학 그래프를 직접 확인했다. 전체 화면은 조리대 닦기의 모든 시각 비용을 낮추지 않았고 실제 재료 추가 신호도 약하게 만들었다. 별도 정규화·프로파일 점수 후의 검출 성능은 아직 알 수 없어 W44로 비교한다. 이 단계의 새 인코더·디코딩·광류·유료 호출0이며 상위 원시17,778이미지 forward 사용량은 별도 연결했다. 새 완료 검출기 수는43으로 유지한다.

전체 화면 추출이75.64분에 종료0으로 끝났고32편 독립 검사도 종료0이다. 새17,762개＋기존 크롭 대조16개로 실제17,778이미지/1,125배치 forward,디코딩17,762프레임·유료 API0이다. [전체 캐시 안내](feature_sets/20261020_dino_letterbox_2fps_attempt2/README.md),[공유 전 검증](feature_sets/20261020_dino_letterbox_2fps_attempt2/publication_validation.json),[완료 기록](pipeline_receipts/20261020_letterbox_raw_completion.json). 원래 두 프로세스 종료와32개 사람 라벨 SHA·419경계 유지도 확인했다. 시각 확인은 기존 첫3개 전처리 표본 재사용이며 전체 행동 가시성·사람 검수·새 검출 성능은 아니다. 후속 내용 파생/독립 검사는 대기 작업에서 진행 중이고,W44는 아직 미실행이다.

28편 원시 캐시 부분 검사를 완료했다. 저장 특징 전체의 시각·정규화·해시와 각 영상 첫 표본의 독립 픽셀 변환·지역/전체 pooling을 확인했다. 최대 픽셀 오차2.10e-7,저장 타일 오차1.22e-4,전체 pooling 오차8.98e-8 미만이다. [28편 불변 검사 기록](pipeline_receipts/20261020_dino_letterbox_checkpoint_28.json). 검사는 종료0이며 원래 추출·감시 프로세스가 살아 있음을 재확인했다.32편 완료·새 경계 정확도·85% 달성으로 계산하지 않는다.

내용 파생 대기 작업을 소스 선공유 커밋 `811ebf23`에서 시작했다. PID33344/생성 시각/명령을 확인했으며 원래 감시 PID17644의 종료를 기다리는 상태다. 원시32편 검사 성공 후에만 특징 종료 검증→내용 프로파일192개 파생→독립 검사를 진행한다. [불변 시작 기록](pipeline_receipts/20261020_letterbox_content_queue_launch.json). 이 작업은 자동 Git 쓰기·검출기 벤치·새 인코더 호출을 하지 않으며 자동 검사 뒤에도 파생 특징 검토가 남는다. 완료 전 상태·로그는 계속 변하므로 시작 기록만 먼저 공유한다.

전체 캐시의 종료·공유 검증기 `finalize_letterbox_cache.py`를 준비했다. 원래 추출·감시 프로세스의 PID/생성 시각/명령을 대조하고,두 프로세스 종료·추출 종료0·감시 성공 상태·32편 독립 검사·실제17,778이미지 사용량·입출력 SHA·기존3개 전처리 표본 확인이 모두 갖춰진 뒤에만 특징 공유 검증을 쓴다. 실행 중 `--check-only`에서는 원래 두 프로세스가 살아 있음을 확인했고,부분 캐시를 완료로 처리하지 않는다. 이 준비는 새 검출기 실행이나 성능 향상이 아니다. 기존 motion_tile_features.py의 가중치는 동일 DINO 타일의 시간 변화에서 나오므로 광류 격자와의 혼용은 없음을 소스로 확인했다.

[최신 고정 예측의 이동 상한 진단](diagnostics/20261020_frozen_relocation_bound_v1/report.md)을 완료했다. W42는 경계를 최대2초 이동해도 낙관적 F1상한60.10%(최대241TP,목표341TP),9초 이동에서도67.83%다. 고정 개수의 무제한 이동 상한은 듬성78.82%·촘촘79.10%로 전체 상한85.29%에 가려지는 차이가 있다. 기존 두 시트의 검토·해시를 재사용해 계란19정답/2예측과 큰 조리 구간의13예측/5정답 사례를 함께 기록했다. 현재 고정 정책의 보정 제약에 대한 결론이며 모든 방법의 불가능성이나 사람 디테일의 문제라는 뜻은 아니다.

148구현 테스트 및 두 정책×32편×6반경의384독립 매칭 대조 통과. 새 모델·디코딩·유료 호출0,새 검출기 완료 수 증가 없음. 국소 시각 보정은 보조로 남기고 경계 선택·동작 누락·개수 배분을 우선한다. 동시에20편 원시 캐시 부분 검사도 통과했다. 원래 전체 화면 DINO 추출·감시 프로세스는 재시작 없이 진행 중이며 W44는 아직 미실행이다.

[같은 입력 통합 대조](diagnostics/20261020_view_alias_replay_v1/report.md) 완료:128입력 배열,1,024곡선의1,136,768native/220,104후보 위치,기존 선택 경계128배열 정확 재현. 최대 곡선 오차0,검사185.73초,종료0. 새 검출기·학습 선택·F1 평가가 아니며 새 모델 forward0이다. 실제 전체 화면 데이터의 성능을 주장하지 않는다.12편 부분 캐시 검사도 통과했고 원래 인코더 추출 프로세스는 진행 중이다. 새 W44와 전체 캐시는 아직 미완료다.

[W44 계획·구현](VIEW_PROFILE_PROTOCOL.md)을 사전 공유했다. 다섯68차원 표현을 동일672설정씩 비교하고 동결4조건을 추가하는3,364설정이다.146테스트 통과,기존 세 대조 격자와 동결 정책2,020설정의 명세가 정확히 같다. 파생192프로파일과 전체32편 검증을 마친 뒤 실행하며,W44는 아직 미실행이다. 인코더 추출 프로세스와 감시 프로세스는 원래 PID에서 계속 진행한다.

5편 부분 캐시 검사 통과. [처음 세 전처리 표본](diagnostics/20261020_letterbox_first_three_v1/review.md)에서 가로 파일 안의 검은 옆 띠가 확인돼,명목 면적 감소가 곧 행동 장면 손실은 아니라는 근거를 얻었다. 전체 화면이 팬을 더 작게 만들기도 한다. 현재 고정 추출을 바꾸지 않고 후속 크롭/전체 화면 대조를 유지한다. 새 경계 점수·85% 달성 주장은 없다.

전체 프레임을 종횡비 그대로224에 letterbox하는 CPU 동결 DINO 추출을 시작했다. 최초 시도는 processor의 JSON 리스트와 런타임 튜플을 잘못 구분해0forward·0decode에서 실패했고 원본을 보존했다.143테스트 후 별도 `20261020_dino_letterbox_2fps_attempt2`에서 --retry-of로 참조한다. 같은 가중치·같은2fps 시각,유료 API0·헤드 학습0이다. 이번에는 실제 동결 모델 이미지 forward가 발생한다.

기존 크롭16프레임 특징 오차0 재현,첫 영상432프레임 캐시 부분 검사 통과. 실제 pixel 정규화 최대 오차2.05e-7 미만,표본 지역 pooling 오차5.78e-5 미만. [첫 입력 시각 관찰](diagnostics/20261020_letterbox_first_sample_attempt2/review.md)은 손·팬 손잡이 보존과 팬 크기 감소를 함께 기록했다. [실행 기록](pipeline_receipts/20261020_dino_letterbox_attempt2_launch.json),[최초 실패](feature_sets/20261020_dino_letterbox_2fps_v1/README.md). 추출 프로세스를 재시작하지 않고 계속 진행한다. 전체 캐시와 후속 경계 비교는 미완료이며 기존43회 최고치와85% 미달 상태를 유지한다.

## 이전 완료 작업

[지역 공간 집계 캐시](feature_sets/20261020_local_tile_profiles_v1/README.md)를 완료했다.32편·17,762원본2fps 시점·35,524보간4fps 시점,256프로파일과1,124,480유효 지역 비용을 독립 재구성했다. 지역 비용 최대 오차4.89e-15 미만,정규화·프로파일 오차0,기존 fixed4의96배열 정확 일치. 모든 표현 쌍은32편에서 정규화 후에도 다르다.137테스트 통과. 새 모델·디코딩·flow·헤드·유료 호출0. 기존4시트의 해시를 검증해 재사용하고 과학 그래프를 확인했다. 사람 검수·전체 재생·새 검출기 결과는 아니다.

기존 DINO의224중심 크롭이 원본의 명목43.1%만 남긴다는 [입력 기하학 제한](diagnostics/20261020_dino_crop_geometry_v1/review.md)을 확인했다. 이것을 특정 누락 원인으로 단정하지 않는다. 지역 대비는 주변 움직임과 실제 재료 추가를 모두 약하게 만들 수 있었다. 다음은 공간 집계만 반복하기보다 같은 승인 동결 모델의 전체 화면 보존 전처리를 먼저 비교한다. 최고 성능과43회 완료 수는 유지하며85% 미달이다.

후단 평균/최댓값/최솟값 결합의 조건부 F148.37/50.44/49.23%,별도 IoU57.97/57.63/55.57%로 새 최고치가 아니다. 최댓값 either는 내용 단독보다8TP·38FP를 줄였고 촘촘·희귀 recall을 일부 잃었다. 팬 옆 조리대 닦기 움직임을 경계로 잡은 사례도 확인했다. [해석 및 다음 질문](runs/20261020_wave43_late_profiles32/interpretation.md),[표본 손익](runs/20261020_wave43_late_profiles32/recall_tradeoff_cases/review.md),[완료 검증](runs/20261020_wave43_late_profiles32/publication_validation.json).

3,364설정/107,648예측/384경계 행/320utility/2,560곡선/1,705,152native 결합 위치/550,260보간을 확인했다. 끝점43,008배열·지표와10,752학습 집계가 정확히 같다.132테스트 통과,표준 새5시트·동일11재사용·별도 손익3시트 검토. 뷰어 JSON 영수증 누락은 기존 통과 로그에서 복원하고 실패한 게시 준비 시도도 보존했다. 새 모델·학습 헤드·유료 호출0,사람 디테일 유지.43실행/89기본행/106조건부행으로 갱신했다. 독립 최종 평가가 아니며85% 미달이다. 다음에는 혼합 비중 반복보다 팬 내부의 지역 변화와 영상별 경계 생성·정밀 위치를 다룬다.

## Historical W43 startup

W43 후단 평균·최댓값·최솟값 결합 비교를 사전 커밋·푸시 후 시작했다. 같은3,364설정/107,648예측 예정,132테스트 통과,초기512은행·128참조 풀·6,807검증 후보 확인. [시작 기록](pipeline_receipts/20261020_late_profiles_launch.json). 새 모델·헤드·유료 호출0,원래 사람 분할 유지,아직 완료 점수 아님.

추가 [고정 개수 진단](COUNT_CEILING_W42.md):W42 joint75는 위치를 자유 이동해도 완화 F1상한85.29%,내용 단독은82.11%다. 이는 해당32영상별 예측 개수에만 적용되는 사후 상한이며 검출 성능·전체 방법의 상한이 아니다. 계란 영상은19정답에2예측으로 최소17누락이 남아,위치 정밀화와 영상별 개수 조절을 함께 다룰 근거가 생겼다.

## W42 완료

활동·내용 최근접 거리 결합3,364설정/107,648예측을 완료했다. joint75 조건부 F152.37%는 직전 최고보다2.19%p 높지만,내용 단독보다26TP를 잃고122FP를 줄인 precision 중심 개선이다. 촘촘·희귀 recall 손실을 [원본 표본](runs/20261020_wave42_joint_profiles32/recall_tradeoff_cases/review.md)에 남겼다. 별도 IoU 목표 정책58.67%와 같은 설정의 성능처럼 묶지 않는다. 기본 전체 선택은F150.30%/별도 IoU58.28%다.

384선택 경계 행/320utility 최적해/192결합 배열/2,560곡선/1,920거리 표본 및 저장 순위26,912행을 확인했다. W41끝점43,008배열·지표와10,752학습 집계 정확 일치,128테스트 통과. 표준 새7시트·동일9재사용과 별도 손익3시트를 검토했다. 새 사람 검수·전체 재생은 아니다. [해석](runs/20261020_wave42_joint_profiles32/interpretation.md),[완료 검증](runs/20261020_wave42_joint_profiles32/publication_validation.json). 새 모델·학습 헤드·유료 호출0,원래451구간/419경계 유지.42실행/87기본행/96조건부행으로 집계했다. 현재 자료는 개발 탐색에 노출됐으며 두85% 목표는 미달이다. 다음 질문은 내용 단독의 경계 회복을 유지하면서 추가 경계를 줄이는 결합·위치 정밀화다.

## Historical W42 startup

W42 started3,364 predeclared settings/expected107,648 saved conditions. Three136-dimensional joint metrics weight content squared distance0.25/0.5/0.75 before nearest-example choice;two68-dimensional endpoint controls reuse1,024 committed W41 curves. Initial192 coordinate arrays rebuilt with0 error;512 banks/128 exclusions verified;128 tests exit0. Producer PID11532/supervisor PID32160 verified live in [startup receipt](pipeline_receipts/20261020_joint_profiles_launch.json). No completed score claim;new model/head/paid calls0. Endpoint43,008 arrays+metrics/10,752 training aggregates will be compared with W41;human density and best F150.18%/separate IoU58.39% unchanged.

## W41 completed

W41 completed2,692 configurations/86,144 saved conditions. Legacy/fixed/assignment/nearest F149.70/48.64/49.68/48.63%;separate IoU57.01/57.26/54.44/55.31%. Assignment recovered29TP with88 moreFP;dense F149.66->53.64% andR45.00->50.63%,sparse/middle F1 lost;singletonR52.34->63.55%. Best overall F150.18%/separate IoU58.39% unchanged. Main F1 is exact old W35 main32-array replay. All512 banks/128 reference exclusions/86,144 output constraints/320 boundary rows/256 utility optima/2,048 curves/1,536 direct distance samples checked;21,504 legacy arrays/128 old controls+metrics/32 training aggregates exact. Stored ranking/summary audit checked21,536 rows/40 choices/10 aggregates. Main+a16 sheets:2 new/14 identical reuses reviewed.124 tests;no new model/head/paid calls. [Interpretation](runs/20261020_wave41_content_profiles32/interpretation.md),[publication checks](runs/20261020_wave41_content_profiles32/publication_validation.json). Human density unchanged;development-exposed. Next compare joint activity/content motifs or fixed mixtures to keep recovered boundaries while reducing extra cuts;no supervised head authorized or executed.

## Historical W41 startup

Started W41 predeclared2,692-setting content/activity motif comparison,expected86,144 held-out arrays/2,048 saved score curves. Same672 grid per legacy4/fixed4/assignment4/nearest4;all68-dimensional. Initial512 exemplar banks/128 group-excluded reference pools/6,807 validation candidates and cache hashes checked;124 tests. Producer PID26224/supervisor PID4244 verified live in [startup receipt](pipeline_receipts/20261020_content_profiles_launch.json). No completed score claim;new model/head/paid calls0;old best F150.18%/separate IoU58.39% unchanged.

## Prior tile-content preparation

Prepared [three same-position/bijective/nearest DINO content representations](feature_sets/20261020_tile_content_profiles_v1/README.md) from existing32-video spatial cache.17,762 native2fps samples/35,524 interpolated4fps samples;all128 raw comparison arrays rebuilt,70,280 complete assignments independently certified by absence of negative alternating cycles,192 normalized lag arrays reconstructed. Raw maxerror8.89e-16;normalization/profileerror0. Full equivalence check found6,670 nonidentity assignments (~9.5%);all32 videos' profiles differ. Four previous agent-reviewed frame sheets reused by hash for fixed-case feature curves;no new human review or full playback.122 tests;no new model/decoder/flow/head/paid calls. Feature preparation is not a completed W41 experiment;best F150.18% and separate IoU58.39% unchanged. Next:compare these68-dimensional motifs with frozen activity/semantic controls under group exclusion,keeping all451 human segments/419 boundaries.

## W40 completed

W40 completed100 configurations/3,200 saved predictions/6,144 RLE state paths. Generic22 F131.00% versus training-label24.20%;separate IoU43.78/42.72%. Actual labels lost12TP and added141FP;all density-slice F1 declined. Main F150.18% is exact old W35/h32-array replay;best separate IoU58.39% unchanged.128 eligible vocabularies/3,200 outputs/6,144 path constraints/128 selected independent segmental optima (maxgap1.43e-13)/192 boundary rows/128 old arrays+metrics/32 training aggregates passed;1,536 W14 arrays exactly reproduced. Main+t7 new sheets/9 hash-identical reuses reviewed;4 false-positive state-switch traces saved.117 tests;no new inference in evaluator/head training/paid calls;prior606 text forwards recorded separately. [Interpretation](runs/20261020_wave40_label_text_states32/interpretation.md),[publication checks](runs/20261020_wave40_label_text_states32/publication_validation.json). Human detail unchanged;development-exposed;search remains active.

## Historical W40 startup

Started W40 with100 predeclared configurations,128 outer-fold/query evaluations per configuration,expected3,200 held-out prediction arrays/6,144 RLE paths. Independent initial audit passed128 group-excluded vocabulary pools/32 image+HSV cache pairs;117 tests. Producer PID28588 and supervisor PID8208 verified live with command/create-time receipts. [Startup](pipeline_receipts/20261020_label_text_states_launch.json). No completed score claim;paid calls0 and no new model forwards in evaluator;earlier606 text forwards retained separately. Main old policies and both vocabulary-restricted selections will be evaluated separately.

## Prior verified text-feature preparation

Prepared [180 actual-label/22 generic fixed CLIP text prototypes](feature_sets/20261020_training_label_clip_text_v1/README.md) for the next semantic-state comparison.606 text forwards/38 batches with the previously approved pinned encoder;no new image inference,head training or paid calls.128 eligible query vocabularies independently rebuilt with outer-validation and query-source-group exclusion (99~167 labels),all606 vector aggregations checked (max9.23e-8),generic22 reproduction max3.17e-8,tokens exact,32 input image-cache hashes and model weight SHA checked.114 tests. [Predeclared100-setting comparison](LABEL_TEXT_STATE_PROTOCOL.md) is not yet executed;feature-cache completion is not W40 completion. Next implementation must use the original generic22 feature cache for exact W14 prediction controls. Human451 segments/419 boundaries and best F150.18%/separate IoU58.39% unchanged.

## W39 completed

W39 same4-channel68-dimensional profile comparison completed2,020 settings/64,640 saved conditions. F149.70% legacy,44.42% centered,44.00% unit-centered;separate IoU57.01/54.90/55.74%. No new best:overall observed F150.18%/separate IoU58.39% remain. Centering increased FP by99 with unchanged TP;unit-centering gained11TP and147FP.128 full transform arrays/1,536 interpolated curves/1,152 direct native distance samples/64,640 output constraints/256 boundary rows/192 utility optima/128 inherited arrays+metrics/32 training aggregates passed;all21,504 legacy arrays exact. Main+c16 sheets:1 newly inspected/15 verified identical reuses.111 tests passed;no new model inference,training,flow or paid calls. Original supervisor path-identity failure preserved and independently recorded attempt2 completed without restarting producer. [Interpretation](runs/20261020_wave39_profile_shapes32/interpretation.md),[publication guard](runs/20261020_wave39_profile_shapes32/publication_validation.json). Human density preserved;development-exposed;search remains in progress.

## Historical W39 startup

2,020 configurations compare legacy4,centered4 and centered_unit4 at equal672-setting grids plus4 frozen controls. Same4 channels/68 dimensions,32 development-exposed videos,451 human segments/419 boundaries unchanged. Initial128 transforms independently checked (max3.33e-16),512 banks rebuilt and128 frozen controls exact.111 tests passed;paid/model calls0. Prior completed best F150.18% and separate IoU58.39%;both85% targets unmet. First supervisor identity failure preserved;producer not restarted;second supervisor separately recorded. [Startup receipt](pipeline_receipts/20261020_profile_shapes_launch.json).

# S15P31E109-90 진행 기록

> Latest:38 completed runs;79 main policies;68 conditional rows including repeats. W38 equal-grid legacy4/radial6/direction10 F149.70/48.89/48.52%,separate IoU57.01/56.18/55.52%;mainF149.47%/IoU57.49%,below prior50.18%/58.39%. Radial dense F149.66->52.45% but sparse/middle lost;direction10 TP+14/FP+64. All64640 constraints,1536 native-to-candidate curves/330156 positions,1152 native direct-distance samples(max3.17e-15),256 selected boundary rows/192 utility optima checked. Shared21504 legacy arrays and64 selected W35 main arrays exact;128 saved controls+metrics/32 training aggregates exact. Main+radial7 new sheets/9 identical reuses reviewed.106 tests;no new decoder/flow/model calls,training or paid calls;human451 segments/419 boundaries preserved;development-exposed;85% unmet. [W38 interpretation](runs/20261020_wave38_directed_profiles32/interpretation.md). Earlier entries below are historical.


## ?? ????? ??

목표: 사람 분할을 보존한 경계 F1 85%, 구간 일대일 IoU 85%. 유료 호출 없이 로컬 방법과 사용자가 허용한 CLIP·DINO 특징 추출을 사용한다. 현재 목표 달성을 주장하지 않는다.

현재 같은 32편의 경계 목표는 F1 37.3%, 구간 목표는 IoU 51.4%다. 영상 평균 F1로 설정을 고른 별도 정책은 F1 37.6%이며, 밀도 균형 정책은 전체 F1 37.3%를 유지하면서 촘촘한 영상의 recall을 높였다. 서로 다른 정책의 수치를 하나의 설정처럼 합치지 않는다. 13편 예비 실험의 구간 IoU 55.4%를 32편의 개선으로 발표하지 않는다.

| 체크포인트 | 실제 상태 | 근거 |
|---|---|---|
| 기존 벤치·위치 감사 공유 | master push 완료 | 552e1b75f56a5e90ef7e868d2ba531de099d3f16 |
| 새 탐색 프로토콜·수치 평가기 | 기본 검증 5개 통과, 코드 공유 | README.md, config.json, search.py, test_search.py |
| 첫 다방법 탐색 | 2,362설정·75,584조건 실행, 실패 0 | runs/20261020_wave1_peaks_cpd/report.md |
| 그룹 cross-fit 결과 | 경계 목표 F1 30.5%, 구간 목표 IoU 49.7%; 85% 미달 | runs/20261020_wave1_peaks_cpd/crossfit_summary.json |
| 원본 시각 사례 검토 | 전후 프레임 4사례를 에이전트가 확인; 사람 재검수 아님 | runs/20261020_wave1_peaks_cpd/visual_review.md |
| 활동·사면 물결 | 2,916설정·93,312조건, 실패 0 | runs/20261020_wave2_activity_slopes/report.md |
| 두 번째 그룹 cross-fit | 경계 목표 F1 29.1%, 구간 목표 IoU 50.3%; 85% 미달 | runs/20261020_wave2_activity_slopes/crossfit_summary.json |
| 다음 가설 | 국소 투입/손 동작을 위한 공간 격자·시간 해상도 | runs/20261020_wave2_activity_slopes/visual_review.md |
| 8fps 공간 특징 | 원본 해시 확인 후 32편 추출·검증 완료 | feature_sets/20261020_spatial_8fps_v1/validation.json |
| 8fps 공간 검출 | 3,024설정·96,768조건; F1 30.3%, 구간 IoU 50.1%, 개선 확인 못함 | runs/20261020_wave3_spatial8/report.md |
| 로컬 CLIP·DINO | 32편 완료: 기존 13편 재사용·19편 10,031프레임 신규 추출; 각 인코더 635배치, 유료 호출 0 | feature_sets/20261020_local_clip_dino_2fps/usage_receipt.json |
| 로컬 특징 13편 예비 탐색 | 3,514설정·45,682조건, 실패 0; F1 41.0%, 구간 IoU 53.9% | runs/20261020_wave4_local_embedding_pilot/report.md |
| 같은 13편 기준선 비교 | 기존 HSV F1 42.7%를 넘지 못함. 구간 목표는 HSV를 선택함. CLIP·DINO 개선 주장 불가 | runs/20261020_wave4_local_embedding_pilot/visual_review.md |
| 학습 예시 DTW 전이 13편 | 864설정·44,928 outer 쿼리 조건; 검증 F1 35.5%, IoU 50.3%, 개선 없음 | runs/20261020_wave5_reference_dtw_pilot/visual_review.md |
| 원본 영상 비교 화면 | 32편 공간 검출 / 13편 예시 전이의 두 목표 예측·원문 라벨·일대일 매칭 표시 | 각 실행 폴더의 timeline_viewer.html |
| 상태·활동 시작/종료 결합 | 32편·3,780설정·120,960조건; F1 37.3%, IoU 51.4%, 목표 미달 | runs/20261020_wave6_state_activity_fusion/report.md |
| 결합의 밀도별 손실 | 낮은/중간 밀도 개선, 높은 밀도 recall 36.9→33.1%; 사람 세부 구간 손실 남음 | runs/20261020_wave6_state_activity_fusion/visual_review.md |
| 짧은 전후 예시 매칭 | 13편·2,304설정·119,808 outer 조건 완료; F1 42.1%, IoU 55.4%, 목표 미달 | runs/20261020_wave7_context_exemplar_pilot/visual_review.md |
| 전체 32편 로컬 특징 평가 | 추출 검증 완료를 기다리는 실제 대기 작업 실행 중; 특징/DTW/짧은 예시를 같은 32편에서 비교 예정 | full_cohort_queue.py |
| 국소 광류 | 32편·2,910설정·93,120조건, F1 32.4%, IoU 47.8%, 기존 결합보다 낮음 | runs/20261020_wave12_local_flow/visual_review.md |
| 오디오 수치 결합 | 32편·930설정·29,760조건, F1 32.9%, IoU 47.7%. 전 fold HSV 선택, 오디오 개선 없음 | runs/20261020_wave17_audio_fusion/visual_review.md |
| 배경·잔차 균형 | 13편·4,618설정·60,034조건, F1 40.2%, IoU 48.0%, 개선 없음. 32편 확장은 대기 중 | runs/20261020_wave15_embedding_residuals_pilot/visual_review.md |
| 수치 후보 합의 | 6개 출처·972설정, F1 34.9%, IoU 50.3%, 기존 결합보다 낮음. 동일 예측은 중복 투표 제외 | runs/20261020_wave18_late_fusion_numeric32/visual_review.md |
| 밀도 균형 선택 비교 | 12,082개 기존 후보를 학습 fold에서만 선택. 전체 F1 37.3%를 유지하며 촘촘한 F1 39.3→44.3%, recall 33.1→42.5%. 개별 영상 손실도 남음 | runs/20261020_wave11_balanced_selection/visual_review.md |
| 동일 CLIP 문구 특징 | 66개 텍스트 특징·새 영상 추론 0; 13편 F1 목표는 모두 HSV 선택, 개선 없음 | runs/20261020_wave13_clip_states_pilot/visual_review.md |
| 입력 자르기 감사 | 32편 기하·3개 원본 표본 확인. 세 표본에서 핵심 팬/손이 남아 있으며 crop만으로 실패를 설명할 근거 없음 | runs/20261020_preprocessing_geometry_audit/report.md |
| 독립 구간 매칭 검증 | 13개 완료 실행의 738개 행에서 별도 scalar IoU＋NetworkX blossom이 기존 Hungarian 수치와 일치 | 각 실행 폴더의 independent_interval_validation.json |

로컬 모델은 CLIP ViT-B/16(laion2b_s34b_b88k)와 DINOv2-base의 기존 공개 가중치로 고정하고 SHA를 확인했다. GPU는 이 환경에서 사용할 수 없다. 유료 API 호출은 계속 0회이며 추출 중간 결과는 완료본으로 표시하지 않는다. 먼저 사용 가능한 영상의 파일럿을 수행하면 같은 영상 기준선과만 비교하고 32편 성능으로 발표하지 않는다.

첫 물결 실행 코드는 원격에 먼저 공유한 `19352429`다. 전체 코호트에서 사후 선택한 개발 최고값은 F1 35.0%, 구간 IoU 51.1%이며 그룹 cross-fit 수치와 구분한다.

다음 가설은 실제 표본에서 본 **행동 시작보다 늦은 색 변화 최대점**, **움직임 종료 후 조리 상태 유지**를 다루는 활동 시작/종료 및 사면 후보와 결합이다. 첫 검증 결과를 본 뒤 제안했으므로 다음 회차도 개발 노출을 명시한다.

첫 탐색은 국소 최대점 선택과 변화점 비용/벌점/시각 정밀화·다척도 결합을 비교한다. 통계 숫자 외에도 실제 영상에서 참조 경계와 예측을 대조한다. 새 실행의 검증 결과를 본 뒤 다음 제안을 만들면 사후 개발 회차로 명시한다.

# Score-case preparation verified;no new detector result

Source7dde4c2b passed6unit tests and the actual11.36second preparation wrapper. All512descriptor tables were independently reconstructed (maximum disagreement3.47e-18),all96training-only case banks and128query reference pools checked,and96direct scalar ratios verified across32fixed pilot arrays. The48unrepresented training-reference instances remain reported;human GT is unchanged. No held-out-fold cases,paid calls,new encoder/head training or frame decode. This prepares a new boundary-level method;53completed runs,F152.37%,separate-policy observed IoU59.59% and unmet85%target remain unchanged. [Evidence](diagnostics/20261020_score_cases_v1/receipt.json),[actual command/log receipt](pipeline_receipts/20261020_score_case_prep.json),[protocol and limitations](SCORE_CASE_PROTOCOL.md).

# W54 complete:score-case matching negative result

Published1394configs/44608heldout rows;all178432outer-query evaluations. Main F152.37% matches old32endpoint arrays,new conditions46.04-50.40%. Main IoU59.22% is a different policy with F143.79%,TP284/FP594. Point raw pooled TP+12/FP+67;singleton56to58/107,sparse recall39/71 unchanged while FP60to80. All4independent checks/21poststeps passed;24sheets17direct15unique/7published reuse. Missing review document failure preserved and corrected without detector restart. Summary54completed/111main/244conditional,no detector running,85%unmet. [Interpretation](W54_INTERPRETATION.md),[publication](runs/20261020_wave54_score_cases32/publication_validation.json).

# Whole/ordered interval preparation passed;W55 frozen

Changed hypothesis from independent boundary ratios to globally coupled whole-interval paths.32unlabeled DINO normalizers,96whole+96ordered training banks/1353instances each,128fold/group exclusions;64original controls exact,16whole+16ordered pilot tables,64paths and96direct residual samples verified. Whole occupancy is order-insensitive;ordered halves pass a reversal counterexample but are not semantic action recognition.12tests pass. First media-schema failure and second millisecond-rounding failure preserved with original committed sources;all GT labels/durations retained and only feature observation spans clipped by at most0.367ms(15bank instances/5actual segments). [Preparation gate](diagnostics/20261020_ordered_segments_v1/preparation_publication_validation.json),[596config W55 protocol](SEGMENT_PATH_SEARCH_PROTOCOL.md). No detector performance claim yet;54completed runs,bestF152.37%,separate-policy observedIoU59.59%,85%unmet,paid0.

# W55 actual producer started after adapter gate

Sourceb5b256e1;596fixed configs/19072heldout rows planned.12tests,64old arrays,32cost tables and64scalar/fast integration paths exact. Producer child PID9356 was directly verified live at this update;[immutable launch snapshot](pipeline_receipts/20261020_wave55_segment_paths32_launch.json) records actual create time/command and protocol hash. This snapshot is not future liveness. Independent cost decomposition and separate graph-optimum verifiers prepared;numeric checks and original-frame review remain pending. No W55 F1 claim,54completed,85%unmet,paid0.

# Projected tile-state preparation verified during W55

Prepared label-free appearance-state inputs from the same approved DINO16tiles,retaining512positioned/512sorted coordinates and32global coordinates. Fixed Gaussian projection seed90,not fitted to pixels or labels.17762frames/18756672values independently replayed by einsum/rank partition;768scalar fsum samples,3tests,max float32 error2.98e-8. Source encoder usage retained separately;new forwards/decoding/head/paid calls0. One-thread derivation/audit overlapped W55 two-thread producer;wall times are not isolated latency benchmarks. Mathematical list-permutation invariance is not physical-image invariance. [Preparation evidence](feature_sets/20261020_dino_projected_set_states_v1/publication_validation.json). No detector metric claim or completed-run count increment;W55 unchanged at sourceb5b256e1.

# W55 continuation supervisor live

Connected exact-process terminal wait -> independent numeric checks -> postprocessing -> source-image reuse inventory. Original PID9356/create-time identity and supervisor process were directly verified live. [Immutable launch snapshot](pipeline_receipts/20261020_wave55_segment_paths32_continuation_launch.json);mutable continuation receipt is separate. No detector restart,automatic frame judgment or publication. Transient state-read errors remain waits;failed steps preserve their output and stop without retry. Actual original-frame inspection remains required.

# W55 producer complete;independent checks active

596configs19072heldout rows/76288outer-query evaluations complete;raw outputs/actual receipts preserved. Initial unverified mainF151.58%,conditional ordered-duration F153.32%,different zero-duration ordered condition IoU60.38% with F145.69%. No completed publication or general-improvement claim. Independent cost/graph/matching checks active under the existing supervisor. Posthoc extra reference_halves_a0 review is queued explicitly after main analysis;predeclared main/c/b inspections remain required.54completed runs/85%unmet pending final gates.

# W55 publication complete;85%research remains active

Authoritative completed status (2026-10-21 KST): W55 passed all independent checks and [publication validation](runs/20261020_wave55_segment_paths32/publication_validation.json). Main F1 is51.58%; observed conditional reference_halves_a025 F1 is53.32% (TP217/FP178/FN202), versus prior52.37%. A different, explicitly posthoc-reviewed reference_halves_a0 IoU policy reaches60.38% with same-policy F145.69%. Do not combine these policies. [Full interpretation](runs/20261020_wave55_segment_paths32/interpretation.md).

The conditional F1 gain is0.95percentage points; descriptive paired-group bootstrap range[-1.97,+4.11]points includes zero. Macro-video F1 is50.49% versus50.53%; frequent exact-text labels gain most. Human451segments/419boundaries remain unchanged. Primary1s85% remains unmet; fixed3s F1 for the same conditional predictions is63.64%, also below85%.

All19072 boundary rows independently matched; all256heldout interval cost tables independently recomputed,571selected optima independently checked. Actual original-frame review covers32sheets:24direct case inspections over21distinct image hashes plus8exact published-image reuses. Four viewer DOM checks and four actual plot inspections passed. Summary now includes55completed runs/113main/262conditional rows with no pending runs. No detector remains running; paid calls/new encoder inference/new trainable heads for W55 are zero.

The [exact output-selection diagnostic](diagnostics/20261021_w55_grid_limit_v1/README.md) bounds even GT-assisted per-video whole-output selection among these596saved configs at66.34% F1. This is an oracle limit for this fixed grid, not detector performance or a limit on new evidence/boundary combinations. Next research needs new boundary evidence; the already validated projected-tile preparation has no detector result yet. The85%research remains unfinished.


# Projected-segment numerical preparation passed

Dimension-aware new adapter leaves historical W55 code/outputs unchanged. All3views passed independent overlap/distance checks (96normalizers,288whole/288ordered banks,384reference pools,1728sampled energy checks,max error1.26e-14). No detector predictions/F1 evaluated. Actual exit0 logs retained;publication provenance recheck is separate.55completed detector runs and observed conditional F153.32%unchanged;primary85%unmet.

Projected-segment preparation publication passed after checking all original labels/media,archived anchor curves,cache and actual successful logs. No detector running. Shared index was not modified;existing other-session claim remains respected.

# W56 projected path producer launched and verified live

884fixed settings,28288heldout rows/113152outer-query evaluations planned.12kernel/grid tests plus adapter controls64/direct costs36/scalar paths24 passed;actual immutable logs saved. Exact producer PID/create-time/command checked;launch snapshot retained. No new completed metric/publication.55completed runs and primary85%unmet remain. All new model/head/paid calls0.

# W56 independent verifier pilot and original-process supervisor

12full pilot tables/63036values independently checked;24NetworkX optima and2kernel tests pass. First one-thread probe failed a bitwise hash;explicit comparison shows two global reference tables differ at most1.39e-17 from original two-thread replay. Failure receipt/logs/source retained;second attempt passed without changing detector/tolerances/GT. Exact original producer,wrapper and numeric-check watcher identities verified live. Watcher will run5checks only after successful terminal original execution;actual frame review remains pending. No new completed W56 metric;primary85%unmet.

# W56 post-analysis continuation verified live

27planned steps cross-checked against actual884fixed configs;matched positioned/sorted reference_halves_a025 exports p/s,3DOMchecks and6separate prior-point-high comparisons.32published W55 review contexts/markers/docs rehashed for candidate reuse. Post watcher waits on exact original numeric supervisor and its successful5steps;never reruns producer/checks or marks actual frame judgment complete. Original producer/wrapper and both supervisors directly verified live;no new completed W56 metric.

# Cross-date summary discovery corrected during live W56

Summary previously searched only20261020_wave folders,which would omit20261021W56even after publication. Broadened date-qualified wave discovery while retaining the publication gate. Actual summary execution passed:55completed runs/113main/262conditional rows unchanged;W56listed pending and excluded from scored inputs. Current producer/checker/post sources untouched. This is a reporting correction,not new detector performance.

# W56 producer terminal;independent checks active

Original runner exited0after884configs/28288heldout rows/113152outer-query evaluations and1536energy tables. All input/source invariants passed;closed actual logs and24raw output files bound by SHA. Initial UNVERIFIED mainF153.58%,conditional positioned_a0 F153.64%;separate main IoU59.24%below prior observed60.38%. Extra conditional F1-high8sheet review queued explicitly after predeclaredmain/p/sanalysis. No completed W56 publication/general-improvement claim;primary85%unmet.

# W56 all-output counts and exact routing ceiling audited

Independent Hopcroft-Karp and1Dgreedy agree with all28288saved boundary metric rows. Even GT-assisted per-video whole-config selection among884outputs is bounded at65.8354%F1(exact264/401,TP264,NP383,G419). Separate exact85%certificate maximizes23TP-17FP at4303 versus required7123(deficit2820). These are oracle limits,not detector performance;they cover only this fixed grid,not new features/timestamps/boundary-wise combinations. No oracle counts/choices enter inference. Original W56 independent cost/path checks continue unchanged;primary85%unmet and no completed publication yet. Actual one-thread diagnostic overlapped two-thread cost verification;wall time is not isolated latency.

# W56 scene and publication finalizers prepared;not executed

New W56-only finalizers preflight all24standard and8posthoc scene observations/image hashes before writing completion markers;exact published-image reuse stays explicit. Extra review binds the completed standard review SHA. Publication gate requires all5numeric/27post/8extra steps,384independent heldout tables,896selected boundary rows,7072ranks,30strata policies,all32scene contexts,4actual plot reviews and readable interpretation. These new files were syntax parsed only;no W56 frame inspection or publication has occurred. Live independent cost verifier remains unchanged.

# W56 independent cost verification complete;global path checks active

All384heldout interval cost tables/9346644values independently recomputed;all1536table metadata/reference checks,288training banks,48training table hash replays/144independent pair samples pass. Remaining1104training tables receive metadata/reference checks only. Closed actual kernel-test/cost-verifier logs and cost proofs preserved;regenerable independent NPZ costs remain local. Full path/matching/selection checks and actual scene review remain pending;no completed W56 publication yet.

# W56 all independent numeric gates passed;original-frame analysis active

All5actual steps exit0.28288path witnesses,896selected boundary rows and845unique utility optima(768NetworkX global/77baseline)checked;max objective gap7.11e-15. All7072ranks/112choices/28summaries,64exact controls/metric rows and896independent interval rows pass. Numeric watcher session49562terminated0;original producer session96385alreadyterminated0. Main/p/s27step analysis now extracts original scenes;posthoc F1-high r review remains queued. No full W56 publication or85%claim until actual scene review and final artifact validation.

# W56 first3actual scene observations saved;full review pending

Actual view_image inspections:mainFP168.5pasta stirring onset is real internal detail in154-197broadGT;mainIoUFP141.5is0.766sfrom142.266Addingrice and lost one-to-one competition,not outside-tolerance timing;positioned-a025IoUGT135.967shows ongoing toss/stir and no clearly isolated new addition in sparse frames,without invalidating GT. Exact notes/image SHA retained. No full24+8review completion claimed;original analysis still active.

# W56 all32sampled scene contexts and4plots reviewed;publication pending

All27standard/8posthoc steps and both actual-review finalizers exited0.17direct case inspections/14distinct direct hashes,15exact published-image reuses across32sheets/18distinct image hashes. Four actual plots viewed;four viewers passed DOM-only checks. Useful internal stir/add/withdrawal detail,quiet-pan extra cuts,one-to-one competition and visible short-action misses are recorded separately. Original human labels/density unchanged. Original producer/numeric/post/extra sessions terminal0;no detector running. Readable interpretation and final publication validation remain pending;primary85%unmet.

# W56 publication and completed summary passed

Publication binds213artifacts;all numeric/scene gates pass. Summary now56completed/115main/288conditional,pending[]. MainF153.5802%,conditional observedF153.6408%versus53.3170%,delta0.3238pp/descriptive range[-1.9704,+2.6063]pp includes0. Prior separate-policyIoU60.3761%retained;W56max59.3850%. Macro rises but same-policyIoUfalls;middle-density gains and rare-string hit gains are not uniform density/frequency improvement. Same predictions3sF161.8932%,primary1s85%unmet. Human density unchanged;next local transient-event evidence research remains pending,not a completed method.

# Signed temporal-bin feature preparation launched

Fixed projected positioned/sorted/global views,3equal locally centered signed time bins,1/2/4s half-widths,constant edge extension.3math tests passed including irregular scalar-overlap checks and equal-whole-mean transient distinction. Exact prep wrapper/child identities verified live;actual logs/source bound. No labels/new frame decoding/encoder/head/paid calls;offline4slookahead explicit. Full32video derivation and independent all-coordinate sparse audit pending. No detector grid or F1;56completed runs remain.

# Signed temporal-bin full feature preparation published

Actual tests/derive/verify and publication exited0. All168810048coordinates over17762frames independently reconstructed with sparse overlap/constant-edge mass;96normalizers159858weightrows2592scalar samples/3tests pass,maxfloat32error2.5474e-8. Native timestamps and parent cache hashes exact. New labels/frame decoding/encoder/head/paidcalls0;historical encoder usage linked. Source/output/log metadata shared;regenerable NPZ local. No reference-bank/anchor adapter or new detector score yet;56completed runs and primary1s85%unmet remain. Session49264terminal0;no own feature job running.

# Exact-time temporal boundary banks and descriptor audit launched

Six math tests pass. Original events plus fixed[-.5,0,.5]feature samples retain one event vote via min-within-event;uniform/proposal backgrounds stay>2sfrom training GT,explicit empty/fallback handling.96training banks/128group-excluded pools and all1152query+864reference descriptor tables will be independently reconstructed at exact times;144distance panels compare with direct SciPy. Exact wrapper/probe identities verified live. No detector metrics/new encoder/head/API;56completed runs and85%unmet remain.

# Exact-time temporal boundary input preparation published

Actual6tests/full probe/publication all exit0.96outer-training banks128strict fold/group-excluded pools,1152candidate+864reference descriptor tables and514594080coordinates independently checked,max5.32005e-14.144exact/augmented/background direct-distance panels,max8.43769e-15.1257canonical event instances(419references repeated across3training folds)have3771alternative samples,not new event votes;0out-of-support drops/0proposal fallback banks in this dataset. All human times/density/candidate anchors preserved. No detector metrics,new encoder/head/API. Session96390terminal0;no own prep process running.56completed runs/observedF153.6408%,primary85%unmet;next detector grid still pending.


## W57 frozen temporal-event search launched

W57 is running: the frozen2288-setting temporal-event search passed7math tests,64exact controls,144independent full-candidate mean/score comparisons and288separate decoder optima. The original producer process was directly verified and its immutable [launch snapshot](pipeline_receipts/20261021_wave57_temporal_boundaries32_launch.json) saved. No W57performance or completion claim yet;independent postrun checks and actual scene review remain required. W56 remains the latest completed benchmark;85%goal unmet. Paid calls/new encoder/head0. Earlier no-W57/live-process statements below are historical.

## W57 producer terminal; independent verification running

W57 producer completed2288settings/73216heldout rows/292864outer-query evaluations. Provisional main F1 is51.2164% (TP200/FP162/FN219),below prior observed53.6408%;same-policy IoU50.7122%. Separate IoU-selected policy reaches58.6717%IoU with F143.2061%,not a combined row. New-condition F1 point high is sorted/augmented/proposals51.8331%;overall restriction point high is the inherited regrid52.3691%. No improvement or85%claim. Independent direct-distance/matching checks are actually running;main/p/s and explicit posthoc inherited-regrid scene review remain pending. Producer source and closed logs/results are preserved in Git;56completed benchmarks remain authoritative until W57publication.

## W57 saved-output union support limit

A separate [selected-output union diagnostic](diagnostics/20261021_w57_selected_union_limit_v1/README.md) independently checked448selected policy/video rows and480video unions with graph+1Dgreedy matching. Even GT-assisted perfect removal of wrong cuts from the union of prior W56/r plus all12new W57F1-selected conditions can reach only244/419references,bounding best-subset micro F1 at73.6048%. This is an oracle ceiling for those saved timestamp unions,not detector performance or a limit on full raw scores,new configurations/new timestamps/joint decoding. At least66additional reference hits would be needed for85%even with zeroFP;no oracle choice/count is allowed in inference. Simple union/filtering of these already selected outputs is therefore not an85%solution. Further research must recover currently unselected boundary evidence;do not inflate density or change labels. Independent W57curve checks and actual scene review remain running/pending.

## W57 numeric verification complete and brief-event audit

W57 independent numerical checks are complete:1152curve records/4608score arrays audited,all288heldout curves fully reconstructed(61263candidate rows),36training curves full plus828sampled;max mean error4.885e-15 and score error1.221e-15. All73216heldout prediction constraints,896selected boundary rows,851unique utility optima(maxgap3.553e-15),64exact old controls,18304ranks/112choices/28summaries and896interval rows passed. Automatic analysis/main-p-s/posthoc-regrid frame preparation is now running;actual frame review and publication remain pending.

The [four-scene posthoc audit](diagnostics/20261021_w57_brief_event_audit_v1/README.md) records all12case/policy rows,nearby anchors,raw/base/mixed utilities,and exact one-to-one assignment sensitivity. Egg31s,dark sauce121.154s,andserving199.5s have valid1sanchors but no selected1smatch. In sorted/augmented/proposals their maximum mixed scores are0.4863/0.4673/0.4499,below selectedfloor0.5. The70scut competes betweenGT70and71;GT71is nominally missed but can be hit in another maximum matching(0to1assignmentrange). No robust claim that the greens event was recovered. This is score/assignment analysis of already published scenes,not new frame inspection or causal attribution.

## W57 fully validated and published;85%research continues

Authoritative completed status (2026-10-21 KST): W57 passed [publication validation](runs/20261021_wave57_temporal_boundaries32/publication_validation.json),binding212artifacts. Main F1 is51.2164% (TP200/FP162/FN219),below prior observed W56/r53.6408%;new-condition point high sorted/augmented/proposals51.8331%,and inherited-regrid restriction52.3691%. This is a preserved negative result. [Readable interpretation](runs/20261021_wave57_temporal_boundaries32/interpretation.md). Main separate-policy IoU58.6717% has same-policy F143.2061%;all32IoU-selected arrays are inherited. Original human451segments/419boundaries and density unchanged;paid/new encoder/head0. Primary85%remains unmet.

All2288settings/73216heldout rows/292864outer queries are saved. Independent checks cover1152curve records/4608cues,288fullheldout curves/61263candidate rows,851distinct utility optima,896boundary rows,18304ranks/112choices/28summaries and64exact old controls. All4numeric/27post/8extra steps passed.32sampled scene contexts complete:21direct contexts over14distinct actually viewed images plus11exact published-image reuses,16distinct total images.4actual plot inspections/4DOM-only viewer checks;no human reannotation/fullvideo/exactPTS claim. All own detector/check/post processes are terminal. Summary now57completed/117main/314conditional,pending[].

Main F1 declines2.4244pp versus prior;descriptive paired-group bootstrap range[-4.6304,-0.4697]pp. New sorted condition declines1.8077pp ([-3.6615,-0.0396]);ranges keep saved settings fixed and are not independent generalization claims. Fixed3s/no-retune F1is60.1793%main/60.1770%sorted. Meaningful mixing/withdrawal cuts,quiet-pan extras,timing shifts,and one-to-one competition are documented separately;density is not automatically bad. The [saved-output union oracle](diagnostics/20261021_w57_selected_union_limit_v1/README.md) bounds even perfect GT-assisted filtering of prior+all12new selected-output unions at73.6048%,not a limit on new scores/timestamps/decoders. The [brief-event audit](diagnostics/20261021_w57_brief_event_audit_v1/README.md) finds valid candidate anchors but below-floor scores for clear egg/sauce/serving events. Next research must recover new boundary evidence,including classical local motion-orientation/motion-boundary features;simple union/filtering cannot meet85%.

Historical snapshots below retain their original time-specific status and are superseded by the completed status above.

## Classical motion-boundary preparation launched

A new label-free classical HOF/MBH native feature preparation is actually running after6math tests passed. The original process identity and frozen [launch record](pipeline_receipts/20261021_motion_boundary_native_v1_launch.json) are verified. Same32videos/native35524frames at4fps,new width256versus historical160;local motion-orientation/active fraction plus spatial motion gradients,400coordinates per frame independently integrated before serialization. This is a new-feature hypothesis,not W58detector performance or a completed preparation. No GT in extraction,new model/encoder/head or paid API. Independent separate-process frame/flow replay and publication remain pending;the latest completed benchmark stays W57 and prior observed F153.6408%remains the high. Earlier terminal/no-process notes below are historical.

## Motion replay pilot passed;full continuation prepared

The separate [original-video replay pilot](diagnostics/20261021_motion_replay_pilot_v1/receipt.json) passed on the label-blind first media ID:864native frames audited,and3independently decoded original gray pairs/flow arrays/serialized descriptors all exact. Maximum independent sample float64 error2.487e-14,serialization error8.928e-7. This verifies the replay method for one completed cache only;native extraction is still running,not all32feature preparations complete. A committed continuation will wait for the original process,then run32-video replay and feature-only publication without restarting extraction. No detector grid/F1 or new model/head/API.

## Exact-time motion profiles/contrasts pilot passed

The label-free [motion temporal pilot](diagnostics/20261021_motion_temporal_pilot_v1/receipt.json) passed after6actual math tests. On the first864-frame native cache,all869centers (864native+5fixed offgrid),6profile/contrast views and0.5/1/2shalf-widths produced18arrays/12513600coordinates independently checked against sparse cell-overlap integration. Three normalizers independently rebuilt;maximum float64 error4.186e-14. This validates descriptor math on one cache only,not all32query/reference banks or a detector. Native extraction and original full-replay continuation remain live;full native publication is still required before real benchmark use. No GT/output-time changes,new model/head or paid API.

## Full motion query/reference audit continuation queued

The committed full motion-input audit is now queued behind the original verified feature-preparation supervisor. Its own process/command identity is captured in the [immutable launch record](pipeline_receipts/20261021_motion_boundary_inputs_chain_v1_launch.json). It will require full32-video native publication,then run9math/bank tests,independent exact-time4032descriptor tables (2304query+1728training),96training banks/128reference pools,and288direct-distance panels before input publication. This is planned/queued,not a completed full-cohort audit or detector benchmark. No extraction restart,GT/output-time change,new model/head/API.

## W58grid frozen;search dispatcher queued behind full input publication

W58classical motion search is frozen before detector metrics:4556settings (2exact controls+18old-score regrids+4536new),sixHOF/MBH/joint profile/contrast forms,0.5/1/2scontexts,exact/augmented event cases,uniform/proposal negatives and fixed score mixtures/floors/spacings. Actual4grid/ratio tests passed;20old configuration identities and absence of new count quotas checked. The [verified dispatcher](pipeline_receipts/20261021_wave58_motion_boundaries32_dispatch_launch.json) is live but waiting for full native/input publication. Only then will it run64old timestamp controls,288independent mean/score arrays and576separate utility optima,followed by145792heldout rows/583168outer queries. These are planned,not completed benchmark counts. No W58F1exists yet. Source/dependency freeze,including a corrected missing common evaluator entry before dispatch,is preserved;no actual extraction/benchmark restart,new model/head/API or human-density change.

## Native motion extraction complete;original replay live

Native classical-motion extraction is terminal and complete on32videos/35524frames. All14209600HOF/MBH descriptor coordinates were compared with separate math during extraction:max float64error5.969e-13,serialization error7.471e-6. Sources/media immutable and closed native logs verified. The original separate replay process is now actually running;96original gray pairs/flows/descriptors and full native-layout checks remain required before feature publication. W58search and its independent4-check/27-analysis-step chain are queued,not completed;actual scene judgments remain manual. No new detector F1,new model/head or paid calls.

W58 publication gate is now committed before detector results. It requires145792heldout constraints,576fully recomputed heldout motion curves,1664selected boundary rows,36448training rankings,1728selected metric rows with frequency/density analysis,and actual24standard scene contexts plus8posthoc contexts when required. Current absent-run check correctly refused publication without creating any W58artifact. This is gate preparation only,not passed W58validation. Original replay process identity verified live;4/32videos replayed as of this observation. No new detector F1,new model/head or paid API.


Published-prediction transition audit now distinguishes certain recoveries/losses from one-to-one assignment ambiguity. Compared with priorW56/r, W57main has3certain recoveries/23certain losses,predeclaredp5/21,and new-condition F1-highs7/22. Main aggregateTP200versus221;p204;s205. There are18/20/18ambiguous reference assignments respectively;certain gains minus losses need not equal TPchange. Diagnostic covers1257comparison-reference rows and1676reference-wise matching bounds;no new detector,scene inspection,GT change or performance claim. [Full diagnostic](diagnostics/20261021_w57_boundary_recoveries_v1/README.md). W58 remains pending.


Two deterministic W57/s transition scenes were actually inspected in original-frame strips. Recovered120s bok-choy cut follows container/arm withdrawal before a spatula appears at122s;lost41s onion cut follows hand withdrawal into a quiet pan (priorcut40.5s). Both illustrate meaningful human phase changes involving quiet motion;neither establishes precise physical onset or a causal motion-feature benefit. [Sampled-frame review](diagnostics/20261021_w57_transition_scenes_v1/review.md). No new detector,GT edit,human review,exactPTS claim or paid call.


Prospective spatial coupling math passed on all32published DINO geometry records. DINO tiles divide the letterboxed square;motion cells divide original content,so naive same-index gating misaligns portrait/landscape regions. Exact rectangle-overlap weights agree with independent4x4subpixel-per-pixel raster,maximum error0;signed active/quiet appearance gates agree to0and conserve content-weighted appearance. This is geometry math only:no native feature arrays combined,no detector grid/score,no new model/head/API. Full motion publication and explicit2fps/4fps alignment remain required. [Prospective protocol](MOTION_APPEARANCE_GEOMETRY_PROTOCOL.md).


Prospective appearance/motion timing math checked35524nominal targets from32cache metadata counts. Per-video4fps count minus twice2fps count is-1/0/+1;last available appearance hold reaches0/.25/.5s at final motion target. Searchsorted hold agrees exactly with independent min(i//2,m-1). This is count-derived math only,not actual cache-array verification or feature fusion;full native publication remains required. Sources and [timing checks](diagnostics/20261021_motion_appearance_timing_v1/receipt.json) preserved. No new detector/model/head/API or GT changes.

Prepared label-free active512/quiet512/paired1024/content512 appearance producer before W58metrics. It uses exact overlap geometry,explicit cached2fps hold on4fps motion,matched content-only control and separate raster arithmetic checks on every planned output coordinate. Full native/DINO publication is mandatory. Actual preflight refused missing native publication before creating any derived folder;no arrays or detector scores were generated. [Frozen protocol](MOTION_GATED_APPEARANCE_PROTOCOL.md). Separate-process replay/publication still required before future use;W58sources/processes unchanged.

Prepared separate-process full saved-output replay and feature-only publisher for prospective motion-gated appearance. Frozen wrapper runs derivation then replay with closed hashed logs;publisher requires both terminal steps,all90941440coordinates and35524actual cached nominal targets,source/cache/media hashes,and matched active+quiet=content conservation. Source compilation and local dependency coverage checked. No preparation process launched;native publication is still pending,so all full-cohort checks here are planned,not passed. Existing W58 files/processes are unchanged.

The fixed motion-gated appearance preparation is actually queued behind the original full motion-feature publication. Its [verified process launch](pipeline_receipts/20261021_motion_appearance_chain_v1_launch.json) binds PID/creation time/command and committed sources. It will derive four fixed views,independently replay all90941440coordinates,and publish feature-only evidence after32-video native verification. No source/native extraction restart,new model/head/API or detector F1. Current state is waiting,not completed preparation;existing W58chain remains untouched.


Separate1s/3s training-fold selection on published W57score curves is now actually running,with [original process identities verified](pipeline_receipts/20261021_w57_tolerance_selection_v1_launch.json). Earlier3s diagnostics rescored saved1s-selected policies only. This new comparison selects independently for each tolerance,while requiring exact original1s selection/448selected arrays/73216heldout count rows. It will evaluate both selected policies at both tolerances. Same32videos/22groups/451segments/419boundaries,unchanged decoder/candidates/labels,no new cue/model/head/API. No new F1result yet;independent numerical checks and actual scene QA remain pending. Primary1s85%goal unchanged.


Separate tolerance-selection producer finished on published W57curves:292864outer-query/config rows,exact1s baseline IDs/448selected arrays/73216heldout count rows. Independent NetworkX validates all1792selected metric rows/56summaries. Main3s-trained selection hasTP233/FP128/FN186,F159.7436%at3s,versus60.1793%for the unchanged1s-trained policy evaluated at3s. Its1sF150.7692%;original1s-main51.2164%. No observed gain from this re-selection. [Provisional supplement](diagnostics/20261021_w57_tolerance_selection_v1/README.md):training ranks,full decoder/cutsets and actual scenes still pending. No completed-run count increase or85%claim;prior best1s53.6408%unchanged.


Full separate tolerance-selection verifier is actually running with original process identity/source hashes captured. It independently matches every deduplicated cutset at1s/3s,will replay all292864query/config associations,18304training rows/112exact-rational choices,and selected utility optima plus original448arrays/73216counts. Selected1792metric rows already passed independent matching;full checks and actual scenes remain pending. [Verified launch](pipeline_receipts/20261021_w57_tolerance_numeric_v1_launch.json). No new detector/model/head/API or primary target change.

Separate1s/3s selection supplement is fully checked and sampled scenes actually inspected. Independent checks cover127165cutsets at both tolerances,all292864query/config rows,18304training rankings/112exact-rational choices,and552selected utility optima (maxgap4.441e-16),plus exact448baseline arrays/73216count rows/64old controls. [Verified supplement](diagnostics/20261021_w57_tolerance_selection_v1/README.md):main3s-trained F159.7436%versus original1s-trained policy rescored at3s60.1793%,no gain. Actual heating-wok scene shows a nominal loss whose old3s assignment is ambiguous;rice142.5s scene shows a certain saved3s gain. No new feature experiment,completed-run count increase,GT change,model/head/API or independent-final-data claim. Primary1s85%unmet;historical observed1speak53.6408%unchanged.


Published tolerance-selection strata now cover1792selected rows,5376frequency rows,168density/168frequency summaries and28paired descriptive comparisons. At1s-main,sparse videos have93predictions/71GTcuts(131.0%),dense103/160(64.4%):over/under segmentation relative to unchanged human detail. Recall across exact-string frequency bins51.40%/43.14%/48.10%is not monotonically increasing. At3s,2-4frequency-group matching recall can range45.10%-60.78%,so attribution becomes more ambiguous. Main3s-reselection F1difference-0.4357pp has descriptive22-group interval[-2.2727,+0.9217]pp;no clear improvement. [Interpretation](diagnostics/20261021_tolerance_selection_strata_v1/interpretation.md) and shared vector plot checked from actual PNG preview. No new detector/model/head/API,GT changes or85%claim.


Prospective active/quiet/paired/content temporal inputs are now frozen before W58metrics:8profile/contrast forms x3half-widths(0.5/1/2s),shared128raw normalizers when full32-video caches are available. New loader/synthetic math check passed24arrays/230400coordinates against independent sparse integrals,maxfloat64error1.110e-16. [Scope](diagnostics/20261021_gated_temporal_synthetic_v1/README.md):synthetic only,no actual cohort adapter or detector. Full gated-feature publication and3072query+2304bank descriptor audit/384direct-distance panels remain required. No original W58source edits,GT-density quotas,new model/head/API.


Full gated-appearance input audit is actually queued behind the original gated-feature preparation supervisor. [Verified launch](pipeline_receipts/20261021_gated_appearance_inputs_chain_v1_launch.json) binds original process identity and17committed dependencies. It will independently rebuild96banks/128pools/128normalizers,5376descriptor tables(3072query+2304bank),and384direct-distance panels before input publication. Planned counts,not passed full-cohort validation. A prelaunch static dependency omission was corrected;the inadvertently attempted uncommitted launch was blocked before any audit or state creation. Both failures and exact pre-correction sources are preserved;corrected compilation/dependency coverage passed before the actual queue launched. No W58 source/replay restart,GT edits,new model/head/API.


Prospective W59gated-appearance grid is frozen before W58metrics:6068settings(6048new+20exact old controls),8active/quiet/paired/content profile/contrast forms,24feature profiles,32new restricted conditions plus old regrid. Actual grid enumeration passed;old20configuration dictionaries/IDs exact,pure-cue864counted once,newcapsNone. [Protocol](GATED_APPEARANCE_SEARCH_PROTOCOL.md). The required64timestamp controls/384candidate means/384scores/768utility optima and full detector are not yet executed;full gated feature/input publication remains mandatory. No query GT/density quotas,new model/head/API or85%claim.


Prepared W59actual producer/execution wrapper behind full gated feature/input publications. Same frozen6068grid;adapter then producer are two actual stages,with prior grid-only proof bound separately. Planned194176heldout rows/776704outer queries,3072raw curves/12288cues,2112family-selected rows plus64main. Protocol scope explicitly identifies gated signed appearance and matched content,not motion-only HOF/MBH. Source compilation/local dependency coverage passed;no W59adapter or producer was launched.

Full original classical-motion feature preparation is now complete and verified on32videos/35524frames. All14209600descriptor coordinates were independently compared during extraction;separate-process replay checks all finite/layout/time grids and96fixed original gray pairs/flows/serialized descriptors exactly. Sample float64error1.279e-13,serialization1.808e-6. [Feature-only publication](feature_sets/20261021_classical_motion_boundaries_v1/README.md) binds71metadata/log hashes and64local regenerable NPZcache files. Original W58input audit and gated-appearance derivation have actually started;detector F1/IoU still pending. No label inputs,new encoder/head/API,completed benchmark count increase or85%claim.


W59gated-appearance search dispatcher is now actually queued behind the original gated-input supervisor,with [original process/source identities verified](pipeline_receipts/20261021_wave59_gated_appearance32_dispatch_launch.json). Full feature/input publication,then64timestamp controls/384means/384scores/768independent utility optima are required before its6068-setting producer starts. It is currently waiting,not an executed detector or new F1result. Original W58input audit and gated-feature32-video derivation are progressing separately. No restarts,GT-density/count changes,new model/head/API.


Full32-video W58motion input preparation passed:9actual tests,96training banks/128source-group-excluded pools/96raw normalizers,all4032descriptor tables(779688000coordinates,maxerror1.585e-13)and288direct-distance panels(maxerror5.684e-14).1257canonical training events/3771jitter samples remain distinct;no drops or fallback banks. [Published input audit](diagnostics/20261021_motion_boundary_inputs_v1/README.md). W58actual execution has started and passed4grid/ratio tests;its committed adapter pilot is running before detector metrics. Gated-feature preparation continues separately. No labels/count/density changes,new encoder/head/API or85%claim;F1still pending.


Full gated-appearance feature preparation passed on32videos/35524native targets:active512,quiet512,paired1024,matched content512. All90941440saved coordinates independently replayed in a separate process;actual cached time grids/paired layout and active+quiet conservation checked,maxserialization error7.451e-9. [Feature-only evidence](feature_sets/20261021_motion_gated_appearance_v1/README.md),32local regenerable NPZcaches. W58actual adapter also passed64old arrays/288full-candidate means/288scores/576independent utility optima;the original producer is now verified live. Gated full-input5376-table audit is running before W59. No actual F1result,completed-run count increase,new encoder/head/API,GT edits or85%claim.


W59independent numerical checks are now queued behind its original dispatcher;[verified checker launch](pipeline_receipts/20261021_wave59_gated_appearance32_continuation_launch.json). Four planned stages cover all3072curve records/768full heldout curves/12288mean+score arrays (96training queries fully,2208training curves sampled),194176output constraints/2176selected matching rows and utility optima,48544saved training ranks/272choices/68summaries,and root/family interval matching. This is prepared/queued,not passed validation;actual scene judgments remain manual. W58continues its original producer without restart;no new F1or85%claim,new encoder/head/API or GT change.


Full gated-appearance input preparation passed on the original32videos/22groups:96banks/128query-reference pools/128raw normalizers,all5376tables(2495001600coordinates,maxerror4.780e-14),and384direct-distance panels(maxerror4.974e-14).1257canonical training events/3771jitter alternatives,no drops/fallbacks. [Full input audit](diagnostics/20261021_gated_appearance_inputs_v1/README.md). Original W59execution is verified live in its adapter/producer sequence;W58continues separately. This is completed preparation,not completed detector accuracy or85%achievement. Human labels/density/times and paid/new encoder/head calls remain unchanged/zero.



W58 is fully published: all4,556settings/145,792heldout records,four independent numerical checks and32actual sampled-frame contexts(24predeclared+8explicitly posthoc). [Interpretation](runs/20261021_wave58_motion_boundaries32/interpretation.md) and [publication gate](runs/20261021_wave58_motion_boundaries32/publication_validation.json). Main1s P52.451%,R51.074%,F151.753%(TP214,FP194,FN205),same-policy IoU53.101%;separate IoU-selected IoU58.672% withF143.206%. Posthoc HOF-profile/augmented/uniform F154.271%(TP216,FP161),same-policy IoU52.333%,is the current observed conditional point high,not independent confirmation. Fixed3s mainF162.394% does not replace1s target. Sparse videos103cuts/71GT anddense124cuts/160GT show opposing density errors;exact-string frequency recall remains nonmonotonic. All human times/density unchanged,paid/new encoder/head calls0,85%unmet. Aggregate now58completed runs/119main policy rows/364saved conditional rows;W59alone remains pending. Actual W59producer continues and the full128-panel/9,216-array multiscale fusion preparation is queued after its original independent checks. The failed overly strict float64 fusion gate and corrected scalar-math v2 are preserved separately;no fusion detector result yet.


W58 separate1s/3s training selection supplement is fully verified and published:[comparison and actual scene review](diagnostics/20261021_w58_tolerance_selection_v1/README.md). All583168outer-query/config associations and213975deduplicated cutsets independently matched at both tolerances;36448training ranks/208exact-rational choices/1231unique utility optima checked(maxgap4.441e-16). Original1457921s count rows/832selected arrays/64frozen controls exact. Main select1/eval1 F151.7533%,select1/eval3 62.3942%,select3/eval1 52.5832%,select3/eval3 63.1458%. The3s-trained policy adds44cuts(15TP+29FP)at1s evaluation. Two actual original-frame contexts show certain3s loss at29s egg addition and assignment-sensitive nominal gain at36s onion cooking;new nearby cuts there remain outside1s. Highest observed conditional1sF154.2714%unchanged;1s85%unmet. This is a descriptive saved-feature supplement,not a new completed detector/feature experiment;58completed runs remain. Human density/times and paid/new encoder/head calls unchanged/zero;W59original independent distance checks continue.


W58 tolerance-selection density/frequency supplement is complete with actual plot review:[interpretation](diagnostics/20261021_motion_tolerance_selection_strata_v1/interpretation.md). All3328selected metrics/9984frequency-video rows reconciled;312density+312frequency summaries and52paired descriptive bootstrap comparisons(10000resamples/22groups/seed90). At1s evaluation,3s-selected main microF1 rises51.7533%to52.5832%,while video-macroF1 falls50.6378%to50.1587%;unweighted density-macroF1 changes50.2503%to50.4372%. SparseF1falls43.6782%to40.0000%(TP38to36,FP65to73),denseF1rises50.7042%to53.9474%(TP72to82,FP52to62). Main paired micro difference+.8299pp has descriptive range[-.9344,+2.6280]pp;3s evaluation+.7516pp range[-1.8571,+3.6738]pp,both include0,not independent confirmation. Exact-string frequency recall and maximum-matching assignment ranges stay distinct from semantic class F1. Original PNG actually viewed,SVG-source PNG byte-identical,SVG XML valid;PNGs remain local regenerable previews. Human density unchanged;1s85%unmet;paid/new encoder/head calls0.


W59 is fully verified and pushed in d47eb166:6068configs/194176heldout/776704outer queries;4independent numerical stages and32actual sampled-frame contexts(24predeclared+8posthoc,all direct). Main1s P54.1772%,R51.0740%,F152.5799%(TP214FP181FN205),ownIoU52.3394%;predeclared pF151.4212%/s52.1290%;posthoc paired_profile/exact/uniform F153.5099%,ownIoU49.5297%,belowW58/r54.2714% observed best. Separate IoU-selected58.6717% withF143.2061% is an exact32-video old-policy replay. Fixed3s main61.4251% is tolerance sensitivity,not separately3s-trained. Sparse98cuts/71GT anddense123cuts/160GT preserve opposite density errors. Aggregate now59completed/121main/430conditional rows;actual plot inspected. Full9216array real fusion prep passed1980936coordinates(maxerror2.220e-16),not detector performance. W60actual original wrapper23800/create1792535511.759 has launched its adapter before10604-setting producer;no W60score yet. Human density/times unchanged,paid/new encoder/head calls0;primary1s85%unmet.


W60actual adapter passed before the original producer:64W42controls+64W59selected arrays exact,288full candidate fusions/2016fixed mixtures/2016independent utility optima(maxfusion1.665e-16,maxmixture2.220e-16,utilitygap0). Original10604-configuration producer29028/create1792535530.1216536 is verified live behind wrapper23800. Original independent-check supervisor25180 andpost supervisor18808 are verified live and waiting on the exact upstream processes;launch identities and closed adapter logs preserved. Planned339328heldout/1357312outer-query associations;results,independent checks andactual scene review remain pending. No restart,new encoder/head/API orhuman-label changes;1s85%unmet.


W59posthoc support audit complete:[scope and interpretation](diagnostics/20261021_w59_boundary_support_v2/interpretation.md). All4published F1policies replay exactly;1676reference assignment ranges/384support rows independently greedy/graph matched. Main positive-score pool237/419gives optimistic GT-assisted subset ceiling72.2561%,below85%even ifallFPremoved andspacing/capsignored;atleast310TPneeded. Predeclared p/s support225/229;posthoc r226. All6807anchors support404,so fixed selected scores/floors,not just missing anchors,limit these policies. Main168references have no positive nearby score,16positive-without-selected,14no-anchor,207certain hits,14assignment-sensitive. No new detector result ornewframes. Initial cp949 diagnostic failure preserved;separateUTF8v2passed withoutchanging frozenW60dependencies. W60original producer continues;59completed,primary1s85%unmet,paid0.


W60original producer completed10604configs/339328heldout/1357312outer-query associations;closed raw artifacts pushed8c1893ce,not yet a completed published detector. Original194176W59predictions exact,48544old training rows within1e-12/8choices exact asserted by producer;independent checks remain separate. Provisional main1sF152.2589%(TP214FP186FN205,400cuts),ownIoU51.5500%;separateIoU-selected58.5624% withF144.2105%(273TP543FP);posthoc conditional point high paired-profile-median-augmented-proposalsF153.8562%(206TP140FP),ownIoU51.2196%,belowprior54.2714%. Extra8case supervisor31548 is actually queued behind original main analysis. Independent full fusion audit already passed2304records/9216arrays/128panels/1980936coordinates,all9216real-prep arrays exact,maxscalarerror2.220e-16. Prediction/selection/interval checks andactual32scene contexts remain pending;no accuracy or85%completion claim. Human times/density unchanged,new encoder/head/API0.


W60fully published and pushed03033f1e:10604configs/339328heldout/1357312outer-query associations;4independent numerical stages and32actual original-frame contexts(all direct,24standard20distinct+8posthoc7distinct),4plots4DOMchecks,213bound artifacts. Main1sP53.5%R51.0740%F152.2589%(TP214FP186FN205,400cuts),ownIoU51.5500%;predeclared maximum-both pF153.1792%(230TP216FP)/median-both s51.5775%(188TP122FP). Posthoc paired-profile-median-augmented-proposals rF153.8562%(206TP140FP),ownIoU51.2196%,belowW58/r54.2714%. SeparateIoU-selected58.5624%withF144.2105%;restrictedIoU59.1433%withownF147.1631%belowpriorW55/r60.3761%. Fixed3s mainF162.2711%doesnotreplace1starget. All194176oldW59arrays+metric rows exact,48544oldtrainingrows/8choiceschecked;6784selectedmatches/6738uniqueutilityoptima,84832ranks848choices212summaries,full9216fusionarrays/1980936coordinatespassed. Main sparse93cuts/71GT,dense118cuts/160GT;middle189cuts/188GTbutF150.3979%,so matching count alone doesnotgive correcttiming. Aggregate60completed/123main/640conditional rows;actual plot reviewed,no detector currently running. Human labels/times/density unchanged;newencoder/head/API0;primary85%unmet.

Next local-score prominence arithmetic preparation is complete and pushed da00b828:[actual4heldout-panel pilot](diagnostics/20261021_local_score_prominence_real_v1/README.md). Synthetic60transforms180arrays3600totalcoordinates(maxerror1.110e-16),10invalidinputrejections,constant/tiny-noise andtime-cell splitting invariants. Actual384publishedW59scorearrays produce1152transforms3456totalarrays;156384score/469152totalcoordinates independently checked(maxerror2.220e-16),notall128querypanels. W36local percentile methods remain prior art;newcandidateuses time-weightedmedian/MAD with0.025amplitudefloor and2/5/10scontext. No newdetectoraccuracy,encoder/head/API,GTchange or85%claim. Actual benchmark integration/train-onlyselection andcompletechecks/reviewremain ahead.


W61matched local-score calibration search is now actually running in separatev2:9740settings with1944matched settings each for raw,legacy W36local10rank,andtime-weighted prominence at2/5/10s,plus2exact W60automatic controls/18regrids. Actual grid/adapter passed64selected timestamp replays/1440full transforms/4320mixtures/4320independent utility optima(maxtransform/mix1.110e-16,maxgap7.105e-15),sourcesba3911b2. Original first launch failed at startup:it incorrectly read score_archive_run fromW60config rather than newconfig/top-level source receipt. No archive/model construction,protocol or metric evaluation occurred;closed failure logs andpartial folder are preserved indc4cad89. Separatev2sources78f5a6c4andactual published-source schema preflighta381fb91fix onlythe archive lookup andassert identity;negative mismatch/missing cases rejected. Original v2wrapper18748/create1792538457.303582 andproducer19448/create1792538459.9441204areverified live,actual executioncommit a381fb91. Initial protocol/9740configuration identities bind theoriginal grid;the first10query panels completed withoutstderr. Planned311680heldout/1246720outer-query outputs,448selected rows/77920ranks/56choices/14summaries and36864derived arrays. Full independent verification andscene review remain ahead;no W61score or85%claim. Human labels/times/density unchanged,newencoder/head/API0.

Aggregate reporting now distinguishes explicit stopped execution failures from actual pending jobs. Four integrity fixtures passed(pending,failed despite provisional numericgreen,contradictory published status rejected,invalid failure marker rejected). Actual60completed/123main/640conditional rows unchanged;one stopped W61startup failure listed separately fromone pendingW61v2. Plot PNG/SVG bytes exactly matchthealready inspected W60aggregate. This schema repair does not erase failure history or counta failed attempt as completed.


W61v2original independent verification is actually queued after the exact original wrapper18748:checker19768/create1792539295.236072,source4206f561 andpassed plan/schema preflightfed29035. [Verification scope](LOCAL_PROMINENCE_VERIFICATION_PROTOCOL.md) freezes4stages:all9216records/36864derived arrays/128panels/7923744scorecoordinates;311680outputconstraints,448selected graphmatching rows anduniqueutility optima;64oldW60selected timestamps exact/64metricrows within1e-12(notfulloldgrid);77920storedtrainingranks56choices14summaries;64main/384familyindependent interval rows. Actual published-source schema/config and4terminal-state refusal fixtures passed;that ispreparation,notpassedpostrun numeric validation. Supervisor bindsunchanged preparation/schema/failure/sourcehashes andclosedoriginal producerlogs;no automaticretry oroverwrittenoutput. Original v2producer continues withoutstderr;actual source/detector results andscene review stillpending. Human times/density unchanged;newencoder/head/API0;60completed,1preservedfailedstartup,1pendingdetector;primary1s85%unmet.
