"""One frozen candidate failed the precision gate; no threshold reselection."""
from pathlib import Path
from datetime import datetime,timezone
import json
H=Path(__file__).resolve().parent;P=H/'runs/train_inner_single_audit_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
v=read(H/'runs/train_inner_single_verification_v1/verification.json');assert v['status']=='PASS';result=read(P/'results.json');reference=read(H/'runs/cpu_tree_complement_v1/results.json');decision=read(P/'audit_decision.json');assert decision['meets_prespecified_reference_gate'] is False;receipt=read(P/'refit_receipt.json');done=read(P/'completion.json')
header=(H/'train_inner_oof_report.md').read_text('utf-8').split('![학습원본')[0]
header=header.replace('# 검증19를 다시 고르지 않고 학습 원본 내부에서 후보를 고를 수 있는가','# 내부에서 고정한 후보 하나를 단일 audit하면 조건을 넘는가').replace('train내부OOF 선택·검산완료·outer신규평가0','고정후보CPUrefit·단일audit검산완료·P조건실패').replace('학습원본내부3fold에서순수선형/tree후보를고르고기존검증그리드를늘리지않을수있는가','내부고정λ.01/.5하나를전체train에refit하고기존연구정책P/R을넘는가').replace('train106클립77원본·point-valid4427참조·native38374표본','refittrain106/77·auditval19/19·전체125/96·참조5008/val581').replace('경계후보위치·AI100기준일치도·학습원본내부선택','경계후보위치·AI100기준일치도·동결후보단일audit').replace('foldFIT만학습한순수18D선형/CPUtree·기존보호예측혼합0','train전체CPUrefit18D선형·기존보호예측혼합0').replace('최대개수일대일±1·3·5초·내부선택3초','최대개수일대일±1·3·5초·단일audit3초').replace('원본3fold×선형3/tree3=18CPU모델·inner30설정·outer새설정0','CPUrefit1모델×600steps·검증1threshold.5·재선택0').replace('순수선형OOF최고를내부기준·동일native지원·train완화상한95.93%','현재CPUscore결합연구정책·동일native지원·전체상한96.03%').replace('같은train참조4427/동일native지원·기존val19성과와직접우열비교하지않음','동일val581/전체5008참조·같은native지원·파이프라인비교').replace('train77원본26/26/25·각held원본새학습배제·OOF도선택용','이전train내부OOF에서후보고정후전체trainrefit·기존노출val19단일audit').replace('fit전182ba4f30617eabbda5f6b66de008772517b0a7a · train_inner_oof_freeze.json','fit/audit전134875ce9e254980778656c77f1988e21fc649f8 · train_inner_single_audit_freeze.json').replace('CPU4threads·18모델·GPU초기화/encoder/decode/API/paid/서버변경0','CPU4threads·1모델·GPU초기화/encoder/decode/API/paid/서버변경0')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>내부고정후보의단일audit</title><desc>내부에서후보하나를고정하고전체train에CPUrefit한뒤검증19한번만audit한다. 정밀도실패뒤재선택하지않는다.</desc>']
for k,(a,b) in enumerate([('내부후보 하나 고정','선형λ.01 / threshold.5'),('전체train CPUrefit','native38374행 · 600steps'),('기존val19 단일audit','신규1회 · outer총121'),('정밀도조건 실패 보존','임계값재선택0 · 운영유지')],1):
 x=10+(k-1)*280;svg.append(f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+125}" y="72" text-anchor="middle" font-size="17">{a}</text><text x="{x+125}" y="108" text-anchor="middle" font-size="14">{b}</text></g>')
