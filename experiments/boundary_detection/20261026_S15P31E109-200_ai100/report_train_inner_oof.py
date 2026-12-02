"""Report groupedtrain OOF as selection evidence,not an independent outer result."""
from pathlib import Path
from datetime import datetime,timezone
import json,re
H=Path(__file__).resolve().parent;P=H/'runs/train_inner_oof_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/train_inner_oof_verification_v1/verification.json')['status']=='PASS';table=read(P/'inner_candidate_table.json');selection=read(P/'inner_selection_freeze.json');training=read(P/'training_receipts.json');done=read(P/'completion.json')
header='''# 검증19를 다시 고르지 않고 학습 원본 내부에서 후보를 고를 수 있는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · train내부OOF 선택·검산완료·outer신규평가0 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 학습원본내부3fold에서순수선형/tree후보를고르고기존검증그리드를늘리지않을수있는가 |
| 대상 | train106클립77원본·point-valid4427참조·native38374표본 |
| 정답 성격 | 사용승인AI100기준·AI생성/reviewed:false보존·출처/상태는품질등급·자동가중아님 |
| 평가 층 | 경계후보위치·AI100기준일치도·학습원본내부선택 |
| 판독 주체 | foldFIT만학습한순수18D선형/CPUtree·기존보호예측혼합0 |
| 매칭 · 허용 오차 | 최대개수일대일±1·3·5초·내부선택3초 |
| 예산 | 원본3fold×선형3/tree3=18CPU모델·inner30설정·outer새설정0 |
| 기준선 · 상한 | 순수선형OOF최고를내부기준·동일native지원·train완화상한95.93% |
| 비교 기준 | 같은train참조4427/동일native지원·기존val19성과와직접우열비교하지않음 |
| 개발 · 평가 분할 | train77원본26/26/25·각held원본새학습배제·OOF도선택용 |
| 코드 · 자료 | fit전182ba4f30617eabbda5f6b66de008772517b0a7a · train_inner_oof_freeze.json |
| 모델 · 비용 | CPU4threads·18모델·GPU초기화/encoder/decode/API/paid/서버변경0 |

'''
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>학습 원본 내부의 OOF 선택</title><desc>77학습원본을세그룹으로묶고각held원본을학습에서빼서점수를만든다. 내부후보선택만하고새검증19평가는하지않는다.</desc>']
for k,(a,b) in enumerate([('train77원본 고정분할','26 / 26 / 25 · clip묶음'),('각 held원본 학습 제외','foldFIT 정규화·bins·가중치'),('순수 새모델 OOF합성','18CPU모델 · 기존보호예측0'),('inner30설정 후보고정','outer19 새평가0 · 운영미채택')],1):
 x=10+(k-1)*280;svg.append(f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+125}" y="72" text-anchor="middle" font-size="17">{a}</text><text x="{x+125}" y="108" text-anchor="middle" font-size="14">{b}</text></g>')
