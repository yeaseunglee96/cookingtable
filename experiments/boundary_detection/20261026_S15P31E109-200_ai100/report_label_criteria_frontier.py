"""Read-only criterion metadata and fixedOOF tradeoff report,with bundledfont plot."""
from pathlib import Path
from datetime import datetime,timezone
import json,base64
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/label_criteria_frontier_audit_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
a=read(P/'summary.json');v=read(H/'runs/label_criteria_frontier_verification_v1/verification.json');assert a['status']==v['status']=='PASS';table=read(H/'runs/train_inner_oof_v1/inner_candidate_table.json');front=read(P/'inner_PR_frontier.json');chosen=read(H/'runs/train_inner_oof_v1/inner_selection_freeze.json')['inner_candidate']
font=R/'docs/visualizations/20261021_tcn_kts/fonts/Pretendard-Regular.ttf';bold=font.with_name('Pretendard-Bold.ttf');font_manager.fontManager.addfont(str(font));font_manager.fontManager.addfont(str(bold));plt.rcParams.update({'font.family':'Pretendard','svg.fonttype':'none','axes.unicode_minus':False,'font.size':10})
fig,ax=plt.subplots(figsize=(8,6),layout='constrained')
for kind,color,marker,label in [('linear','#8050b9','o','선형 · 기존15설정'),('tree','#28768e','^','tree · 기존15설정')]:
 rows=[x for x in table if x['kind']==kind];ax.scatter([x['micro']['3']['precision']*100 for x in rows],[x['micro']['3']['recall']*100 for x in rows],c=color,marker=marker,s=40,label=label,alpha=.85)
ordered=sorted(front,key=lambda x:x['micro']['3']['precision']);ax.plot([x['micro']['3']['precision']*100 for x in ordered],[x['micro']['3']['recall']*100 for x in ordered],color='#8d8693',lw=1,alpha=.65,label='기존30설정의 P/R frontier')
m=chosen['micro']['3'];ax.scatter([m['precision']*100],[m['recall']*100],s=180,facecolors='none',edgecolors='#33184a',linewidths=1.6,zorder=5);ax.annotate('기존 내부선택 · 선형λ.01/.5',xy=(m['precision']*100,m['recall']*100),xytext=(67,78),arrowprops={'arrowstyle':'->','color':'#624176'},fontsize=10)
tree=max([x for x in table if x['kind']=='tree'],key=lambda x:x['micro']['3']['f1']);m=tree['micro']['3'];ax.annotate('tree 관찰최고F · 미선택',xy=(m['precision']*100,m['recall']*100),xytext=(16,92),arrowprops={'arrowstyle':'->','color':'#28768e'},fontsize=10)
ax.set(xlim=(0,100),ylim=(0,100),xlabel='정밀도 P ±3초 (%)',ylabel='재현율 R ±3초 (%)',title='학습원본 내부 OOF · 고정30설정의 교환');ax.grid(alpha=.18);ax.legend(loc='lower left',frameon=False);fig.savefig(H/'figures/inner_fixed_PR_frontier.png',dpi=180);svg=H/'figures/inner_fixed_PR_frontier.svg';fig.savefig(svg);plt.close(fig)
text=svg.read_text('utf-8');pos=text.find('>',text.find('<svg'));style='<defs><style>@font-face{font-family:Pretendard;font-style:normal;font-weight:400;src:url(data:font/ttf;base64,'+base64.b64encode(font.read_bytes()).decode()+') format("truetype");}</style></defs>';svg.write_text(text[:pos+1]+style+text[pos+1:],encoding='utf-8')
flow=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>기준metadata와고정출력감사</title><desc>원본JSON과CSV를검사하고policy와prompt/executor버전을구분한다. 기존OOF30설정의frontier만재집계하며새학습이나선택은하지않는다.</desc>']
for k,(x,y) in enumerate([('JSON/CSV125 해시 대조','7543행·구간/라벨 일치'),('기준ID와 실행버전 구분','출처/상태는 품질등급 아님'),('기존OOF30설정 재집계','P/R frontier24 · fold90요약'),('새모델·재선택·변경0','outer121/inner30 그대로')],1):
 left=10+(k-1)*280;flow.append(f'<g data-step="{k}" data-label="{x}"><rect x="{left}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{left+125}" y="72" text-anchor="middle" font-size="17">{x}</text><text x="{left+125}" y="108" text-anchor="middle" font-size="14">{y}</text></g>')
