"""Case observations and failed gate hypothesis, preserving all earlier reports."""
from pathlib import Path
import json
import hashlib
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
C=H/'runs/case_diagnostic_v1';G=H/'runs/persistence_gate_v1'
account=read(C/'summary.json');cases=read(C/'cases.json');review=read(C/'visual_review.json');policies=read(G/'all_policy_aggregate.json');gate=read(G/'results.json');folds=read(G/'folds.json')
addendum={'recorded_at':datetime.now(timezone.utc).isoformat(),'recorded_after_execution':True,'method_metadata_version':'1.0','requested_run':'persistence_gate_v1',
 'fallback_parent_id':'paper_rescue_v1','parent_artifact_path':'runs/paper_rescue_v1/results.json','parent_artifact_hash':sha(H/'runs/paper_rescue_v1/results.json'),
 'selection_reason':'all6folds had zero rules satisfying fit precision+2pp and recall>=fixedMobile; derived after execution from preserved all_options',
 'raw_fallback_parent_id':'not explicitly recorded in original gate protocol/folds; original fields remain absent, not retroactively filled',
 'verification_artifact':'verification_gate.json','verification_sha256':sha(H/'verification_gate.json')}
dump(G/'fallback_lineage_addendum.json',addendum)
summary={'at':datetime.now(timezone.utc).isoformat(),'round_status':'COMPLETE','research_complete':False,'promotion_allowed':False,
 'case_scope':{'cases':22,'frames':110,'unique_video_time_pairs':len({(c['id'],c['time_s']) for c in cases}),'hydrated_videos':8,'cache_only_videos':8,'continuous_video_viewed':False},
 'accounting':account,'gate_result':gate['micro']['3'],'gate_hypothesis_supported':False,'selected_policy':'parent ungated fallback for all6folds',
 'verification':['verification_gate.json','verification_gate_signal.json'],'next_hypothesis':'fresh frozen video backbone vs matched-frame2D control on hydrated8; separate run and score denominator',
 'outputs':['case_report.md','case_report.html','runs/case_diagnostic_v1/visual_review.json','runs/persistence_gate_v1/fallback_lineage_addendum.json']}
dump(H/'summary_case.json',summary)
manifest=[]
for folder in (C,G):
 for p in sorted(folder.rglob('*')):
  if p.is_file():manifest.append({'path':str(p.relative_to(H)).replace('\\','/'),'sha256':sha(p),'bytes':p.stat().st_size})
