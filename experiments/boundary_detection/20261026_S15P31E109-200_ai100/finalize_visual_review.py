"""Post-export agent observations; preserve all export receipts and human flags."""
from pathlib import Path
from datetime import datetime, timezone
from fractions import Fraction
import json, hashlib
from PIL import Image

D=Path(__file__).resolve().parent; R=D.parents[2]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
cases=json.loads((D/'runs/linear_union_visual_cases_v1/cases.json').read_text('utf-8'))
layout=json.loads((D/'runs/linear_union_visual_layout_v2/verification.json').read_text('utf-8'))
notes=[
'같은 도마에서 밝은 재료와 칼을 다루는 동작이 이어진다. 345초 무렵 손·칼 재배치가 보이지만 중앙346초의 독립적인 단계 전환은 불명확하다.',
'430~432초 무렵 흰 용기 같은 물체를 옮긴 뒤 손이 사라지고 작업대가 비교적 정적이다. 후보434초보다 앞선 동작 종료가 보인다. 정확한 의미 경계는 확정하지 않는다.',
'같은 도마에서 작은 흰 조각과 둥근 조각을 자르고, 14초 무렵 손과 재료를 재배치한 뒤 칼질을 이어간다. 국소적인 작업 변화는 있으나 재료 종류와 단계명은 확정하지 않는다.',
'498~499초 무렵 흰 그릇을 중앙으로 옮기고 500초 전후 조미료 쪽에 손을 뻗은 뒤 숟가락·그릇을 다룬다. 동일 장면 안의 활동 변화로 보이며 정확한 경계는 불확실하다.',
'760~768초 팬의 내용물을 움직이는 동작이 이어진다. 작은 그릇 이동도 있으나 후보764초에서 독립적인 새 활동은 분명하지 않다. AI 일치 사례도 화면만으로 모호할 수 있다.',
'675~677초 무렵 초록색 재료가 담긴 접시가 앞 작업대에서 도마 쪽으로 이동한다. 전후 손·도구 재배치도 보인다. 장면 전환이 아닌 물체 위치와 준비 상태 변화다.',
'729~737초 대부분 같은 팬과 작업대다. 가장자리에서 흰 용기를 다루고 팬 근처로 손이 움직이나 후보733초의 새 작업은 명확하지 않다. 좁은 화면과 1Hz 표본으로는 판단이 제한된다.',
'10~18초 접시 위 흰 재료를 두 손으로 찢는 듯한 동작이 반복된다. 후보14초도 반복 동작 중이다. 재료명이나 의미상 무경계를 확정하지 않는다.',
'13~21초 갈색 직사각형 음식이 담긴 망을 반복해서 움직이거나 뒤집는다. 큰 화면 변화가 같은 활동의 반복에서도 발생하는 반례다. 정확한 조리 단계는 미확인이다.',
'10~18초 노란 음식 조각을 도마 쪽에서 흰 접시로 옮기며 같은 옮기기 동작을 이어간다. 후보14초의 이동이 분명해도 AI 미일치이므로 미일치를 곧 의미 없는 움직임으로 해석할 수 없다.',
'340초 작은 밝은 재료를 자르다가 손이 잠시 사라지고 343~348초 칼과 재료를 다시 모으거나 다룬다. 일시 정지·재배치가 있으나 별도 단계 경계 여부는 불확실하다.',
'196~199초 초록색 원통형 재료를 칼로 다루다가 200~203초 칼로 조각을 앞 접시에 옮기고 204초 도마로 돌아온다. AI 미일치에도 국소 활동 변화가 보이는 반례다.'
]
assert len(cases)==12 and len(notes)==12
rows=[]; n=0
for c,note in zip(cases,notes):
 assert len(c['frames'])==9 and c['human_reviewed'] is False
 for f in c['frames']:
  p=R/f['PNG_path']; assert sha(p)==f['PNG_sha256']
  assert hashlib.sha256(Image.open(p).convert('RGB').tobytes()).hexdigest()==f['source_rgb_sha256']
  assert abs(float(Fraction(f['normalized_pts'])*Fraction(f['time_base']))-f['actual_clip_s'])<1e-8
  assert abs(f['actual_clip_s']+c['original_time_offset_s']-f['mapped_original_s'])<1e-8
  assert c['requested_clip_window_s'][0]<=f['actual_clip_s']<=c['requested_clip_window_s'][1]
  n+=1
 rows.append({k:c[k] for k in ['case_id','video_oid','original_video_oid','labels_path','project_path','category','at_clip_s','at_original_s']} | {'agent_visual_reviewed':True,'human_reviewed':False,'observation':note,'viewed_artifact':next(x['path'] for x in layout['contacts'] if x['case_id']==c['case_id'])})