flow.append('</svg>');(H/'figures/label_criteria_frontier_flow.svg').write_text(''.join(flow),encoding='utf-8')
body='''# 라벨 기준·실행 버전과 기존 내부 후보의 교환은 무엇을 보여주는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 읽기전용감사·독립검산완료·원시입력변경0 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 |
| 질문 | 라벨기준ID/실행버전을구분하고기존OOF의P/R교환·원본구성민감도를확인할수있는가 |
| 대상 | 개발125클립96원본·CSV/JSON7543구간·point-valid5008참조;기존trainOOF106/77 |
| 정답 성격 | 사용승인AI100기준·출처/검수상태는품질등급·자동가중아님 |
| 평가 층 | metadata/구간일치도감사·기존후보지표해석·새모델평가0 |
| 판독 주체 | 기존project/CSV·provider보고필드·고정OOF30출력만읽음 |
| 매칭 · 허용 오차 | 기존OOF ±3초지표재집계;새매칭/정책추론0·CSV시각허용1e-6초 |
| 예산 | 입력125쌍해시/7543행대조·기존OOF30설정/3fold재집계·새fit/predict0 |
| 기준선 · 상한 | 기존내부선택λ.01/.5·동일trainOOF지원·최종일반화상한주장없음 |
| 개발 · 평가 분할 | 현재train/val고정·outer추적121/inner30불변·재선택0 |
| 코드 · 자료 | audit_label_criteria_frontier.py · verify_label_criteria_frontier.py · 부모raw SHA와원본경로보존 |
| 모델 · 비용 | 새모델/encoder/decode/API/paid/클라우드/환경변경0 |

![기준metadata와고정출력감사](figures/label_criteria_frontier_flow.svg)

**그림 1.** 버전표시가다르다는것을품질등급이나원인으로대신하지않고,고정출력만읽기전용으로감사했습니다.

## 요약

**쉽게 말하면:** 125개CSV와project의구간·라벨은전부일치하고기록된분석기준ID도같았습니다. prompt/executor버전은일부섞여있지만이것만으로기준의의미차이나품질우열을단정할수없습니다. 선택했던선형후보의내부fold정밀도는55.13~63.62%로흔들려,후속단일audit의55.52%도그범위안에있었습니다. 새학습/선택/라벨변경은하지않았습니다.

## 1. 질문과 범위

단일audit의정밀도미달을곧바로라벨출처나실행버전때문이라고판정하지않고기준metadata와이미고정된OOF출력을확인했습니다. label기준/버전/일관성·실측을분리하고human_reviewed/ai_generated를품질대리변수나자동학습가중으로쓰지않습니다.

## 2. 정답 자료

사용자명시승인AI100의현재개발125클립96원본·7543구간·5008point-valid참조입니다. 과거4의project/feature/target/score조립은제외했습니다. train106/77원본4427참조,validation19/19원본581참조로기존분할을유지합니다. CSV/JSON/flags/가중치를수정하지않았고정확한OID·원본OID·labels/project경로·SHA는per_clip_metadata.json에있습니다.

## 3. 방법과 비교 대상

project/CSV125쌍의SHA와CSVheader start_s,end_s,label을확인했습니다. 7543행의시각/라벨을JSONsegment와1e-6초허용으로대조하고범위·겹침을검사했습니다. 이는파일형식/구간일관성검사이지영상내용의의미정확도증명이아닙니다.

analysis_policy와prompt_version/executor_version을별도필드로셌습니다. top-level model은실행요청/설정과혼동하지않고provider_receipts의actual_model보고와unknown을구분했습니다. 보고metadata를새로provider런타임추적검증했다고주장하지않습니다.

## 4. 측정 방법

기존OOF30설정의P/R에서다른설정이P/R모두이상·하나엄격상승인경우만dominated로표시했습니다. 독립검산은precision내림차순skyline으로같은frontier를확인했습니다. 각기존설정을3개held원본그룹으로재집계한90개요약은새설정/재학습/독립CV성과가아닙니다. 기존내부후보와모델/threshold는바꾸지않습니다.

## 5. 결과

125CSV/JSON·7543행의구간/라벨불일치0,잘못된구간/겹침0입니다. 공백구간이없다는뜻이나영상의모든의미가맞다는뜻은아닙니다. 기록된analysis_policy는125개모두recipe-stage-events-v1, sampling_fps필드는모두1,backend필드는모두terminal입니다. 이metadata만으로실제전체실행과의미기준의완전동일성을입증하지않습니다.

| 분할 | top-level prompt_version | clips | point-valid참조 | clip분모의분당참조 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---|
'''
for x in a['cohorts']:body+=f"| {x['split']} | {x['top_level_prompt_version'].strip(chr(34))} | {x['clips']} | {x['point_valid_refs']} | {x['point_refs_per_clip_minute']:.3f} | 고정125metadata·새평가0 |\n"
body+='''
train의v5 83클립이4388/4427참조(약99.12%)를차지하고validation19개는모두v5입니다. train에도v5가많아split과버전이완전히분리된구조가아닙니다. v3는22클립이지만총478.1초/39참조이고mixed1개는point-valid0참조입니다. cohort별원본은겹칠수있어합계로독립표본수를부풀리지않습니다. 분당참조는clip-duration분모의기술적밀도이며내용/길이/기준차이를분리한인과효과나품질점수가아닙니다. mixed top-field도per-segment버전을자동단정하지않고보존했습니다.

provider보고필드출현은Gemini3.8Flash보고6393,unknown/missing528입니다. projectreceipt필드출현수는train5973/val948이며request수·비용·독립annotation수로해석하지않습니다. responseID또는원본+receipt-name기준키6393개와강한ID없는528개를구분했고후자의payloadsignature도유일APIcall증명이아닙니다. 미기록원래usage를0으로추정하지않았습니다.

![기존OOF30설정의P/R frontier](figures/inner_fixed_PR_frontier.svg)

**그림 2.** 고정30설정중24개가P/R비지배점입니다. 새후보를선택한그림이아니며기존선형선택과tree관찰최고F의tradeoff를보여줍니다. PNG/SVG로내보내고Pretendard를SVG에내장했습니다.

| 기존고정선형λ.01/.5 | held원본 | held clip | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---:|---:|---:|---:|---:|---|---|---|---|
'''
for x in a['fixed_inner_candidate_fold_micro']:
 m=x['micro3'];body+=f"| fold{x['fold']} | {x['held_originals']} | {x['held_clips']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 기존OOF분할재집계1회 |\n"
