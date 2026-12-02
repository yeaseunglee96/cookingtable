
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Final Korean report of the matched, actually completed benchmark."""
import json,math
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Spacer,PageBreak,Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle

ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file());SRC=ROOT/'experiments/boundary_detection/all_methods_20261013';OUT=ROOT/'docs/reports/pdf/all_methods_completed_20261013';OUT.mkdir(parents=True,exist_ok=True)
d=json.loads((SRC/'summary.json').read_text(encoding='utf-8'))
if d['status']!='complete':raise RuntimeError('Every condition must finish before publishing')
pdfmetrics.registerFont(TTFont('Ko','C:/Windows/Fonts/malgun.ttf'));pdfmetrics.registerFont(TTFont('KoB','C:/Windows/Fonts/malgunbd.ttf'))
blue=colors.HexColor('#173E62');teal=colors.HexColor('#087F83')
styles={'head':ParagraphStyle('head',fontName='KoB',fontSize=18,leading=24,textColor=blue,spaceAfter=12),'body':ParagraphStyle('body',fontName='Ko',fontSize=9,leading=14,spaceAfter=8,wordWrap='CJK'),'small':ParagraphStyle('small',fontName='Ko',fontSize=7.8,leading=12,spaceAfter=7,wordWrap='CJK'),'cell':ParagraphStyle('cell',fontName='Ko',fontSize=7,leading=10,wordWrap='CJK'),'th':ParagraphStyle('th',fontName='KoB',fontSize=7,leading=10,textColor=colors.white,wordWrap='CJK')};story=[]
def p(t,style='body'):return Paragraph(escape(str(t)).replace('\n','<br/>'),styles[style])
def para(t,style='body'):story.append(p(t,style))
def page(t):
 if story:story.append(PageBreak())
 para(t,'head')
def table(head,rows,widths):
 t=Table([[p(x,'th')for x in head]]+[[p(x,'cell')for x in row]for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),blue),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#EFF5F8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]));story.append(t);story.append(Spacer(1,9))
rows=d['ranking'];s1=[r for r in rows if r['family']!='input_format'];inputs=[r for r in rows if r['family']=='input_format'or r['method']=='uniform_frames'];canonical=[r for r in rows if not r['alias_of']]
def rank(r,group,key='composite_score'):return 1+sum(x[key]>r[key]+1e-12 for x in group)
def f(x):return f'{x:.3f}'
page('전 방법 완주 벤치마크 | 최종 결과')
para('2026-10-13 · 77개 조건 · 74개 고유 입력 계획 · 고유 계획당 8회, 총 592회 모델 호출')
para('기존 불고기 986초 클립 전 구간(원본 26:00-42:26)을 대상으로 S1 후보 생성 → 422프레임 S2 선택 → gpt-6-luna low 판독 → 동일 S4 구간 복원 → 정답 비교까지 완료했다. 원본 YouTube 업로드 전체에 대한 실험은 아니다.')
table(['S1 순위','조건','경계 F1 ±5s','구간 IoU','누락률*','종합점수'],[[rank(r,s1),r['method'],f(r['boundary_f1_5s']),f(r['mean_action_segment_iou']),f"{100*r['step_omission_rate']:.1f}%",f"{100*r['composite_score']:.2f}"]for r in s1[:5]],[47,299,100,100,100,110])
para('종합점수 = 100 × [경계 F1(±5초) + 평균 행동 구간 IoU + (1 - 단계 누락률)] / 3. 같은 점수는 공동 순위다. 입력 형식 조건은 S1 선택 방법과 별도 표로 비교한다.')
para('* 같은 행동의 예측 구간과 정답 구간이 IoU 0.5 이상으로 일대일 매칭되지 않으면 단계 복원 실패로 집계한다. 행동이 전혀 출력되지 않은 경우와 구분하기 위해 label_absence_rate도 CSV에 저장했다. 평균 구간 IoU는 복원 실패 구간도 포함하며 미매칭은 0이다.')
para('정답은 추론 전에 동결한 Codex 시각 개발 참조다. 사람이 만든 독립 정답이 아니며, 빈 팬 상태를 제외한 6개의 큰 단계만 포함한다. 기름·마늘·추가 소스 등 짧거나 반복되는 투입의 누락을 이 수치로 입증할 수 없다. 각 조건 1회 실행이므로 작은 순위 차이를 일반적인 우열로 해석하지 않는다.','small')

for start in range(0,len(s1),24):
 page(f'S1 / 선택 정책 전체 순위 {start+1}-{min(start+24,len(s1))} / {len(s1)}')
 table(['순위','조건','F1 ±5s','구간 IoU','누락률*','점수','input','동일 입력 재사용'],[[rank(r,s1),r['method'],f(r['boundary_f1_5s']),f(r['mean_action_segment_iou']),f"{100*r['step_omission_rate']:.1f}%",f"{100*r['composite_score']:.2f}",f"{r['input_tokens']:,}",r['alias_of']or'']for r in s1[start:start+24]],[28,214,62,62,61,53,83,193])
 para('같은 986초, 422프레임, 512×288 타일, 9장 합성, 54프레임/호출, 같은 프롬프트·라벨·후처리. input은 해당 입력 계획의 실측 사용량이며, 재사용 조건은 원본 호출의 값을 공유한다. 실제 추가 호출·토큰은 0으로 별도 기록한다.','small')
 para('후보 목표는 3개/분(50개)이나 PELT·TW-FINCH 등은 고유 후보 수를 유지한다. 모든 조건의 최종 관측 프레임 예산을 동일하게 맞췄다. 세부 후보 수·시각·모든 프레임 선택은 method_registry.csv / plans.json에 있다.','small')

page('같은 프레임의 개별 / 4장 / 9장 입력')
table(['조건','F1 ±5s','구간 IoU','누락률*','점수','input','cached input'],[[r['method'],f(r['boundary_f1_5s']),f(r['mean_action_segment_iou']),f"{100*r['step_omission_rate']:.1f}%",f"{100*r['composite_score']:.2f}",f"{r['input_tokens']:,}",f"{r['cached_input_tokens']:,}"]for r in sorted(inputs,key=lambda x:-x['composite_score'])],[246,75,75,75,75,105,105])
para('uniform_frames가 512픽셀 폭 / 9장 합성 기준이다. 다른 입력 조건은 똑같은 균등 422프레임을 쓰며 폭 320·512·원본 854픽셀과 합성 용량만 바뀐다. 이 클립 원본은 854×480이다. 기존의 네이티브 1080p 실험과 다른 데이터·프롬프트·정답이며, 1080p 결과로 바꾸어 해석하지 않는다.')
para('592회 전체 실측 합계: input '+f"{sum(r['input_tokens']for r in canonical):,}"+' / cached input '+f"{sum(r['cached_input_tokens']for r in canonical):,}"+' / output '+f"{sum(r['output_tokens']for r in canonical):,}"+'. cached input은 input의 부분집합이며 합계에 다시 더하지 않는다.')
para('사용량은 CLI turn.completed 영수증 기준으로 시스템 프롬프트·스키마·이미지·반복 문맥을 포함한다. 순수 이미지 토큰 및 달러 비용은 분리·추정하지 않았다. 전송 재연결과 일부 두 배 수준의 사용량도 삭제·보정하지 않았다. 경과 시간은 순수 모델 지연이 아니다.','small')

page('경계 허용오차에 따른 순위 민감도')
table(['조건 (기본 상위 12)','±1s 순위 / 점수','±2s 순위 / 점수','±5s 순위 / 점수'],[[r['method'],f"{rank(r,s1,'composite_score_1s')} / {100*r['composite_score_1s']:.2f}",f"{rank(r,s1,'composite_score_2s')} / {100*r['composite_score_2s']:.2f}",f"{rank(r,s1)} / {100*r['composite_score']:.2f}"]for r in s1[:12]],[300,152,152,152])
para('IoU·누락률은 유지하고 경계 F1의 허용오차만 바꿨다. 기본 순위는 ±5초이며 결과를 보고 유리한 허용오차로 바꾸지 않았다. 모든 조건의 민감도 결과는 ranking_sensitivity.csv에 저장했다.')
para('10초 간격 보조 관측과 긴 상태 구간 때문에 ±5초는 비교적 관대한 기준이다. 작은 투입 단계에 필요한 시간 정확도는 ±1·2초, 짧은 사건별 정답, 전체 영상 사람 주석으로 추가 검증해야 한다.')

page('단계별 구간 복원 근거')
best=s1[0]
table(['정답 단계','정답 구간 (클립 초)','최상위 조건 IoU','복원 실패'],[[s['reference']['label'],f"{s['reference']['start_s']:.3f}-{s['reference']['end_s']:.3f}",f(s['iou']),'예'if s['missed']else'아니오']for s in best['steps']],[270,200,160,126])
para('빈 팬 구간은 단계 IoU와 누락률에서 제외하지만, 팬 상태가 바뀌는 경계 자체는 경계 F1 평가에 포함한다. 같은 행동 구간이 여러 번 나타나도 예측 구간 하나로 여러 정답을 맞추지 않도록 최대 IoU 일대일 매칭을 사용한다.')
para('각 조건의 result.json에는 예측 구간 전체, 단계별 IoU, ±1/2/3/5/10초 경계 매칭, unknown 프레임 수가 있다. frame_labels.json과 manifest의 이미지 경로로 해당 판단을 원본 관측에 대조할 수 있다. 미매칭 원인은 관측 부족·분류 오류·경계 이동·과분할일 수 있으며, 이 보고서는 원인을 자동으로 동일시하지 않는다.')

page('토큰 DB: 실행 회차·배치·시도별 기록')
table(['구조','내용'],[['기존 pipeline_run','실행 단위 input_tokens / output_tokens 합계 유지'],['새 model_call_usage','실험·조건·repeat_index·batch_index·attempt_index별 실제 영수증'],['사용량 필드','input / cached input / cache write / output / reasoning output / total'],['미확보 사용량','0으로 만들지 않고 NULL / unavailable로 저장'],['model_usage_by_round','조건·회차·모델·출처별 합계 및 측정/미측정/실패 수'],['중복 방지','같은 영수증 재수집은 중복 삽입하지 않음. 최종 영수증 사본과 attempt_* 원본 중복 제거'],['보존 정책','원본 영수증은 수정·삭제하지 않음. 보완 근거가 생기면 새 기록으로 연결']],[215,541])
para("조회: SELECT * FROM recipe_pilot.model_usage_by_round WHERE experiment_key = 'all_methods_20261013' ORDER BY condition_key, repeat_index;")
para('repeat_index 0이 첫 회차다. measured_total_tokens는 확보한 값의 합계이고 complete_total_tokens는 기록된 시도에 미측정 사용량이 없을 때만 값이 있다. 사용량 출처가 둘 이상이면 출처별 행을 함께 합산한다.')
para('기존 DB 29개 테이블의 전체 행 지문이 이전 검증 값과 모두 일치했다. 신규 구조는 30개 테이블 / 3개 뷰이며 기존 모델·주석·검토 데이터를 변경하지 않았다. schema 및 portable 전체 테스트와 재시도·캐시·미측정·append-only·migration 반복 적용 검증을 통과했다.','small')

page('방법 재구현·재현성·해석 범위')
para('PDF 원본 코드는 제공되지 않았다. 기존 저장소 구현, ruptures 표준 분할기, 공개 TW-FINCH 코드를 사용했고 이름만 알려진 방법은 명시적으로 재구현했다. Graph permutation adaptation, RTP-inspired recursive partition, ABD smoothing, half-half와 temporal tree는 원 PDF와 동일한 성능 재현이라고 주장하지 않는다.')
para('주요 구현: grayscale 인접 차분; HS24×16·V16 히스토그램 및 전체/중앙/고정/추적 ROI; 앞뒤 3/5/10초 평균 HSV·CLIP·DINO 거리; 순위 융합·투표·구간별 quota·persistence; K-means와 시간 가중; L2/RBF PELT·binary·bottom-up·window·시간 트리; TW-FINCH native level; graph permutation; CLIP text state probe; 이미지 입력 형식.')
para('CLIP은 ViT-B/16 LAION2B, DINO는 facebook/dinov2-base CLS 특징을 실제 추출했다. 새 학습이나 파인튜닝은 없다. 입력은 2fps, 구조 분할기는 1fps DINO를 사용한다. 경계 탐지·전역 후보 배분·앞뒤 창은 오프라인 평가이며 온라인 처리 성능을 입증하지 않는다.')
para('source_code_sha256에 대응하는 runner_at_detection.py를 동결해 보존했다. 후속 변경은 입력 캐시 안전 검사·기록·평가/보고 기능이며 탐지 설정을 결과에 맞춰 재튜닝하지 않았다. source 영상·참조 SHA, 선택 프레임, 입력 이미지 4,352개의 해시와 PNG 무결성, 환경·가중치 모델 식별, 호출 JSON/로그/영수증을 남겼다.')
table(['파일','내용'],[['ranking.csv / ranking_sensitivity.csv','전체 기본 순위 및 경계 허용오차별 순위'],['method_registry.csv / plans.json / protocol.json','방법 정의, 후보·선택 시각, 입력 파라미터'],['results/<method>/result.json / frame_labels.json','전체 구간·단계별 매칭·프레임별 모델 판단'],['calls/<method>/<batch>/receipt.json','실측 사용량·재연결·응답 유효성'],['input_integrity.json / environment.json','이미지 검증 및 재현 환경'],['db/migrations/001_model_call_usage.sql / db/queries.usage.sql','DB 적용 SQL 및 토큰 조회']],[326,430])
para('다음 검증은 다른 주방·메뉴의 전체 사람 정답, 짧은 필수 단계와 객체 상태의 독립 주석, 같은 실제 토큰 예산, 반복 실행이다. 이 개발 클립의 순위를 신규 요리의 보편적 우열로 확대하거나 학습된 AR/TAS 모델 성능으로 해석하지 않는다.','small')
def footer(c,doc):
 c.setStrokeColor(teal);c.line(42,37,798,37);c.setFont('Ko',8);c.setFillColor(blue);c.drawString(42,24,'Robotable | 실제 완주 벤치마크 | 2026-10-13');c.drawRightString(798,24,str(doc.page))
doc=SimpleDocTemplate(str(OUT/'benchmark_completed.pdf'),pagesize=(840,594),leftMargin=42,rightMargin=42,topMargin=35,bottomMargin=49,title='전 방법 완주 벤치마크 결과',author='Robotable research')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(OUT/'benchmark_completed.pdf')