for item in layout['contacts']+layout['boards']:
 assert sha(R/item['path'])==item['sha256']
out=D/'runs/linear_union_visual_review_v1';out.mkdir(exist_ok=True)
save(out/'observations.json',{'at':datetime.now(timezone.utc).isoformat(),'reviewer':'Codex agent; exact model identity unavailable','agent_visual_reviewed':True,'human_reviewed':False,'sampling':'9 frames/case at 1Hz, known AI category, not blinded, no audio/continuous viewing','scope':'12 deterministic train-only examples; not population proportions or causal evidence','cases':rows})
save(out/'verification.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','PNG_hash_checks':n,'decoded_RGB_hash_checks':n,'PTS_checks':n,'original_offset_checks':n,'requested_window_checks':n,'contact_and_board_hash_checks':len(layout['contacts'])+len(layout['boards']),'human_flags_changed':False,'policy_changes':0,'new_training':0,'new_paid_calls':0,'export_cases_sha256':sha(D/'runs/linear_union_visual_cases_v1/cases.json'),'layout_receipt_sha256':sha(D/'runs/linear_union_visual_layout_v2/verification.json')})
old=(D/'linear_union_report.md').read_text('utf-8')
old=old.replace('train-only12사례 metadata목록을 만들었지만 아직 프레임을 관찰하지 않았고 특정 조리 행동을 원인이라고 단정하지 않습니다.','train-only12사례의 실제108프레임을 에이전트가 관찰했습니다. [사례 관찰 기록](visual_union_report.html)에 원본 좌표·해시와 반복 동작·국소 변화의 반례를 분리했습니다. 사람 검수나 의미 정답 판정이 아닙니다.')
(D/'linear_union_report.md').write_text(old,encoding='utf-8')
header=old.split('![고정 예측')[0].replace('# 학습score는 기존 Mobile 예측을 보존할 때 도움이 되는가','# 추가 후보의 실제 화면에서 무엇이 보이는가').replace('유한 결합회차 검증 완료·개발 tradeoff·운영 미채택','학습 사례12개 에이전트 관찰 완료·사람 검수 아님').replace('새학습/미디어decode/다운로드/API/paid/서버변경0','새학습/API/paid/서버변경0·실제 RGB108장 decode')
body='''![고정 예측과 추가 후보의 결합](figures/linear_union_flow.svg)

**그림 1.** 정책은 고정하고 학습 사례의 프레임만 별도 관찰했습니다. 새 모델 성능 검증을 뜻하지 않습니다.

## 요약

**쉽게 말하면:** AI 참조와 일치하는 추가 후보에도 화면 변화가 모호한 사례가 있었고, 미일치 후보에도 음식 옮기기 같은 국소 변화가 있었습니다. 반복 동작과 의미 있는 전환을 이번 표본만으로 분리할 수 없습니다.

## 1. 질문과 범위

선택된 결합정책의 train-only 사례12개를 봅니다. 성공·실패 범주별6개씩, 범주 안에서 원본당 최대1개인 기존 결정적 목록을 그대로 사용했습니다. 12사례·10클립·108실제 RGB프레임입니다. 전체117후보의 비율 추정이나 원인 검증이 아닙니다.

## 2. 정답 자료

D 미검수 AI 참조입니다. 개별 reviewed:false를 보존했고 관찰 기록의 agent_visual_reviewed:true는 사람 검수와 별개입니다. 각 사례의 정확한 video OID·원본 OID·labels_path·project_path는 observations.json에 있습니다. AI 일치/미일치 범주를 알고 관찰했으므로 맹검도 아닙니다.

## 3. 방법과 비교 대상

후보 ±4초에서 실제1Hz9장씩 추출했습니다. FFmpeg native PTS/time base를 첫 프레임으로 보정했고 원본 좌표는 manifest offset을 더한 값입니다. 원본 전체 영상을 독립 재decode한 증거는 아닙니다. 소리와 연속 영상은 보지 않았습니다.

## 4. 측정 방법

추출 전 source7d714507, 표시 수정 전 sourcecc8d6996을 별도 커밋했습니다. 원본 추출 연락판의 긴 시각 주석이 겹쳐 표시용 v2만 생성했고, 원본 PNG·RGB·PTS·영수증은 그대로 보존했습니다. 108장 PNG/RGB 해시·PTS·원본 offset·요청 범위를 독립 검사했습니다. 표시본12장과2사례씩 묶은6판의 해시도 검사했습니다.

## 5. 결과

108장 검증 PASS, 추출 실패0, 새 학습·정책 변화0입니다. 결합정책 성능은 이전과 같습니다. 검증19 F1 34.34→36.56%, 전체125 정밀도63.58→63.06% 감소와 F1 34.72→35.97%를 함께 보고하며 운영 미채택입니다. 두 가족 누적30정책 이후 새로운 선택은 하지 않았습니다.

학습 배정은106클립·77원본이지만 native지원에 실제 정규화·loss 행을 제공한 범위는88클립·71원본·38374행입니다. 나머지18클립 및 완전히 제외된6원본은 별도 cohort addendum에 기록했고 과거 학습 수치·결과를 덮어쓰지 않았습니다.

## 6. 무엇을 놓쳤나 (사례)

'''
for row in rows:
 body+=f"### {row['case_id']} · {'AI 일치' if row['category']=='added_matched_ai_reference' else 'AI 미일치'}\n\nclip {row['at_clip_s']:.3f}초 → 원본(mapped) {row['at_original_s']:.3f}초. {row['observation']}\n\n![{row['case_id']} 실제9프레임]({row['viewed_artifact'].split(D.name+'/')[1]})\n\n"