svg.append('</svg>');(H/'figures/inner_single_audit_flow.svg').write_text(''.join(svg),encoding='utf-8')
body='''![내부후보 단일audit](figures/inner_single_audit_flow.svg)

**그림 1.** 내부OOF에서고정한후보하나만감사했습니다. 이미노출한검증19이고새독립최종평가가아닙니다.

## 요약

**쉽게 말하면:** 내부에서고른λ.01/임계값.5를그대로한번만평가했습니다. 검증F1과재현율은기준정책보다높았지만정밀도가낮아사전조건을못넘었습니다. 다른임계값을찾지않고실패를보존했습니다. CPUrefit과과거GPU의점수에는작은수치차이가있어도이번native.5예측집합은125클립모두같았습니다.

## 1. 질문과 범위

train내부OOF가고정한선형후보하나를train전체에CPUrefit하고기존검증19에서한정책만audit했습니다. 기존protected common/native예측을섞지않는순수18D모델입니다. 보호예측을결합한현재연구정책과의파이프라인비교이지순수구조ablation은아닙니다.

## 2. 정답 자료

사용승인AI100기준·AI출처/reviewed:false불변입니다. provenance/reviewstate는품질등급/자동학습가중이아니며기존16을자동상위/유일정답으로두지않습니다. 기준·버전·일관성·실측으로판단합니다. class positiveweight는train target불균형기준그대로입니다.

배정train106/77원본중실제native88/71·38374행·targetmass3207,검증19/19원본581참조,전체125/96원본5008참조입니다. train/val원본교집합0,과거4특성/target/score/fit/평가제외·공용metadata전체읽기와구분·공식최종6미확인입니다.

## 3. 방법과 비교 대상

CPUAdam600steps·lr.03·L2.01·zeroinit·seed200·18D/19파라미터,train-onlymean/std·positiveweight로refit했습니다. threshold.5·NMS3·native i-4..i+3을고정하고puremodel예측만계산합니다. 참조전체FN분모와known/closedunknown/clipguard를바꾸지않았습니다.

기준은현재조건부CPUscore결합연구정책의검증P58.3838/R49.7418/F53.7175%입니다. 후보P/R이상이면서F엄격증가가필수입니다. 실패뒤후보/threshold를바꾸지않습니다.

## 4. 측정 방법

source/protocol을refit/audit전원격고정했습니다. 내부30설정에서고른후보하나이며outer새정책은1개뿐입니다. 이전outer120+1=121과inner30을구분합니다. 같은검증19에이미반복노출했으므로한번audit했다고freshholdout이되지는않습니다. 전체125의train+val수치는기술적집계이며새선택에쓰지않았습니다.

## 5. 결과

정밀도조건실패,재현율/F조건은충족했습니다. 검증332TP266FP249FN P55.52/R57.14/F56.32%입니다. 기준289/206/292대비TP+43/FP+60이며P58.38→55.52%감소로최종조건실패입니다. 이tradeoff를F1개선만으로채택하지않습니다.

| 분할 · 방법 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---:|---:|---:|---|---|---|---|
'''
for scope in ('validation','train','all_development'):
 for label,source in [('기준CPU결합',reference),('고정순수선형',result)]:
  m=source[scope]['micro']['3'];body+=f"| {scope} · {label} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | {'보존기준결과' if label=='기준CPU결합' else '단일동결audit'}·해당분할 |\n"