svg.append('</svg>');(H/'figures/train_inner_oof_flow.svg').write_text(''.join(svg),encoding='utf-8')
body='''![학습원본 내부OOF선택](figures/train_inner_oof_flow.svg)

**그림 1.** 새모델이자기가학습하지않은원본을예측한점수로내부선택합니다. 이미발생한검증19노출을지우거나OOF선택점수를최종성능으로부르지않습니다.

## 요약

**쉽게 말하면:** 학습영상원본을세묶음으로나누고한묶음씩빼서선형/트리를학습했습니다. 트리의F1만조금높은설정이있었지만선형의정밀도·재현율을함께지키지못해선형λ.01/임계값.5를내부후보로고정했습니다. 이회차에서검증19를다시평가하지않았습니다.

## 1. 질문과 범위

검증19반복그리드120회와작은선택여유의민감도를보존하고새선택절차로분리했습니다. train77원본을seed200·OID정렬후26/26/25분할,원본의모든clip은같은fold입니다. 3fold×선형3L2/tree3leaf=18CPU모델의held점수를합쳐inner30설정을선택합니다.

## 2. 정답 자료

AI100은사용자가명시승인한학습·검증기준입니다. reviewed:false와AI출처를보존합니다. human_reviewed/ai_generated는출처·상태이지품질등급이나자동가중이아닙니다. 사용자가기존16개라벨기준의일관성문제도지적했으며16을유일정답/자동우선으로쓰지않습니다. 기준·버전·일관성·실측으로판단합니다. 이번positive/sampleweight는학습target불균형에서계산한값으로human/AI구분가중이아닙니다. 이정정만으로기존분할/가중치를바꾸지않았습니다.

train106클립77원본·참조4427·native38374행입니다. 특징container에는125배열목록이있지만train106만decompress했습니다. 검증19배열/target/score/metric조립0·과거4특성/target/score/fit/평가0입니다. 공용allocation/guardmetadata전체읽기와구분합니다. 원본별분할은독립주방·제작자증명이아니며공식최종6 registry는미확인입니다.

## 3. 방법과 비교 대상

선형18D는foldFIT mean/std·positiveweight만사용하고600CPUAdamsteps·lr.03·L2 .001/.01/.1·seed200입니다. 트리는foldFIT bins/표본가중만사용하며leaf7/15/31·각200트리·lr.05·minleaf64·L2=1·early_stopping=False입니다. 선형BCE와tree가중MSE는동일손실ablation이아니고두모델계열비교입니다.

특성은기존raw18D이며TCNscore/그미분을입력에서제외한기존cache입니다. 순수새모델peak/NMS3를native i-4..i+3에서평가하고train전체를봤을수있는기존common/linear보호예측은섞지않았습니다. 새모델과그정규화가held원본의라벨로fit되지않는범위의OOF입니다.

## 4. 측정 방법

각원본은각모델설정의heldscore에정확히한번들어갑니다. 선형3L2×5threshold15개중OOF F3최고,낮은FP/강한L2/높은threshold순을내부기준으로고릅니다. tree15개는그선형이상P/R+엄격F상승필수, F/FP/적은leaf/높은threshold순입니다. 없으면bestlinear내부후보입니다. threshold는.2/.35/.5/.65/.8고정이며참조4427전체가FN분모입니다.

이OOF도hyperparameter선택에사용했으므로편향없는최종평가가아닙니다. 기존outer검증19노출120회는그대로기록하고이번inner30과구분합니다. 이번은outer새평가/refit/운영교체없음입니다.

## 5. 결과

내부선형λ.01/threshold.5=2583TP1747FP1844FN P59.65/R58.35/F58.99%입니다. tree의P/R동시유지·F상승설정은0개로새tree선택없음이며선형을내부후보로고정했습니다. tree관찰최고leaf15/.5는2758TP2127FP1669FN P56.46/R62.30/F59.24%로정밀도조건미달입니다. 기존val19정책점수와다른자료·순수모델절차이므로숫자를직접우열비교하지않습니다.

| kind | parameter | threshold | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---|---|---:|---:|---:|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['kind']} | {x['parameter']} | {x['threshold']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 1개OOF합성·train106 |\n"
body+='''
| fold | 배정FIT원본 | native실제FIT원본 | FIT clip | native FIT행 | held원본 | held clip |
|---|---:|---:|---:|---:|---:|---:|
'''
for fold in range(3):
 f=read(P/f'fold{fold}/split_receipt.json');body+=f"| {fold} | {len(f['fit_originals'])} | {len(f['active_fit_originals'])} | {len(f['fit_ids'])} | {f['fit_native_rows']} | {len(f['held_originals'])} | {len(f['held_ids'])} |\n"
body+=f'''
18모델fit wall합:선형9개{sum(x['fit_wall_s'] for x in training if x['kind']=='linear'):.3f}초·tree9개{sum(x['fit_wall_s'] for x in training if x['kind']=='tree'):.3f}초. 실행본문wall{done['wall_s']:.3f}초이며GPU초기화0·encoder/decode0입니다. 서로다른모델복잡도/손실/학습행의local실측으로모든CPU/GPU속도우열을뜻하지않습니다.

## 6. 무엇을 놓쳤나 (사례)

tree는더많은참조를맞추는설정에서FP도늘었고선형P/R동시조건을넘지못했습니다. 새시각사례나검증19조건을사후추가하지않았습니다. 라벨출처만으로오류원인을판정하지않고기준/버전/일관성과별도로해석해야합니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 내부고정후보하나만train전체에refit한뒤별도동결protocol로이미노출한검증19에단일audit할수있습니다. 단일audit도새독립최종평가는아니며이번회차에는실행하지않았습니다. 후속실패후검증threshold그리드를늘리지않는조건이필요합니다.

## 8. 한계