dump(H/'artifact_manifest_case.json',manifest)
rows='\n'.join(f"| {g} |8|{a['added_predictions_s']}|{a['added_matched_s']}/{a['added_unmatched_s']}|{a['existing_pred_became_unmatched_s']}|{a['newly_matched_reference_s']}|{a['remaining_fn_s']}|" for g,a in account.items() if isinstance(a,dict))
options='\n'.join(f"| {'무gate 부모' if p['gate'] is None else p['gate']['kind']+' q'+str(p['gate']['q'])} |{p['micro']['3']['precision']*100:.2f}|{p['micro']['3']['recall']*100:.2f}|{p['micro']['3']['f1']*100:.2f}|{p['micro']['3']['tp']}/{p['micro']['3']['fp']}/{p['micro']['3']['fn']}|1회 ·6그룹; 선택 전 결과 보존|" for p in policies)
foldtable='\n'.join(f"|{f['held_group']}|{len(f['fit_ids'])}/{len(f['held_ids'])}|{f['ungated_fit_metric']['precision']*100:.2f}|{f['fixed_mobile_fit_metric']['recall']*100:.2f}|0/6|무gate 부모|" for f in folds)
case_rows='\n'.join(f"|{c['case_id']}|{c['oid']}|{c['kind']} {c['time_s']:.3f}s|{c['review_path']}|" for c in cases)
observations='\n\n'.join(f"### {c['case_id']} · {c['kind']} · {c['time_s']:.3f}초\n\n![{c['case_id']}의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/{c['case_id']}.jpg)\n\n{next(r['observed'] for r in review['observations'] if r['case_id']==c['case_id'])}\n\n[큰 이미지 원본](runs/case_diagnostic_v1/frames/{c['case_id']}.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다." for c in cases)
svg=(H/'figures/method_flow.svg').read_text('utf-8').replace('논문 검토와 TSM 보충 실험','실제 사례와 지속성 가설 검증')
for a,b in [('원문·중복 검토','매칭 변화 분해'),('UBoCo 방법·RTP 읽기','52추가 · 22매칭 · 30FP'),('TW-FINCH·FlowGEBD 보류','기존1개 재배정 → FP+31'),('동일 novelty 비교','실제 원본 사례 확인'),('local peak / 재귀 파서','8편 ·22사례 ·110정지화면'),('학습 없는 12조건','cache8편 시각 원인 미확인'),('기존 예측 유지·보충','지속성·활동 변화 gate'),('3초 밖 후보 / fit 선택','6조건 ·fit-only quantile'),('기준선 fallback 포함','±6초 미래문맥·추가지연'),('개발 F1 증가 관측','조건 미충족 fallback'),('F1 50.26 → 52.23','gate 가설 지지 없음'),('FP +31 · 운영 승격 없음','다른 표현 가설로 전환')]:svg=svg.replace(a,b)
(H/'figures/case_flow.svg').write_text(svg,encoding='utf-8')
text=f'''# 실제 오탐을 보고 지속성 gate로 정밀도를 높일 수 있는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 사례·gate 회차 완료, 가설 미지지 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1 |
| 질문 | 보충 오탐의 일부를 지속 상태·활동 변화 신호로 거를 수 있는가 |
| 대상 | 기존 개발16편 ·302 reviewed:true 구간 ·286경계; 원본가용8편22사례110정지화면 |
| 정답 성격 | B 개인 사람 검수 ·human_reviewed_personal; 에이전트 시각 관찰은 별도 진단이며 사람 정답 아님 |
| 평가 층 | 시간 경계 위치와 수치 매칭 변화 · 영상 원인 표본 관찰 |
| 판독 주체 | 기존 고정 MobileNet+TSM 보충; 새 gate는 고정 특징의 자체 규칙; 정지화면은 assistant 시각 관찰 |
| 매칭 · 허용 오차 | 기존 최대개수 일대일±1/3/5초, 주 지표±3초 · Hungarian 검산 |
| 예산 | 영상당 첫 추가미매칭2/추가매칭1/FN1 사례,각5frame; gate6조건×6fold; 외부 판독0/학습0 |
| 기준선 · 상한 | 무gate 보충 F1 52.228%; 새 gate의 조건미충족 fallback은 이 부모 그대로 |
| 개발 · 평가 분할 | 이미 노출된 개발16; known5/unknown11편 한그룹 LOGO; fit에서만 quantile/선택; 최종 봉인 |
| 코드 · 자료 | 로컬 미커밋 작업본; case_diagnostic.py/persistence_gate.py와 source snapshots·protocol SHA; artifact_manifest_case.json |
| 모델 · 비용 | API/agy/RunPod0 ·새 라벨학습0 ·실제 원본 byte8/포인터8 구분 |

![매칭과 실제 사례를 나눠 보는 흐름](figures/case_flow.svg)

**그림1.** 영상 관찰은22사례110정지화면에 한하며 연속 영상이나 미복원8편의 내용 검증이 아니다.

## 요약

쉽게 말하면: FP가31개 늘었다는 숫자는 새로 생긴 오탐31개 목록과 같지 않았다. 가용 원본의 작은 표본을 보고 일시 움직임을 거르는 규칙을6개 시험했지만, fit 조건을 통과한 규칙이 없어 기존 무gate 결과를 유지했다. gate가 성능을 높였다고 해석하지 않고 다른 영상 표현 가설로 전환한다.

## 1. 질문과 범위

지속 자동개선 지시로 [이전 보충 회차](method_report.html) 이후 새 진단을 시작했다. 원본·개별 체크박스·CSV·기존 run을 수정하지 않았다. 실제 화면의 일부가 원인 가설을 뒷받침할 수 있는지 점검하고 사전 고정한6조건만 평가했다. 실패한 가설의 임계값을 계속 늘리지 않았다.

## 2. 정답 자료

302구간의 개별 reviewed:true·CSV/review/audit/특징SHA·mask를 다시 확인했다. 실제 byte가 없는8개 포인터 원본을 일괄 내려받지 않았고 그 영상 내용의 원인은 unknown이다. 포인터 상태와 출처 미상은 서로 다른 속성이다. 라벨이 있는16편과 실제 byte가 있는8편은 구분한다. 원본가용 그룹8편에서도 일부 정지화면만 보았으며22사례 중 case004/005는 같은 영상·10초 부근을 서로 다른 매칭 진단으로 다시 보여준다. 고유 영상/시각 조합은21개이므로 독립22annotation으로 세지 않는다.

## 3. 방법과 비교 대상

순증 TP21/FP31과52추가 예측을 분리했다. 추가22개가 매칭,30개가 미매칭이며 기존 예측1개가 새 미매칭으로 재배정됐다. maximum-cardinality greedy가 어느 가까운 참조를 짝짓느냐가 달라질 수 있어 added-matched22와 새로 복구한 reference21은 다르다.

영상별 첫 added-unmatched2/added-matched1/remaining-FN1을 고정해 각±4/±2/0초 다섯 장을 추출했다. requested time과 OpenCV reported position을 따로 남겼다. 최대 차이는0.014734초이지만 디코더 보고값과 요청값의 차이이며 정확한 원본 PTS 독립 검증을 뜻하지 않는다. clipedge에서는 요청이 clamp돼 중복 장이 있을 수 있다.

[EfficientGEBD 원문](https://arxiv.org/html/2407.12622v1)의2.2.2/2.2.3은 시간 차분과 appearance 정보를 함께 다루는 동기를, [FlowGEBD 원문](https://arxiv.org/html/2404.18935v1)의3.2/3.3은 광류 기반 움직임과 후보 결합의 근거를 제공한다. 이들은 논문 주장이다. 우리 신호는 광류가 아닌45차분의 L2크기 proxy이며 DiffMixer/FlowGEBD 재현이 아니다. 기존 [선행 검토](../../../research/papers/efficient_gebd_compressed/review.md)를 중복 확인했고 이번 선택 절의 시각사례와 연결한 [후속 검토](../../../research/papers/2024_efficientgebd/review.html)를 남겼다.

자체 gate는 t−6..t−3초와 t+3..t+6초의 mean embedding cosine거리, median 차분활동의 절대 변화/합을 쓴다. 각구간 최소3관측과 전체12초 검수coverage가 필요하다. persistence quantile25/50/75, motion50/75, 둘중하나50의6개다. thresholds는 outer-fit 추가후보만으로 계산한다. 원래MobileNet 예측은 전부 보존하고 rescue 추가 후보에만 gate를 적용한다.

## 4. 측정 방법

outer별로 그 그룹을 제외해 정한 부모 parser조건을 동일fit/held에 다시 적용했다. 다른outer의 OOF fit예측을 섞어 outer정보가 돌아오게 하지 않았다. fitP가 무gatefitP보다2pp이상 높고 fitR이 fixedMobilefitR 이상인 규칙 중 precision/F1/recall/고정순서로 고른다. 조건이 없으면 무gate부모로 fallback한다. outer점수를 보고 선택을 바꾸지 않았다.

사전 반증 조건은 pooled held P가 무gate보다2pp 이상 높고 R이 기존fixedMobile 이상일 때만 가설을 지지하는 것이다.286경계와 짧은경계126개를 모두 유지한다. gate는 미래6초와 계산시간이 더 필요한 offline 방식이며 스트리밍 지연을 보장하지 않는다.

## 5. 결과

| 범위 | 편 | 추가예측 | 추가매칭/미매칭 | 기존예측 미매칭 전환 | 새 참조복구 | 남은 FN |
|---|---:|---:|---|---:|---:|---:|
{rows}

전체52추가/22매칭/30미매칭,기존1개 재배정,새 참조21복구,FN75다. 더 구체적인 OID·라벨·시각은 accounting.json에 보존했다.

| gate정책(고정조건 전체) | P (%) | R (%) | F1 (%) | TP/FP/FN | 반복 수 · 범위 |
|---|---:|---:|---:|---|---|
{options}

위 held 전체정책 점수 중 좋아 보이는 하나를 사후 선택하지 않았다. 사전 선택 절차는6fold 모두 feasible0이라 부모를 반환했고 최종211/311/75,P40.421/R73.776/F52.228%,짧은누락50/126으로 부모와 동일하다. 이는 **gate 개선이 아니다**. 일부 고정gate의 pooledF1이 미세하게 달라도 사전 fit조건을 통과한 선택결과가 아니며 통계적 유의를 측정하지 않았다.

| 제외그룹 | fit/held 편 | 부모fitP (%) | 필요한 최소fitR (%) | feasible/규칙 | 실제 선택 |
|---|---:|---:|---:|---|---|
{foldtable}

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 관측과 해석 경계 |
|---|---|---|
| case002/003/006/017/020 | 판독 오류 | 같은 넓은 검수구간 안에서 젓거나 음식배치가 변한다. 이 표본에서만 관측한 것이며 모든FP 원인으로 확대하지 않음 |
| case014 대 case016 | 정답 모호 | 둘 다 주걱이 들어와 젓기 시작처럼 보이지만 하나는참조전환,하나는긴라벨내부다.5장만으로 라벨오류를 확정/수정하지 않음 |
| case004/005 | 매칭 규칙 |10.01초 추가예측이 matched이면서10초reference가FN일 수 있다. 인접한5/8/10초에대한1:1배정과 의미판독을 분리 |
| case012 | 관측 안 함 | 검수 Adding sauce 부근이지만 다섯 장에서 투입 순간을 확정 못함 |
| case009/010/022 | 신호 무반응 | 화구제어/짧은기름·계란단계가 보이지만1fps와참조세밀도의한계 가설; 연속내용 원인확정 아님 |
| gate 전fold fallback | 기타 | 지연신호가 거른TP와FP가 섞이고fit의P/R조건 미충족. opticalflow/학습모델 성능을 반증한 것은 아님 |

## 7. 다음 단계에 주는 것

같은 지속성 임계값을 더 늘리는 안은 기각한다. 작은검수head 재학습도 앞선 과적합 근거가 있어 즉시 반복하지 않는다. 다음 비교가설은 이미지 한장의 특징에 단순 시간규칙을 얹는 대신, 사전학습된 영상표현이 움직임과appearance를 함께 구별하는지 확인하는 것이다. 원문 EfficientGEBD의video-domain 동기와 연결하되 다른 R3D18을 쓰므로 재현이라고 부르지 않는다.

가용8편만 별도 고정해 동일8편baseline/rescue를 다시 계산하고, 같은 RGB clip의2D 평균표현 대조를 둔다.16편점수·1fps캐시 비용과 섞지 않는다. 실제 smoke와 실패/새run의 범위는 video_encoder_smoke_v1 및 video_compare_v1/v2 protocol/source에서 확인한다. 최종자료·라벨·체크는 그대로다.

Spring에는 frame_exported와 agent_visual_reviewed를 다른 receipt로 전달했다. 원본 completion.visualfalse는 당시 export상태로 보존하고 후속 시각관찰22/110 event로 연결했다. fallback의명시ID가과거protocol에없었던점은 unknown으로두고 fallback_lineage_addendum에사후해석/부모hash/기록시각을남겼다. 새 DB컬럼 필요성을 주장하지 않았다.

## 8. 한계

22사례110정지화면·고유21시각이고 연속영상/8포인터영상은 확인하지 않았다.시각관찰은assistant 추정이며 human_reviewed 참조가 아니다. source미상11편의실제독립성·known간중복도미확인이다.기노출개발에여러가설을썼고fit선택은in-sample이라독립일반화·채택·유의성을주장하지않는다.

원래1fps입력·참조문구세밀도·근접경계배정·새gate의±6초 문맥이 결과에 함께 작용한다.프레임몇장으로 모델전체의실패원인이나라벨오류를단정하지않는다.커밋pushMR·운영승격·최종평가·전체복구검증은없다.

## 9. 재현

기존CUDA환경에서 case_diagnostic.py에새runID를주면export를만든다. record_visual_review.py의관찰은현재22개이미지에대한기록이며새export를사람검수처럼자동승격하지않는다. persistence_gate.py는고정부모/관찰해시를기록하고동일ID를거절한다. verify_gate.py는Hungarian으로7옵션×6fold의fit/held×3tol,fitquantile 재계산·그룹분리·fallback·22이미지hash를PASS했다. verify_gate_signal.py는상수/지속변화/center transient/활동변화/clipedge/annotationgap의합성6조건을PASS했다.이는실제영상품질이나논문재현검증을대신하지않는다.

정확한근거는 [visual_review.json](runs/case_diagnostic_v1/visual_review.json), [verification_gate.json](verification_gate.json), [artifact_manifest_case.json](artifact_manifest_case.json)이다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
|2026-10-26|순증과추가예측/배정변화분리|FP+31을31개새예측으로잘못해석하지않음|
|2026-10-26|22사례export와assistant시각관찰별도영수증|체크플래그·원본completion불변|
|2026-10-26|사후fallback lineage addendum|당시없던ID를실행시점필드로소급하지않음|
|2026-10-26|6규칙미지지후표현가설전환|outer최상위재선택·같은threshold무의미확대안함|

### 사례 전체의 식별자

| 사례 | 전체 OID | 종류·시각 | 사람 검수 JSON 경로 |
|---|---|---|---|
{case_rows}

### 본 에이전트가 확인한 정지화면과 관찰

왼쪽부터 requested t−4/−2/0/+2/+4초다.각캡션은당시관찰이며영상전체원인/사람검수추가가아니다.

{observations}
'''
(H/'case_report.md').write_text(text,encoding='utf-8')
paper=R/'research/papers/2024_efficientgebd';paper.mkdir(parents=True,exist_ok=True)
rel='../../../'+str(H.relative_to(R)).replace('\\','/')
reviewtext=f'''# EfficientGEBD의 시간 표현을 현재 오탐 개선에 어떻게 연결할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 선행 검토 확인 후 선택 절 후속 검토 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1; 선행검토 -101 |
| 질문 | 이미지 특징 proxy gate가 실패한 뒤 다른 표현을 시험할 근거가 있는가 |
| 대상 | EfficientGEBD 선택 본문절과 로컬 개발16편 gate진단 |
| 정답 성격 | B 개인 사람 검수 ·human_reviewed_personal; 원논문 참조와 별도 |
| 평가 층 | 시간 경계; 논문주장·해석·로컬실측분리 |
| 판독 주체 | 고정 MobileNet 특징과자체gate; 원문모델 미실행 |
| 매칭 · 허용 오차 | 로컬 최대개수1:1±1/3/5초; 원문 상대거리와다름 |
| 예산 | 원문선택절검토/로컬6gate×6fold; 유료호출0 |
| 기준선 · 상한 | 무gate 보충; 원문수치우리상한아님 |
| 개발 · 평가 분할 | 기노출개발16 LOGO,최종평가봉인 |
| 코드 · 자료 | {rel}/case_report.html 및protocol/source SHA;로컬미커밋 |

![사례에서표현가설까지]({rel}/figures/case_flow.svg)

그림1. 원문모델도가아니라이번로컬사례진단과가설전환흐름이다.

## 요약

쉽게 말하면: 원문은 시간 차분과appearance의결합,영상영역표현의필요성을논의한다. 우리지속성proxy gate는개선조건을통과하지못했으므로threshold확대대신다른사전학습표현의한정비교를다음가설로삼았다. 원문실측을재현한것은아니다.

## 1. 질문과 범위

Ziwei Zheng, Zechuan Zhang, Yulin Wang, Shiji Song, Gao Huang, Le Yang. Rethinking the Architecture Design for Efficient Generic Event Boundary Detection. ACM MM2024. [원문](https://arxiv.org/html/2407.12622v1), [공식코드](https://github.com/Ziwei-Zheng/EfficientGEBD).이번에는초록/2.1학습설정/2.2.2/2.2.3/선택2.3을읽었고공식모델을실행하지않았다. 기존 [선행검토](../efficient_gebd_compressed/review.md)는보존했다.

## 2. 정답 자료

논문의Kinetics-GEBD/TAPOS와로컬사람개발16편은다르다.우리참조는개별reviewed:true302구간의286경계다. 원문지표/분할/속도를우리초단위매칭이나노트북속도로바꾸어표시하지않는다.

## 3. 방법과 비교 대상

원문은시간차분과원래appearance를사용하는DiffMixer,global-local결합,이미지backbone의시간모델링한계를검토한다.우리는그동기만참고한차분활동/지연embedding gate를시험했으며원문학습architecture재현이아니다. 영상backbone R3D18도CSN기반원문모델과다른후속실험이다.

## 4. 측정 방법

로컬gate는기존예측유지/추가후보만filter,6규칙/6sourcefold,fit-onlyquantile/P+2pp및recall제약을고정했다.outer점수로재선택하지않았다.미래±6초offline조건이다.

## 5. 결과

| 자체실험 | P/R/F1±3초 (%) | 반복 수 · 범위 |
|---|---|---|
|무gate부모|40.421/73.776/52.228|1회·개발16|
|사전선택gate절차|40.421/73.776/52.228|6fold모두무gatefallback|

원문결과가아니며gate개선도아니다. 자세한모든규칙의점수·관찰이미지는 [로컬사례보고서]({rel}/case_report.html)에있다.

## 6. 무엇을 놓쳤나

원인분류기타:표현·학습자료·시각모달리티가달라우리gate실패로EfficientGEBD를반증할수없다.판독오류:정지화면에서젓기시작이실제참조전환/넓은라벨내부모두에나타났다.부분관측을전체실패원인으로확정하지않는다.

## 7. 다음 단계에 주는 것

새가설은사전학습영상표현대동일RGB창2D표현의가용8편한정비교다.각각의모델·샘플링·crop·사전학습차이를기록하고puretemporal효과라고단정하지않는다.다운로드/추출/모델smoke와품질완료는별도상태다.

## 8. 한계

선택절검토이고공식코드/전체부록검증이아니다.로컬case22/110은assistant관찰이며humanreference를늘리지않는다. 최종평가·운영채택은없다.

## 9. 재현

[gate검산]({rel}/verification_gate.json), [manifest]({rel}/artifact_manifest_case.json)에소스/결과/원본시각관찰을연결했다.원문재현환경을구축한것은아니다.

## 10. 정정 이력

2026-10-26:기존-101검토를확인한후현재gate사례와후속표현가설을연결해작성했다. 이전초록검토와이번읽은절을구분하고원문수치를새실측으로복사하지않았다.
'''
(paper/'review.md').write_text(reviewtext,encoding='utf-8')
print('CASE_REPORT_WRITTEN',len(cases))