body+=f'''
CPUrefit fit-loop wall{receipt['fit_wall_s']:.6f}초는직렬화·후속score·import를제외한범위입니다. 실행본문wall{done['wall_s']:.3f}초도초기source검사뒤의범위입니다. GPU/CPU일반속도우열벤치마크나클라우드실행증거가아닙니다.

## 6. 무엇을 놓쳤나 (사례)

정밀도와재현율의교환을동일AI100기준에서관찰했습니다. 이결과만으로라벨출처·검수여부·제작자·CPU실행을원인으로판정하지않습니다. 내부OOF선형P59.65/R58.35/F58.99%와이번valP55.52/R57.14/F56.32%는서로다른자료/선택역할이며차이의원인은별도검증이필요합니다. 새시각사례나threshold검색은추가하지않았습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 기존inner30고정출력의P/R frontier·원본/fold구성민감도와라벨기준/버전metadata를분석해새학습가설을정리합니다. provenance를품질대리변수로쓰거나검증실패뒤즉시threshold를다시고르지않습니다. 현재실패후보는그대로보존합니다.

## 8. 한계

단일audit은이전검증노출을없애지않습니다. 내부OOF도선택에사용했으므로편향없는최종평가가아닙니다. 같은지원이지만순수모델과여러모델보호결합의비교로구조/가중/결합규칙효과를분리하지못합니다. 원본OID비중복은독립주방/제작자보장이아니고사용자보고기존AI신뢰도를새수치검증했다고주장하지않습니다.

## 9. 재현과 산출물

train_inner_single_audit.py/freeze, runs/train_inner_single_audit_v1에고정내부후보·모델·train정규화/target·125score·단일decision·전체결과를보존했습니다. 독립native mask125·CPUscore재생125오차0·Hungarian375·단일.5/no-reselection·조건실패PASS입니다.

과거GPU저장score와의라벨없는재현성비교는mean/std정확동일,최대score차0.000194609·nativethreshold.5 peak집합125/125동일입니다. 과거GPUtorch2.7.1+cu128과현재CPUtorch2.14.1+cpu로device와라이브러리버전이함께달라device단독원인으로해석하지않습니다. 다른threshold/지원의동일성이나새품질지표를계산한것도아닙니다. historical_score_drift.json에보존했습니다.

## 10. 결론과 남은 일

내부고정후보의단일audit에서P조건실패를확인하고재선택하지않았습니다. 운영Mobile은유지하고Task200은진행중입니다. 다음분석은기존고정출력과기준metadata를읽기전용으로구분합니다.

## 정정 이력

2026-10-26최초보고. outer121/inner30·fit/score재생/과거수치비교를구분했습니다. 새단일audit실패뒤threshold·라벨·분할·가중치를바꾸지않았습니다. 출처/검수상태는품질등급아님정책을유지합니다.
'''
(H/'train_inner_single_audit_report.md').write_text(header+body,encoding='utf-8')
put(H/'train_inner_single_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'SINGLE_FIXED_AUDIT_PRECISION_GATE_FAILED_NO_RESELECTION','source_commit':'134875ce9e254980778656c77f1988e21fc649f8','candidate':{'lambda':.01,'threshold':.5},'candidate_validation':result['validation']['micro']['3'],'meets_reference_gate':False,'outer_new_policies':1,'outer_total':121,'inner_prior_configs':30,'refit_wall_s':receipt['fit_wall_s'],'CPU_replay_clips':125,'CPU_replay_error':0,'historicalGPU_CPU_peak_sets_equal':125,'historicalGPU_CPU_score_maxdiff':v['historical_score_comparison']['max_abs_score_diff'],'provenance_not_quality_grade':True,'human_flags_changed':False,'allocation_changed':False,'paid_calls':0,'operational_adoption':False,'next_action':'Read-only fixedinner frontier/fold sensitivity and label criteria/version metadata audit before another training hypothesis'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'inner_single_audit_verified','state':'PUBLISHING','run_id':'train_inner_single_audit_v1','current_action':'내부고정후보단일audit P조건실패·재선택0·CPU재생/과거peak동일검산완료','progress':{'completed':1,'total':1,'unit':'동결audit정책'},'latest_result':{'meets_reference_gate':False,'validation_P':result['validation']['micro']['3']['precision'],'validation_R':result['validation']['micro']['3']['recall'],'validation_F1':result['validation']['micro']['3']['f1'],'outer_total':121,'inner_prior_configs':30,'paid_calls':0},'evidence_paths':['train_inner_single_audit_report.html','runs/train_inner_single_verification_v1/verification.json'],'next_action':'MR동기화후고정inner출력frontier/기준metadata읽기전용분석','limitations':['이미노출한검증19','OOF선택이력유지','출처는품질등급아님','운영교체0']})
print('INNER_SINGLE_AUDIT_REPORT_READY_PRECISIONFAILED')