그룹OOF는새learner의held원본배제를보장하는범위이며이전120outer노출/가설선택의적응성을지우지않습니다. 같은train참조로inner설정30개를선택했으므로OOF점수도최종일반화성능이아닙니다. coarse source와원본비중복이독립주방/제작자보장은아닙니다. AI100명시승인과사용자보고기존신뢰도검증을유지하며새label신뢰도수치를검증했다고주장하지않습니다.

## 9. 재현과 산출물

train_inner_oof.py/freeze와 runs/train_inner_oof_v1에고정fold·입력해시·fold별FIT/held·정규화/가중·18모델·heldscore·OOF합성·inner30표·inner후보freeze를보존했습니다. 독립검산106clip mask/target·3원본비중복·18fit메타·9정규화·636held CPU재생오차0·6모델정확히한번합성·9540Hungarian행PASS입니다. 새outer배열/지표0·과거4/유료/서버변경0입니다.

## 10. 결론과 남은 일

학습원본내부에서선형후보를고정했습니다. outer19새audit/refit와운영교체는미실행입니다. Task200은계속진행중입니다.

## 정정 이력

2026-10-26최초보고. provenance/reviewstate를품질등급이나자동가중으로쓰지않는사용자정정을명시했습니다. 과거분할/가중/raw결과를소급변경하지않고새OOF절차를독립run으로고정했습니다.
'''
(H/'train_inner_oof_report.md').write_text(header+body,encoding='utf-8')
policy='''

### 라벨 출처·검수 상태와 품질 판단의 구분

사용자 정정에 따라 human_reviewed/ai_generated는 출처·상태이고 품질 등급이나 자동 학습 가중치가 아닙니다. 기존16개도 기준 일관성을 별도로 확인해야 하며 자동 상위·유일정답으로 두지 않습니다. AI100 사용승인과 flags·기존분할·사전가중치는 유지합니다. 현재 positive/sampleweight는 train target 불균형에서 계산한 값이며 사람/AI 검수여부 가중이 아닙니다. label_provenance_not_quality_addendum.json에 기록했고 기준·버전·일관성·실측으로 판단합니다.
'''
for p in H.glob('*report.md'):
 if p.name=='train_inner_oof_report.md':continue
 text=p.read_text('utf-8');text=re.sub(r'(?m)^\| 정답 성격 \|.*$', '| 정답 성격 | 사용승인AI100기준·AI생성/reviewed:false보존·출처/상태는품질등급·자동가중아님 |',text);text=re.sub(r'\bD 미검수\s*AI\s*참조','AI100승인참조·AI생성',text)
 if '### 라벨 출처·검수 상태와 품질 판단의 구분' not in text:text+=policy
 p.write_text(text,encoding='utf-8')
put(H/'train_inner_oof_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'TRAIN_INTERNAL_CANDIDATE_FROZEN_NO_NEW_OUTER_AUDIT','source_commit':'182ba4f30617eabbda5f6b66de008772517b0a7a','inner_candidate':selection['inner_candidate'],'selected_tree':None,'CPU_models':18,'inner_config_evaluations':30,'outer_new_config_evaluations':0,'prior_outer_config_evaluations':120,'held_replay_clips':636,'replay_error':0,'OOF_Hungarian_rows':9540,'provenance_is_not_quality_grade_or_weight':True,'human_flags_changed':False,'allocation_changed':False,'paid_calls':0,'operational_adoption':False,'next_action':'Freeze singlecandidate fulltrainCPUrefit and one previously exposedvalidation19 audit; no new grid'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'train_inner_oof_verified','state':'PUBLISHING','run_id':'train_inner_oof_v1','current_action':'train원본내부OOF검산완료·선형λ.01/.5고정·outer19새평가0','progress':{'completed':18,'total':18,'unit':'fold별CPU모델'},'latest_result':{'inner_candidate':{'model':'linear_0p01','threshold':.5},'inner_config_evaluations':30,'outer_new_config_evaluations':0,'prior_outer_config_evaluations':120,'GPU_initialized':False,'paid_calls':0},'evidence_paths':['train_inner_oof_report.html','runs/train_inner_oof_verification_v1/verification.json','label_provenance_not_quality_addendum.json'],'next_action':'보고서/MR동기화후고정후보단일refit/audit별도protocol','limitations':['OOF도모델선택용','이전outer노출은사라지지않음','출처/검수상태는품질등급아님','운영교체0']})
print('TRAIN_INNER_REPORT_READY_POLICY_NOT_QUALITYGRADE')