body+='''## 7. 다음 단계에 주는 것 (제안)

제안: 압축18D가 버린 Mobile 특성 방향 정보를 보존하는 정규화 선형모델을 같은 학습행과 고정 예측 보존 규칙에서 시험할 수 있습니다. 아직 실행·선택·효과 검증하지 않았습니다. 연산량·후보 수·검증 반복 노출을 사전 고정해야 합니다. 관찰만으로 이 가설의 우수성을 주장하지 않습니다.

## 8. 한계

1Hz9장·범주를 아는 에이전트 관찰·학습 표본뿐입니다. 재료명·조리 단계명·정확한 의미 경계를 확정하지 않습니다. AI 미일치는 사람 기준 오탐 판정이 아니며 일치도 의미 정답 증명이 아닙니다. 다른 원본·독립 최종평가로 일반화하지 않습니다.

## 9. 재현과 산출물

visual_union_cases.py, render_visual_contacts.py, finalize_visual_review.py 및 runs/linear_union_visual_cases_v1, linear_union_visual_layout_v2, linear_union_visual_review_v1에 프레임·좌표·명령·로그·해시·관찰을 보존했습니다. 원본 미검수 입력은 수정하지 않았습니다. GPU는 재학습하지 않았고 유료 호출0입니다.

## 10. 결론과 남은 일

관찰 회차는 완료했습니다. 운영 채택과 의미 정답 검수는 완료하지 않았습니다. 검증19는 반복 노출한 개발 자료이며 다음 가설에도 독립 평가로 부르지 않습니다.
'''
header=header.replace('단독18D가 실패했어도 고정 Mobile에 먼 후보만 추가하면 상호 보완적인가','학습 사례12개의 실제 화면에서 어떤 변화와 반례가 보이는가').replace('초기125클립/96원본; 선택19/19원본·학습106은 기술적 보고만·과거4 제외','학습 사례12개·10클립·108프레임; 과거4 제외').replace('기존1Hz=분당60장 cache·추가 프레임판독0·3score×5threshold=15조합','후보±4초·1Hz9장×12사례=108장; 새 선택정책0').replace('실행 전 source b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039 · linear_union_freeze.json · 실행시blob일치assert','추출 전 source7d714507 · 표시 전cc8d6996 · visual_union_cases_freeze.json')
body+='\n## 정정 이력\n\n2026-10-26 최초 관찰 보고. 원본 추출 연락판의 긴 시각 주석 겹침은 표시용 v2에서만 수정했습니다. 과거 추출 영수증과 사람 검수 상태는 보존했습니다. 학습 배정106/77과 실제loss88/71을 별도로 명시했습니다.\n'
(D/'visual_union_report.md').write_text(header+body,encoding='utf-8')
print('PASS 12 observations,108 frame verification; raw receipts preserved')
