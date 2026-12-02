"""Post-run reporting and registry append, never change frozen model results."""
import csv,html.parser,io,shutil,subprocess
import numpy as np
from common import *
def main():
 run=H/'runs/events_v1';cfg=read(H/'protocol.json');fr=read(run/'selection_freeze.json');verify=read(run/'verification.json');assert verify['status']=='PASS';receipt=read(run/'report-receipt.json');vs=videos();summary=read(run/'results_summary.json')
 for name in ['common.py','extract.py','experiment.py','predict.py','report.py','verify.py']:
  assert sha(H/name)==fr['source_hashes'][name],name
 train=[e for v in vs if v['split']=='train' for e in events(v) if e['eligible']];case=next(v for v in vs if v['id']==cfg['case']);diagnostic=dict(training_eligible_events=len(train),training_events_up_to1s=sum(e['end_s']-e['start_s']<=1 for e in train),training_duration_median_s=float(np.median([e['end_s']-e['start_s'] for e in train])),training_adding_melted_butter_events=sum(e['label']=='Adding melted butter' for e in train),case_240_265={})
 for arm in cfg['arms']:
  z=np.load(run/(arm+'_all_eval_scores.npz'));p=z[cfg['case']]
  if arm.startswith('spatial5'):t=np.load(H/'features5'/(case['id']+'.npz'))['timestamps_s']
  else:t=np.load(GEMMA/'features'/(case['id']+'.npz'))['timestamps']
  score=np.sqrt(p[:,0]*p[:,1]);diagnostic['case_240_265'][arm]=dict(max_center_event_score=float(score[(t>=240)&(t<=265)].max()),threshold=fr['validation_selection'][arm]['threshold'])
 dump(run/'diagnostic.json',diagnostic)
 generated=run/'report.generated.md'
 if not generated.exists():shutil.copy(run/'report.md',generated)
 report=generated.read_text(encoding='utf-8')
 report=report.replace('verify.py --run <새Run>','verify_v3.py --run <새Run>')
 report=report.replace('index.csv는타세션선점중이라등록대기기록을별도로보존한다.','index.csv는 타 세션 선점 종료를 확인한 뒤 별도 선점하여 새 실험 한 행을 등록했다.')
 report+='''

## 실패 사례 진단과 재현 확인

240–265초의 다섯 AI 투입 참조는 모든 조건에서 검출되지 않았다. 최종 선택 모델은 해당 영상 전체의 평가 가능 투입23개도 검출하지 못했다. 5fps 가지는 일부 움직임에 반응하지만 검증에서 선택한 임계값에 크게 못 미쳤다. 대상 영상의 임계값을 낮추거나 라벨을 변경하지 않았다.

학습 가능한 투입 참조108개 중1초 이하 사건은7개뿐이고, 투입 길이 중앙값은4초다. 학습 분할에 `Adding melted butter` 라벨은0개였다. 짧은 반복 투입의 학습 사례 부족과 고정 화면 특징의 정보 손실을 후속 가설로 볼 수 있다. 어느 요인이 원인인지는 이번 비교만으로 확정할 수 없다. 손·숟가락·출발 용기·받는 그릇 관계를 직접 검출한 실험은 아직 아니다. ROI/관계 특징과 짧은 투입 사례를 분리해 비교할 필요가 있다.

초기 검증기는 확률과 거리(초)에 같은 절대오차0.002를 적용해 실패했다. 두 번째 검증에서도 일부 거리 값이 혼합 허용오차를 넘었다. 원본 검증기와 두 실패 로그를 보존했다. 최종 verify_v3.py는 저장된TF32 CUDA 출력 재현, CPU와엄격FP32 CUDA의 raw 출력 비교, 비선형 거리 변환 후 차이 측정, 실제 복호·매칭 결과 비교를 나누어 검사한다. 모델 가중치·프로토콜·선택·점수 배열은 변경하지 않았다.

최종 검증: 저장된GPU 점수80배열 재현 최대차이0. CPU 대 엄격CUDA raw 출력 최대차이1.72e-5, TF32 대 CPU 확률 최대차이0.000366, 거리 최대차이0.06153초였다. 확률·거리 차이에 따른TP/FP/FN 변화는 전 조건·모든 분할에서0이었다. 정상화8개를 TRAIN만으로 다시 계산하고, 독립 augmenting-path 매칭432행 및 라벨 파일을 읽지 않는 사례 추론 재현을 통과했다. 이는 같은 에이전트의 수치 재현 확인이며 사람 검수가 아니다.

실행 소스는 `source/`, 검증 수정과 최종 실행 래퍼는 `source-postverification/`에 보존한다. 기존 완료Run 재검증은 verify_v3.py를 직접 실행하고, 새 실험은 run.py --run <새이름>으로 실행한다. 수치 캐시만 사용하는 추론은 predict.py --help를 참고한다. 최종 모델이 선택되기 전 실행한 초기 러너의 실패 기록은 삭제하지 않는다.
'''
 (run/'report.md').write_text(report,encoding='utf-8')
 # Preserve initial readme, then publish outcome without pretending a detection gain.
 if not (H/'README.initial.md').exists():shutil.copy(H/'README.md',H/'README.initial.md')
 text='''# AI50 반복 투입 사건 TCN 실험 결과

**실험 완료. 250초 주변 반복 투입을 검출하지 못했다.** AI50만으로4조건×2seed, 투입 전용TCN8개를학습했다. `bcf4b4eacff3`의240–265초 미검수AI 투입참조5개중검출0개다. 대상영상은학습·정상화·체크포인트·모델·임계값선택에서제외했다.

[영상·그래프 함께 보기](runs/events_v1/review.html) · [전체 보고서](runs/events_v1/report.md) · [사건별 수치](runs/events_v1/case_240_265.json) · [수치 검증](runs/events_v1/verification.json)

| 시간 범위 | 선택 검증15편 사건F1@tIoU0.3 | 개발test4편 |
|---|---:|---:|
| Gemma1fps 앞뒤3초 | 26.67% | 22.64% |
| Gemma1fps 앞뒤7초 | 20.34% | 16.09% |
| 공간·움직임+Gemma5fps 앞뒤1.4초 | 23.90% | 10.26% |
| 공간·움직임+Gemma5fps 앞뒤3초 | 20.22% | 12.77% |

전체영상을훑되 각시점의국소문맥을본다. 5fps 앞뒤1.4초는15개관측, 앞뒤3초는31개관측이다. 같은시점이여러판단의문맥에포함될수있다. 비인과모델로서실시간에서는미래문맥만큼지연이필요하다. 직전차분과이전시점Gemma hold는추가과거관측을참조한다.

검증에서선택된앞뒤3초Gemma 모델의사건경계를기존134 경계와단순병렬결합하면 개발test 경계F1±1초는46.64%→39.77%로악화됐다. 사건F1과경계F1은다른지표다. 새분기를운영기본값으로채택하지않는다. 학습108개사건중1초이하7개, 녹인버터투입라벨0개다. 짧은사건과물체관계특징부족은후속검증할가설이다.

50원본65클립/30·16·4분할유지, 기존32편입력0, reviewed:false변경0. AI참조일치도이며사람/회사정답성능이아니다. 대상은이미노출된실패를계기로한개발사례이고test4도이전실험에서노출됐다. 다른검증15편에서선택한설정을그대로적용했다.

5fps는고정ImageNet MobileNetV3Small의2×2공간풀링2304차원,3×3차분/RGB72차원과기존AI50 Gemma768+차이768의이전시점hold를결합한다. 손·숟가락추적기나5fps Gemma 재인코딩이아니다.4출력은투입중/중심확률과시작·끝까지거리다. 가까운시작·끝쌍에기존2초경계NMS를적용하지않는다.

재현: 선행134의runtime/Scripts/python.exe로 extract.py → run.py --run <새Run>. 완료Run 수치재검증은 verify_v3.py --run events_v1. 초기검증기실패2회와TF32 원인진단을보존했고, 모델·선택·점수를변경하지않은최종검증을통과했다. 저장GPU점수80배열최대차이0,엄격CPU/CUDA raw최대차이1.72e-5,독립매칭432행·정상화8개·라벨없는추론재현통과. 세부차이와허용오차는verification.json에기록했다.

로컬미커밋·미공유산출물. 유료API호출0, Gitpush/merge없음. [Jira S15P31E109-141](https://ssafy.atlassian.net/browse/S15P31E109-141), Parent Epic1 / 대표Story31. 공통index는선점종료후별도선점해새행을등록했다. 원본128/134와다른세션파일은변경하지않았다.
'''
 (H/'README.md').write_text(text,encoding='utf-8')
 snap=run/'source-postverification';snap.mkdir(exist_ok=True)
 for name in ['verify_v2.py','verify_v3.py','run.py','finalize.py']:shutil.copy(H/name,snap/name)
 pre=R/'experiments/index.csv';raw=pre.read_bytes();rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))));row=dict(id=H.name,kind='experiment',family='boundary_detection',path=str(H.relative_to(R)).replace('\\','/'),title='AI50 반복 투입 사건 TCN과250초 사례 검증',status='completed',reference_status='unreviewed_ai_only_case_excluded_from_selection',report_path=str((run/'review.html').relative_to(R)).replace('\\','/'),depends_on=OLD.name,notes='S15P31E109-141;8models6400updates;5Hz106267observations;eventValF126.67pct devtest22.64pct;case0of5;parallel boundary46.64to39.77pct worsened;80GPU replay arrays exact;432 independent matching rows;CPU/strictCUDA checked;local uncommitted;API0;additional input134 local unregistered')
 if row['id'] not in {r['id'] for r in rows}:
  buffer=io.StringIO(newline='');w=csv.DictWriter(buffer,fieldnames=list(rows[0]),lineterminator='\n');w.writerow(row)
  assert raw.endswith(b'\n')
  with pre.open('ab') as f:f.write(buffer.getvalue().encode('utf-8'))
  assert pre.read_bytes().startswith(raw)
 dump(H/'index-registration.json',dict(status='registered',prior_index_sha256=__import__('hashlib').sha256(raw).hexdigest(),after_index_sha256=sha(pre),all_previous_bytes_preserved=True,row=row))
 pending=read(H/'index-pending.json');pending['status']='resolved_registered_after_other_session_release';pending['resolution']='Acquired own index claim after status showed no competing holder; appended only141 row';dump(H/'index-pending.json',pending)
 # Check local HTML resources and JavaScript syntax, without a browser/file network dependency.
 class Parser(html.parser.HTMLParser):
  def __init__(self):super().__init__();self.refs=[];self.inscript=False;self.script=''
  def handle_starttag(self,tag,attrs):
   if tag=='script':self.inscript=True
   self.refs += [v for k,v in attrs if k in ['src','href'] and not v.startswith(('http','#'))]
  def handle_endtag(self,tag):
   if tag=='script':self.inscript=False
  def handle_data(self,data):
   if self.inscript:self.script+=data
 p=Parser();p.feed((run/'review.html').read_text(encoding='utf-8'));assert all((run/x).is_file() for x in p.refs),p.refs
 script=run/'visual-audit/review-script-check.js';script.write_text(p.script,encoding='utf-8');r=subprocess.run(['node','--check',str(script)],capture_output=True,text=True);assert r.returncode==0,r.stderr
 dump(run/'visual-qa.json',dict(status='PASS',graph='figures/case_240_265.png',graph_visual_inspected=True,source_frames='visual-audit/source_frames_247_259.png',source_frames_visual_inspected=True,font='Pretendard bundled as TTF; SVG glyphs converted to paths',html_local_resources=p.refs,javascript_syntax='node --check PASS',review='same-agent image inspection and static local HTML validation; no independent human review',case_events_matched=receipt['case_matched']))
 provenance=dict(git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),branch=subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip(),dataset_sha256=sha(OLD/'data/dataset.json'),gemma_feature_hashes={v['id']:sha(GEMMA/'features'/(v['id']+'.npz')) for v in vs},prior134_selection_freeze_sha256=sha(GEMMA/'runs/ai50_signals_v1/selection_freeze.json'),frozen_model_source_unchanged=True,verification_repair_only=True,all_checkpoint_hashes_unchanged=all(sha(run/p)==h for p,h in fr['checkpoint_hashes'].items()),original_failure_logs=['verify.py.log','verify_v2.py.log'],final_verifier_sha256=sha(H/'verify_v3.py'),postprocessing_run_wrapper_sha256=sha(H/'run.py'),protocol_unchanged=sha(H/'protocol.json')==fr['protocol_sha256'],paid_provider_calls=0)
 dump(run/'provenance.json',provenance)
 print(dict(finalized=True,index_registered=True,case_hit=receipt['case_matched'],case_total=receipt['case_references']))
if __name__=='__main__':main()
