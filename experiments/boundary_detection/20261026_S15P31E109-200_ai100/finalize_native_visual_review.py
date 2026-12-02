"""Actual post-export agent observations; assignment competition is not semantic FP."""
from pathlib import Path
from fractions import Fraction
from datetime import datetime,timezone
import hashlib,json
from PIL import Image
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/native_extension_visual_cases_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
notes=[
'33~38초 흰 용기에서 숟가락으로 흰 재료를 그릇에 옮기고 37초 무렵 그릇 안을 다룬다. 39~41초 그릇을 도마 위에 놓고 손이 잠시 사라진다. 같은 준비 작업의 국소 변화이며 정확한 의미 경계는 확정하지 않는다.',
'3초 초록색 재료를 접시 쪽에서 도마로 옮긴 뒤 6~8초 도마와 접시 주변을 천으로 닦고 9초 이후 도마 쪽 재료·도구를 다시 다룬다. 닦기와 준비 동작은 보이나 7초의 의미 단계는 단정하지 않는다.',
'48~50초 비교적 정적인 작업대에서 51초 무렵 냄비를 가져와 52초 가열대에 올리고 53~56초 같은 위치에 둔다. 물체 위치와 조리 준비 상태의 변화가 보이며 장면 전환은 아니다.',
'98~106초 같은 작업대에서 작은 그릇과 접시 주변으로 손을 뻗고 물체를 재배치한다. 102초 근처 그릇을 다루는 움직임은 있으나 정확한 조리 단계명이나 경계는 불명확하다.',
'34~37초 작은 그릇을 다루다가 38초 손과 그릇이 도마 부근에서 사라지고 42초 다시 그릇을 들고 들어온다. 후보38초는 국소 물체 이동 뒤의 비교적 정적인 순간이다.',
'154~162초 재료 그릇과 작업대가 유지되고 158초 무렵 손이 조미료 용기 쪽으로 뻗는다. 화면 가장자리의 물체 취급은 보이지만 후보 시각에서 새 의미 단계인지 확정할 수 없다.',
'case01과 같은 영상의 겹치는 창이다. 36~38초 숟가락·그릇 취급 뒤 39~40초 그릇을 도마 위에 놓고 손이 사라진다. AI참조40초와 정확히 같은 후보지만 37초 후보가 그 참조를 차지해 일대일 미매칭이다. 이를 의미적 오탐으로 부르지 않는다.',
'276~279초 접시 위 재료를 손으로 옮기거나 나누고 280초 이후 손이 물러나 작업대가 비교적 정적이다. AI참조280초와 후보가 같지만 277초 예측이 그 참조를 차지했다. 미매칭은 주변 후보와의 경쟁을 포함한다.',
'273~275초 도마 위 길고 밝은 조각을 손으로 다룬 뒤 276~281초 작업대가 거의 정적이다. 동작 종료 주변 변화는 있으나 후보277초 근처3초 이내 AI참조가 없다. 사람 의미 경계 판정은 하지 않는다.',
'78~80초 정적인 작업대에서 81~84초 손이 그릇 두 개를 옮기고 85~86초 도마 앞이 다시 정적이다. AI미매칭에도 분명한 국소 물체 이동이 있는 반례다. 정확한 단계명은 미확인이다.',
'36~40초 조미료 용기를 꺼내거나 내려놓고 41~44초 손이 사라진다. 같은 준비 작업의 반복 또는 끝맺음으로 보이나 의미 단계를 확정하지 않는다. 가까운 AI참조는13초 거리다.',
'3~8초 팬 안 노란 액체 같은 내용물을 숟가락으로 반복해서 펴거나 움직이고 9~11초 손이 화면에서 사라진다. 큰 물체 움직임이 같은 활동 안에서도 이어지는 반례이며 재료명·의미 경계는 단정하지 않는다.'
]
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';cases=read(P/'cases.json');assert len(cases)==len(notes)==12;out=H/'runs/native_extension_visual_review_v1';out.mkdir(exist_ok=False);metric={x['id']:x for x in read(H/'runs/native_extension_union_v1/results.json')['all_development']['per_clip']};observed=[];unique=set();framechecks=0
 for c,note in zip(cases,notes):
  assert c['human_reviewed'] is False and len(c['frames'])==9
  for f in c['frames']:
   p=R/f['PNG_path'];assert sha(p)==f['PNG_sha256'] and hashlib.sha256(Image.open(p).convert('RGB').tobytes()).hexdigest()==f['source_rgb_sha256'];assert abs(float(Fraction(f['normalized_pts'])*Fraction(f['time_base']))-f['actual_clip_s'])<1e-8;assert abs(f['actual_clip_s']+c['original_time_offset_s']-f['mapped_original_s'])<1e-8;assert c['requested_clip_window_s'][0]-.05<=f['actual_clip_s']<=c['requested_clip_window_s'][1]+.25;unique.add((c['clip_sha256'],f['source_native_pts'],f['time_base']));framechecks+=1
  assert sha(R/c['contact_path'])==c['contact_sha256'];m=metric[c['clip_sha256']];at=c['at_clip_s'];near=[r for r in m['references_s'] if abs(r-at)<=3];owners=[p for p in m['metrics']['3']['pairs_s'] if p[0]==at or p[1] in near];assigned=next((r for p,r in m['metrics']['3']['pairs_s'] if p==at),None)
  assert (assigned is not None)==(c['category']=='added_matched_ai_reference')
  observed.append({k:c[k] for k in ['case_id','video_oid','original_video_oid','labels_path','project_path','category','at_clip_s','at_original_s','contact_path']}|{'agent_visual_reviewed':True,'human_reviewed':False,'observation':note,'references_within3s':near,'nearby_reference_owners':owners,'assigned_reference':assigned,'exact_reference_but_unmatched':at in m['references_s'] and assigned is None})
 assert framechecks==108 and len(unique)==102 and sum(x['exact_reference_but_unmatched'] for x in observed)==2
 for b in read(P/'boards.json'):assert sha(R/b['path'])==b['sha256']
 put(out/'observations.json',{'at':datetime.now(timezone.utc).isoformat(),'reviewer':'Codex agent; exact model identity unavailable','agent_visual_reviewed':True,'human_reviewed':False,'known_category_not_blinded':True,'sampling':'9frames/case1Hz,noaudio/continuousvideo;102unique source frames in108exports','unique_clips':read(P/'completion.json')['unique_clips'],'cases':observed})
 put(out/'verification.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','PNG_hash_checks':108,'RGB_hash_checks':108,'PTS_checks':108,'original_offset_checks':108,'window_checks':108,'contact_board_hash_checks':18,'unique_source_frames':102,'overlapping_exports':6,'exact_reference_but_unmatched_cases':2,'raw_export_receipts_preserved':True,'human_flags_changed':False,'new_policy_evaluations':0,'paid_calls':0})
 header=(H/'visual_union_report.md').read_text('utf-8').split('![고정 예측')[0]
 header=header.replace('# 추가 후보의 실제 화면에서 무엇이 보이는가','# 지원 확대의 회복 사례와 미매칭 사례에서 무엇이 보이는가').replace('학습 사례12개·10클립·108프레임','학습 사례12개·7클립·108장/고유102프레임').replace('추출 전 source7d714507 · 표시 전cc8d6996 · visual_union_cases_freeze.json','추출 전068e57a20001f9d387af261ba3dd604392d71f79 · native_extension_visual_cases_freeze.json')
 body='''![지원확대 흐름](figures/native_extension_flow.svg)

**그림 1.** 지원확대의 수치 회계 뒤 학습 사례만 실제 관찰했습니다. 새 선택이나 사람 검수가 아닙니다.

## 요약

**쉽게 말하면:** 기존 긴 문맥으로 볼 수 없던 시간대에도 그릇·냄비 이동 같은 국소 변화가 보였습니다. 반면 AI참조 시각과 정확히 같은 후보가 주변 후보와 경쟁해 미매칭되는 경우도 있어, 매칭 범주를 의미 정답으로 해석할 수 없습니다.

## 1. 질문과 범위

기존결정적train-only목록12사례·7클립,범주별6개·원본당최대1개/범주입니다. 사례창이겹쳐108출력장중고유clip/PTS프레임102장,중복6장입니다. 전체1818추가후보의비율이나인과증거가아닙니다.

## 2. 정답 자료

사용자가명시승인한AI100의사라벨탐색·reviewed:false불변입니다. agent_visual_reviewed:true는사람검수와별개입니다. AI출처/개별체크박스는바꾸지않았습니다. 범주를알고본비맹검관찰·1Hz9장·소리/연속영상미관찰입니다. 사용자가기존신뢰도검증을알린것이지이관찰에서새신뢰도를측정하지않았습니다.

## 3. 방법과 비교 대상

후보±4초9실제RGB프레임,첫nativePTS/timebase보정·manifest원본offset·crop/keep를기록했습니다. 원본좌표는mapped이며full원본독립재decode가아닙니다. 관찰창±4초와분류기native수용문맥i-4..i+3을구분하고관찰프레임을추가학습에쓰지않았습니다. 시각주석은처음부터Pretendard2줄로표시합니다.

## 4. 측정 방법

108PNG/RGB해시·PTS·원본offset·요청범위와12contact/6board해시검산PASS입니다. 원래추출receipt의agent_visual_reviewed:false는그대로두고실제관찰만새addendum으로기록했습니다. 최대개수일대일매칭은최소시각오차를보장하지않으므로주변참조를차지한예측도함께기록했습니다.

## 5. 결과

새fit/정책평가0,누적다섯가족75설정평가그대로입니다. 사례07/08은각각후보40초/280초가참조와같아도주변37초/277초후보가해당참조를차지해미매칭이었습니다. 매칭TP개수는독립Hungarian검산과같으며,개별쌍이최소거리라는주장은하지않습니다. 따라서이두사례를시각적의미오탐으로해석하지않습니다.

## 6. 무엇을 놓쳤나 (사례)

'''
 for x in observed:
  body+=f"### {x['case_id']} · {'AI 일대일 매칭' if x['assigned_reference'] is not None else 'AI 일대일 미매칭'}\n\nclip{x['at_clip_s']:.3f}초 → 원본(mapped){x['at_original_s']:.3f}초. {x['observation']}\n\n![{x['case_id']} 실제9프레임]({x['contact_path'].split(H.name+'/')[1]})\n\n"
 body+='''## 7. 다음 단계에 주는 것 (제안)

제안: 가까운추가후보끼리같은참조를경쟁하는현상을새규칙으로분리할수있습니다. 부모common예측을유지하며지원확대추가후보만중복억제하는유한가설이며아직실행/선택하지않았습니다. 짧은진짜경계도잃을수있다는반례를사전조건에포함해야합니다.

## 8. 한계

같은원본의겹치는창·학습표본·비맹검이므로12독립사례나108고유프레임으로부르지않습니다. AI미매칭은의미오탐아니고AI매칭은사람정답증명이아닙니다. 미검수AI출처를사람GT로바꾸지않으며운영교체없음입니다.

## 9. 재현과 산출물

visual_native_extension_cases.py, native_extension_visual_cases_freeze.json, runs/native_extension_visual_cases_v1의실제프레임/PTS/로그/명령과 native_extension_visual_review_v1의별도관찰/검산을보존합니다. 정확한video OID·원본OID·label/project경로는observations.json에있습니다. 과거4/검증19사례선택/유료0입니다.

## 10. 결론과 남은 일

관찰회차는완료했고지원확대정책과매칭규칙을고치지않았습니다. 새중복억제가설과독립운영검증은미완료이며Task200은진행중입니다.

## 정정 이력

2026-10-26최초관찰. 108은출력장수,고유프레임102장으로구분했습니다. 정확한참조시각의미매칭2건을최대개수일대일할당경쟁으로설명하고의미오탐으로단정하지않았습니다. rawexport와humanflags불변입니다.
'''
 (H/'native_extension_visual_report.md').write_text(header+body,encoding='utf-8')
 current=(H/'native_extension_union_report.md').read_text('utf-8').replace('아직새사례프레임을관찰하지않았습니다.','실제108출력장·고유102프레임을에이전트가관찰했고 [별도사례보고](native_extension_visual_report.html)에기록했습니다. 정확한참조시각에도주변후보와의할당경쟁으로미매칭인2사례를분리했습니다.')
 (H/'native_extension_union_report.md').write_text(current,encoding='utf-8')
 print('NATIVE_VISUAL_REVIEW_PASS12_EXPORT108_UNIQUE102')
if __name__=='__main__':main()
