"""Finite failed duplicate-suppression report; preserve the successful support study."""
from pathlib import Path
from datetime import datetime,timezone
import json
H=Path(__file__).resolve().parent;P=H/'runs/dedupe_native_union_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/dedupe_native_union_verification_v1/verification.json')['status']=='PASS';table=read(P/'validation_candidates.json');assert not any(x['feasible'] for x in table)
header=(H/'native_extension_union_report.md').read_text('utf-8').split('![지원확대')[0]
header=header.replace('# 공통 지원 밖의 짧은 문맥 후보를 더하면 얼마나 회복되는가','# 추가 후보의 중복을 더 억제해도 회복한 경계를 지킬 수 있는가').replace('지원확대 회차 검산 완료·개발자료 조건부 회복','중복억제 회차 검산 완료·조건실패0/15').replace('기존common예측 보존+common밖native유효후보 추가로 경계를 회복하는가','common예측보호+기존native추가후보만부분집합으로거르면P/R을유지하는가').replace('부모18D common예측 + 기존18D3모델의native밖이아닌common밖후보','고정native추가후보와λ.001 score;새학습0').replace('기존1Hz score만·3score×5threshold=15설정·새학습0','radius3개×score threshold5개=15부분집합설정').replace('부모18D common union·지원확대; common상한50.84/native상한96.03%','부모native확대·동일native지원·상한96.03%').replace('부모18D common union·refs5008고정·마스크범위확대·같은3초매칭','부모native확대·동일지원/참조/3초매칭').replace('평가 전55c1422dc10a012c8722e524f03641f2cdcd8e9c · active freeze_v2 · source blob일치','평가 전e3047b02150286ad39b8fb72306ed5c65ba6618f · dedupe_native_union_freeze.json')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>기존 추가후보의 부분집합 실험</title><desc>보호예측을 유지하고 기존 추가후보만 중복억제하며 검증 조건 실패시 부모를 유지한다.</desc>']
for k,(a,b) in enumerate([('common 예측 전부 보호','기존 native 추가1818개'),('기존 추가후보만 부분집합','score와 NMS · 새위치0'),('검증19 · 15설정','부모 P/R 유지 + F1 상승'),('0/15 조건 실패','부모 정책 유지 · 운영 미채택')],1):
 x=10+(k-1)*280;svg.append(f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+125}" y="72" text-anchor="middle" font-size="19">{a}</text><text x="{x+125}" y="108" text-anchor="middle" font-size="15">{b}</text></g>')
svg.append('</svg>');(H/'figures/dedupe_native_flow.svg').write_text(''.join(svg),encoding='utf-8')
body='''![기존 추가후보 부분집합](figures/dedupe_native_flow.svg)

**그림 1.** 지원확대는 그대로 두고 추가후보만 거르는 새가설입니다. 조건실패로 부모정책을 유지했습니다.

## 요약

**쉽게 말하면:** 가까운후보중중복을줄이려했지만맞춘경계도함께잃었습니다. 15설정중현재native확대결과의정밀도·재현율을유지하고F1을높인것은0개였습니다. 관찰에서중복경쟁을봤다는것이무손실억제를보장하지않았습니다.

## 1. 질문과 범위

train사례에서참조와같은후보도주변후보때문에미매칭인2건을관찰했습니다. 이를동기로기존native추가1818개중부분집합만남기는새run을시험했습니다. 부모18D common예측은전부보호합니다. 새위치/peak/지원확대/fit는없습니다.

## 2. 정답 자료

사용자명시승인AI100의사라벨탐색입니다. AI출처와reviewed:false불변,사람GT아닙니다. 초기125/96원본·5008참조,선택검증19/19원본·581참조. 과거4최적화제외·공식최종6미확인입니다.

## 3. 방법과 비교 대상

기존native추가후보의λ.001 score가.65/.7/.75/.8/.85이상인것만남긴뒤높은score·이른시각순으로NMS분리3/4/5초를적용했습니다. 보호common은억제하지않습니다. radius3/.65는부모그대로인identity control입니다.

## 4. 측정 방법

사전source/protocol을원격고정한뒤15설정만같은native지원에서검증했습니다. 부모P58.3682/R48.0207/F52.6912%이상P/R과엄격F상승이필수입니다. F/FP/추가수/큰radius/높은threshold순동률처리입니다. 부분집합이므로검증TP279를모두유지해야조건을통과합니다. 같은±1/3/5초최대개수일대일매칭,선택은3초입니다.

## 5. 결과

0/15조건통과,selected:null. radius3/.65만부모동일이고엄격F증가가없어새선택이아닙니다. 다른14개는모두TP를잃었습니다. 새all125선택결과는계산하지않았습니다.

| radius | score threshold | 검증추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['radius']} | {x['score_threshold']} | {x['added']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 불충족 | 1회·validation19 |\n"
body+='''
radius4/.65는267TP192FP314FN으로부모대비TP−12/FP−7입니다. 중복억제가헛방만선택적으로제거하지못했습니다. 가장높은새F1도51.35%로부모52.69%보다낮았습니다.