body+='''
정밀도55.13~63.62%,F1 57.29~60.89%의구성민감도가있습니다. 별도단일audit의P55.52%가이범위안에있다는것은설명가능한범위비교일뿐,원본구성이나prompt버전이원인임을증명하지않습니다. aggregate내부P59.65%만보고일정한정밀도를보장하지않습니다.

## 6. 무엇을 놓쳤나 (사례)

파일구간/라벨일치와공통policyID는영상의미정확도나prompt변경의의미동일성검증을대신하지못합니다. 실제영상의미사례는기존별도관찰보고서범위만유지했고새영상/모델판독을추가하지않았습니다. 버전/unknown보고를이유로학습자료를빼거나검수checkbox를바꾸지않았습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 필요한경우실제prompt기준본문/버전근거와경계정의의일관성을동일원본의정해진범위에서비교합니다. 또한라벨point의known성과모델rawinput context의물리적유효성을구분하는별도동결민감도실험을설계할수있습니다. 기존primaryguard/라벨/분할/가중치는소급바꾸지않습니다. 아직새모델/정책선택을하지않았습니다.

## 8. 한계

metadata필드보고와실제모델/의미기준은동일하지않습니다. OOFfrontier도내부선택자료의고정출력해석이며독립일반화성과가아닙니다. 기존검증노출121/inner30을지우지않고이번새설정평가0으로별도기록합니다. provenance/검수상태로품질우열이나자동학습가중을정하지않고사용승인AI100·현재분할/flags/사전가중을유지합니다.

## 9. 재현과 산출물

audit_label_criteria_frontier.py/verify_label_criteria_frontier.py와 runs/label_criteria_frontier_audit_v1, label_criteria_frontier_verification_v1에원본경로/SHA·필드counts·cohort밀도·geometry·고정frontier·fold90요약을보존했습니다. 125쌍SHA/7543CSV행·별도skyline24·fold90합검산PASS,전후입력SHA불변입니다. 새fit/predict/encoder/decode/API/유료/외부자원변경0입니다.

## 10. 결론과 남은 일

형식/구간일관성과metadata범위를확인하고기존후보의P/R교환·원본구성민감도를기록했습니다. 라벨출처를품질등급으로바꾸거나후보를재선택하지않았습니다. 운영Mobile은유지하고Task200은진행중입니다.

## 정정 이력

2026-10-26최초읽기전용보고. provider필드출현수를APIcall/비용/독립annotation수로부르지않고topversion과실제의미기준을구분했습니다. 기존raw/labels/flags/partition/weight불변입니다.
'''
(H/'label_criteria_frontier_report.md').write_text(body,encoding='utf-8')
put(H/'label_criteria_frontier_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'READ_ONLY_AUDIT_COMPLETE_NO_RESELECTION','CSV_JSON_clips':125,'CSV_JSON_rows_equal':7543,'geometry_findings':0,'analysis_policy_common_ID':'recipe-stage-events-v1','train_top_prompt_counts':{'v3':22,'v5':83,'mixed':1},'validation_top_prompt_counts':{'v5':19},'v5_share_train_pointrefs':4388/4427,'existing_inner_frontier':24,'existing_inner_settings':30,'fixed_inner_candidate_foldP_range':[.5513392857142857,.6362433862433863],'new_model_or_policy_evaluations':0,'tracked_outer':121,'tracked_inner':30,'inputs_flags_partition_weights_unchanged':True,'paid_calls':0,'operational_adoption':False,'next_action':'Separate labelpoint-known supervision from physical rawinput-context-validity in a distinct frozen sensitivity audit; preserve existingprimaryguard'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'label_criteria_frontier_verified','state':'PUBLISHING','run_id':'label_criteria_frontier_audit_v1','current_action':'125CSV/JSON7543행일치·기준metadata/기존OOFfrontier검산완료·새선택0','progress':{'completed':125,'total':125,'unit':'읽기전용clip감사'},'latest_result':{'geometry_findings':0,'existing_inner_frontier':24,'fixed_inner_candidate_foldP_min':.5513392857142857,'fixed_inner_candidate_foldP_max':.6362433862433863,'new_config_evaluations':0,'tracked_outer':121,'tracked_inner':30,'paid_calls':0},'evidence_paths':['label_criteria_frontier_report.html','runs/label_criteria_frontier_verification_v1/verification.json'],'next_action':'MR동기화후pointlabelknown/rawcontextvalidity구분의별도민감도protocol','limitations':['metadata는의미동일성증명아님','출처/상태는품질등급아님','기존OOF도선택자료','운영교체0']})
print('LABEL_CRITERIA_FRONTIER_REPORT_READY_NO_NEW_POLICY')