## 6. 무엇을 놓쳤나 (사례)

두관찰사례의중복가능성을전체후보의무손실NMS규칙으로일반화하지않았습니다. 가깝지만서로다른AI경계도있어단순반경확대가회복경계를잃을수있습니다. 의미정답이나개별사람판정없이이실패의원인을확정하지않습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 같은고정18D특성과native학습행에서비선형CPU모델을별도시험할수있습니다. 지원변경없이후보판독모델계열을바꾸는새가설이며아직fit/선택하지않았습니다. CPU학습실행을기존GPU선형script가이미지원한다고주장하지않습니다.

## 8. 한계

여섯가족90설정평가(각15)는고유정책중복제거횟수가아니고동일개발검증19반복입니다. 독립평가/프로젝트전체탐색수/의미GT/운영채택주장은없습니다. NMS와threshold의이유한가족실패이며모든중복모델의실패가아닙니다.

## 9. 재현과 산출물

dedupe_native_union.py, dedupe_native_union_freeze.json, runs/dedupe_native_union_v1에protocol·sourcecommit·15검증예측·선택없음·빈최종결과를보존했습니다. 독립검산은부모지원검산SHA계승·고정cache125해시·rank/부분집합/보호285행·Hungarian855·identity19행PASS입니다. 새학습/encoder/decode/유료/환경변경0입니다.

## 10. 결론과 남은 일

부모native지원확대연구정책을유지하고운영Mobile은교체하지않습니다. 실패를공유하고새CPU가설은독립run으로만진행합니다. Task200은진행중입니다.

## 정정 이력

2026-10-26최초보고. identity를개선으로선택하지않았고부모raw/지원/AI검수상태불변입니다. AI100명시승인과이전일시보류는기존addendum에시간순보존합니다.
'''
(H/'dedupe_native_union_report.md').write_text(header+body,encoding='utf-8')
put(H/'dedupe_native_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'FAILED_VERIFIED_RESEARCH_CONTINUES','source_commit':'e3047b02150286ad39b8fb72306ed5c65ba6618f','selected':None,'feasible':0,'new_config_evaluations':15,'six_family_config_evaluations':90,'parent_identity_preserved':True,'new_training':False,'paid_calls':0,'operational_adoption':False,'next_hypothesis':'CPU nonlinear hist-gradient-boosted regressor over frozen18D same native train rows; not yet frozen/run'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'native_dedupe_verified','state':'PUBLISHING','run_id':'dedupe_native_union_v1','current_action':'중복억제0/15실패·identity검산완료·부모지원확대정책유지','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':None,'feasible':0,'six_family_config_evaluations':90,'paid_calls':0},'evidence_paths':['dedupe_native_union_report.html','runs/dedupe_native_union_verification_v1/verification.json'],'next_action':'MR동기화후같은cache기반CPU비선형모델가설별도고정','limitations':['AI의사라벨탐색','반복개발검증19','운영교체0']})
print('DEDUPE_REPORT_READY')
