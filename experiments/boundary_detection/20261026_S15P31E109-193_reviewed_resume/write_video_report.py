"""Close the8-original video pilot and preserve the explicit AI100 scope transition."""
import csv
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import numpy as np
H=Path(__file__).resolve().parent;R=H.parents[2];V=H/'runs/video_compare_v2'
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
base=read(V/'frozen_subset_baselines.json');res=read(V/'results.json');proto=read(V/'protocol.json');receipts=read(V/'extraction_receipts.json');verify=read(H/'verification_video_features.json');weights=read(V/'weights_receipt.json')
assert read(H/'runs/input_pairing_verification_v1/verification.json')['status']=='PASS'
with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest={x['video_id']:x for x in csv.DictReader(f)}
old=H/'runs/video_compare_v1';log=(old/'sha256-03c4a9ca683f.decode_stderr.log').read_text('utf-8');times=np.array([float(x) for x in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)])
target=np.linspace(4.5,5.5,16);ix=np.searchsorted(times,target);previous=np.maximum(0,ix-1);indices=np.where(abs(times[previous]-target)<abs(times[ix]-target),previous,ix)
new=np.arange(int(np.argmin(abs(times-target[0]))),int(np.argmin(abs(times-target[0])))+16)
dump(old/'failure_component_diagnostic.json',{'recorded_at':datetime.now(timezone.utc).isoformat(),'recorded_after_execution':True,
 'kind':'reconstructed_first_failed_window_from_source_order_and_saved_PTS','video_oid':manifest['sha256-03c4a9ca683f']['oid'],'media_path':manifest['sha256-03c4a9ca683f']['path'],
 'source_start_s':float(manifest['sha256-03c4a9ca683f']['source_start_s']),'clip_relative_candidate_s':2.0,'offset_s':3.0,'side':'post','center_s':5.0,
 'requested16targets_s':target.tolist(),'old_selected_indices':indices.tolist(),'old_selected_actual_pts_s':times[indices].tolist(),
 'old_distinct_count':len(set(indices)),'old_duplicate_excess':16-len(set(indices)),'old_max_grid_error_s':float(max(abs(times[indices]-target))),
 'new_selected_indices':new.tolist(),'new_selected_actual_pts_s':times[new].tolist(),'new_distinct_count':16,
 'cause':'nearest-to-each-target half-frame ties with rounded PTS/float comparisons can alternate to repeated indices; newpolicy uses neareststart+consecutive16, not assert relaxation',
 'source_log_sha256':sha(old/'sha256-03c4a9ca683f.decode_stderr.log'),'original_failure_sha256':sha(old/'failure.json')})
stats={k:sum(r[k] for r in receipts) for k in ('decode_s','r3d_forward_and_input_output_s','matched2d_forward_and_input_output_s','wall_decode_both_encoders_cache_s')}
summary={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-193','round_status':'COMPLETE','research_complete':False,'promotion_allowed':False,
 'subset_videos':8,'reference_count':163,'source_groups':3,'metrics':{**{k:x['micro']['3'] for k,x in base.items()},**{k:x['micro']['3'] for k,x in res.items()}},
 'conclusion':'R3Dallfold parentfallback; matched2D precision/recall tradeoff, no improvement over current rescue pipeline established',
 'timing_s':stats,'decoded_frame_count':34256,'clip_count':1020,'encoder_frame_visits_each':16320,'torch_peak_allocated_bytes':max(r['peak_allocated_bytes'] for r in receipts),
 'verification':['verification_video_features.json','verification_video_sampling.json','runs/input_pairing_verification_v1/verification.json'],
 'raw_rgb_scope':'1020benchmark clip PTS/cache/source identity checked; actual rawRGBhash not recorded then. Separate8prefixclip prehook inversion+uint8quantization hash equality only.',
 'next_scope':{'task':'S15P31E109-200','root':'experiments/boundary_detection/20261026_S15P31E109-200_ai100','reason':'new user requested AI100 tests; stop new human16/8 model experiments at safe completed boundary'},
 'unexecuted_hypothesis':'RFS-motivated lowcapacity regularized verifier on16cached clips; paper read/plan only, no fitting or policy selection occurred',
 'remote_shared':False,'local_uncommitted':True,'paid_model_api_calls':0,'runpod_calls':0}
dump(H/'summary_video.json',summary)
dump(H/'pending_hypotheses.json',{'at':summary['at'],'status':'not_executed_due_new_user_AI100_scope','title':'Frozen representations with small regularized classifier and nestedsource selection',
 'source':{'title':'Rethinking Few-Shot Image Classification: a Good Embedding Is All You Need?','authors':['Yonglong Tian','Yue Wang','Dilip Krishnan','Joshua B.Tenenbaum','Phillip Isola'],'year':2020,'url':'https://arxiv.org/html/2003.11539v2','read_scope':'abstract,introduction,3.1 and beginning3.2; classifier ablation/full official code not reviewed'},
 'proposed_budget':'mobile-logit-only/full12diagnostic-feature linear classifier x3L2strengths,6conditions; proposed nestedsource6outer/5inner on16original cache, no encoder fitting',
 'actual_fitting':False,'actual_implementation':False,'next_task':'S15P31E109-200 has priority; do not autoapply old16plan toAI100 before input/split/budget audit'})
entries=[]
for root in ('video_encoder_smoke_v1','video_compare_v1','video_compare_v2','input_pairing_verification_v1'):
 for p in sorted((H/'runs'/root).rglob('*')):
  if p.is_file():entries.append({'path':str(p.relative_to(H)).replace('\\','/'),'bytes':p.stat().st_size,'sha256':sha(p)})
dump(H/'artifact_manifest_video.json',entries)
def row(name,x):
 m=x['micro']['3'];return f"|{name}|{m['precision']*100:.3f}|{m['recall']*100:.3f}|{m['f1']*100:.3f}|{m['tp']}/{m['fp']}/{m['fn']}|{x['fp_per_eligible_minute']:.3f}|{x['short_omission_rate']*100:.2f}|1회·가용8/3그룹|"
table='\n'.join([*[row(k,x) for k,x in base.items()],*[row(k,x) for k,x in res.items()]])
subset='\n'.join(f"|{i['oid']}|{i['group']}|{i['review_path']}|" for i in proto['subset'])
selected='\n'.join(f"|{name}|{f['held_group']}|{len(f['fit_ids'])}/{len(f['held_ids'])}|{str(f['selected']) if f['selected'] else 'parent fallback'}|{f['selection_reason']}|" for name,x in res.items() for f in x['folds'])
svg=(H/'figures/method_flow.svg').read_text('utf-8')
for a,b in [('원문·중복 검토','실제 가용8편 고정'),('UBoCo 방법·RTP 읽기','163참조 ·3source그룹'),('TW-FINCH·FlowGEBD 보류','16편 전체점수와 분리'),('동일 novelty 비교','영상/2D 같은 RGB창'),('local peak / 재귀 파서','16frame ·1.000–1.001초'),('학습 없는 12조건','R3D18 / frame평균'),('기존 예측 유지·보충','12규칙 제한비교'),('3초 밖 후보 / fit 선택','fit-only 선택·fallback'),('기준선 fallback 포함','미래3.5초·고프레임예산'),('개발 F1 증가 관측','추가개선 미확인'),('F1 50.26 → 52.23','3D=부모 /2D=P·R tradeoff'),('FP +31 · 운영 승격 없음','AI100 새사용자범위 전환')]:svg=svg.replace(a,b)
(H/'figures/video_flow.svg').write_text(svg,encoding='utf-8')
text=f'''# 고정 영상 표현은 같은 원본의2D 표현보다 경계를 잘 구분하는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 가용8편 제한 회차 완료, 다음 사용자범위 AI100으로 전환 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1; 다음AI100 Task -200 |
| 질문 | 단순 지속성proxy 실패 뒤 사전학습video 표현의 후보filter가 개선되는가 |
| 대상 | 실제원본있는8편·163경계·3source그룹; 나머지8포인터는 사전제외 |
| 정답 성격 | B 개인 사람 검수·human_reviewed_personal; 개별reviewed:true만 사용 |
| 평가 층 | 시간경계 후보filter; Kinetics 행동분류 정확도/의미판독 미측정 |
| 판독 주체 | R3D18 KINETICS400_V1 고정512특징 vs 같은RGB창 MobileNet576 frame평균; 새학습0 |
| 매칭 · 허용 오차 | 동일8편·동일최대개수1:1±1/3/5초; 주±3초·Hungarian검산 |
| 예산 | parent후보258개×offset2×side2=1032창,유효1020창×16frames; 각encoder16320frame visits;12gate조건×3sourcefold |
| 기준선 · 상한 | 같은8편 frozenMobile/rescue를재계산;16편 pooled점수와 분리; 후보pool 밖 FN52의 구제는 시험안함 |
| 개발 · 평가 분할 | 기노출가용8의unknown6편한그룹+known2그룹; outer제외fit에서만선택,최종봉인 |
| 코드 · 자료 | 로컬미커밋작업본; video_compare_v1실패→source/샘플링정책변경v2; artifact_manifest_video.json |
| 모델 · 비용 | 공식weights다운로드1회 {weights['bytes']}bytes; 새패키지0/전역변경0/API·agy·RunPod0; 금액미측정 |

![같은 RGB창의 두 표현 비교](figures/video_flow.svg)

그림1.다른입력예산/전처리/사전학습차이를고정1fps모델의우월성으로단순해석하지않는다.

## 요약

쉽게 말하면: 실제영상이있는8편에서같은RGB창을고정video encoder와2D frame평균에넣었다.3D규칙은fit조건을통과하지못해부모결과를그대로썼고,2D규칙은precision이올랐지만recall과F1이떨어졌다.현재보충방법을넘는개선은확인하지못했으며결과와실패를보존하고사용자가요청한AI100 테스트로전환한다.

## 1. 질문과 범위

[사례·gate회차](case_report.html)에서단순proxy6조건이전foldfallback이라표현가설을바꿨다.[EfficientGEBD 원문](https://arxiv.org/html/2407.12622v1)의선택2.2/2.3은시간·공간표현을함께다루는동기다.이번R3D18은원문CSN/DiffMixer와다르고encoder/head학습도없으므로논문재현이아니다.개별checkbox·CSV·원본·최종분할은변경하지않았다.

## 2. 정답 자료

사전고정한실원본8편과정확한라벨경로다.나머지8편은이번new-video실험에포함하지않았고새로운다운로드를하지않았다.아래8편/163참조만으로baseline과rescue도다시계산했다.16편/286참조의기존결과를대조숫자로붙이지않았다.

| 전체OID | source그룹 | 개별사람검수JSON |
|---|---|---|
{subset}

CSV/review/audit·특징hash와개별reviewed를재검증했다.새clip문맥이검수coverage를벗어나거나clipedge이면해당video feature를미측정으로두고parent예측을보존한다.그reference를FN분모에서삭제하지않는다.1032후보side창중유효1020개,미측정12개다.

## 3. 방법과 비교 대상

[공식Torchvision0.22 R3D18 문서](https://docs.pytorch.org/vision/0.22/models/generated/torchvision.models.video.r3d_18.html)와설치된torchvision0.22.1+cu128의enum/전처리를확인했다.실제weights URL은 [공식download](https://download.pytorch.org/models/r3d_18-b3b3357e.pth),SHA256는 `{weights['sha256']}`다.먼저batch1/2smoke에서유한512출력과VRAM을확인하고batch2를고정했다.

기존FFmpeg7.1의CUDA표면decode→0.065초이상간격선택→hwdownload→bilinear171×128resize를쓰며선택된실제PTS를저장했다.두encoder모두그RGB의동일112center crop을입력받는다.R3D는공식mean/std,2D는ImageNetmean/std를쓴다.2D112입력은보통224인MobileNet의표준크기재현이아닌matched-pixel대조다.모델capacity·pretraining·정규화도달라순수temporal convolution효과만분리한인과실험이아니다.

각parent후보전후±1.5/3초center에서1초16frame을추출하고pre/post embedding cosine거리로filter한다.각표현×offset2×quantile5/10/20%=12조건이다.모든기존예측을보존한이전gate와달리이번에는parent후보전체를거를수있다.두표현은동일후보pool/RGB시간범위/조건수/정책을쓴다.새encoder가보지않은pool밖FN은여전히남는다.

## 4. 측정 방법

outer source그룹을제외한fit후보의valid거리만으로quantilethreshold를정한다.fitP가parentfitP보다2pp이상높고fitR이fixedMobilefitR이상인조건중precision/F1/recall/고정순서로선택,없으면parentfallback이다.outer점수로재선택하지않는다.unknown6편을held하면fit은known2편뿐인극소조건이므로내부결과의대표성·안정성에강한한계가있다.새원본8점수의학습용fit정책은in-sample이며nested검증이라고부르지않는다.

batch2·FP32·TF32off·기존torch2.7.1+cu128/RTX4050 Laptop6GB를사용했다.오프라인미래최대3.5초+선택framejitter와추가decode/encoder비용이있다.기존cached-head속도와같은조건비교가아니다.

## 5. 결과

| 같은8편 방식 | P (%) | R (%) | F1 (%) | TP/FP/FN | FP/유효분 | 짧은누락 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|---:|---:|---|
{table}

R3D는3fold모두parentfallback이어서3D개선이아니다.matched2D는parent대비P+3.422pp/R−7.975pp/F1−0.325pp의tradeoff다.영상표현이일반적으로무효라는반증이아니라현재후보거리filter·작은그룹·전처리조건의개선미확인이다.

| 표현 | outer그룹 | fit/held 편 | 선택 | 사유 |
|---|---|---:|---|---|
{selected}

실측decode {stats['decode_s']:.3f}초,R3D입출력포함forward {stats['r3d_forward_and_input_output_s']:.3f}초,2D {stats['matched2d_forward_and_input_output_s']:.3f}초.원본읽기/두encoder/캐시저장wall합 {stats['wall_decode_both_encoders_cache_s']:.3f}초다.이는새feature가없던회차의선택clip추출비용이며OS/driver cache를비운cold수치가아니다.모델load/warmup {read(V/'environment.json')['model_load_and_warmup_s']:.3f}초와최초weightsdownload/load21.201초는별도다.초기후보생성은기존캐시를읽었으므로원본→최종S1전체파이프라인RTF가아니다.torch최대allocated {summary['torch_peak_allocated_bytes']/1048576:.2f}MiB이며NVDEC/driver포함총VRAMpeak는측정하지않았다.

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 관측과처리 |
|---|---|---|
|v1 sampling실패|기타|최근접각target선택의half-frame tie/반올림으로16요청→11distinct,중복excess5.첫실패는저장PTS+원래source순서로사후재구성한것이며원본failure는보존|
|v2 sampling정책변경|기타|neareststart+연속16선택으로변경,assert16distinct/maxgrid오차<0.04유지.동일8편분모유지하며새run/source/hash로기록|
|rawRGB미기록|관측 안 함|당시1020clip의rawRGBhash는없다.공유tensor구축source·동일PTS/cacheidentity와후술대표8검증의범위를구분|
|3Dfallback|신호 무반응|fitP/R조건을만족한R3D거리gate없음.원문video모델전체나fine-tuning효과를시험한것은아님|
|작은fit/source편중|기타|3그룹중unknown6/known1/known1이라한outer의fit2편만남음.단순fold이름이독립일반화증거는아님|

## 7. 다음 단계에 주는 것

동일거리threshold를무의미하게확장하지않는다.고정표현의작은정규화classifier를다음가설로원문탐색했지만새사용자가AI영상100편테스트를요청해사람16편linear학습은**구현/실행하지않았다**.pending_hypotheses.json에읽은범위와미실행계획을남겼다.

현재모든GPU/검증process는종료됐고자료를보존한안전경계다.다음Task S15P31E109-200에서최신AI100manifest/129clip·미검수AI참조·closedguards·기존분할/노출·원본캐시가용량을먼저감사한다.그자료를사람정답/독립최종평가로승격하지않는다.새사용자범위가현재우선이며본인체크·원본은그대로다.

## 8. 한계

가용성으로선택한개발8편이고16편전체/새촬영일반화를대표하지않는다.같은개발데이터를여러번본후가설을추가한노출이있다.작은3source와in-sample fit선택,서로다른backbone/pretraining/norm이함께작용한다.기존부모pool밖FN52에대한densevideo검출은하지않았고의미분류도측정하지않았다.

Torchvision라이브러리의BSD3-Clause는 [공식LICENSE](https://github.com/pytorch/vision/blob/v0.22.1/LICENSE)에서확인했다.[공식모델안내](https://docs.pytorch.org/vision/0.22/models.html)는pretrainedweights와trainingdataset의조건이별개일수있음을명시한다.일괄라이선스확인완료라고표시하지않으며weights는Gitignored로컬runtime에만있고재배포/운영배포하지않았다.

## 9. 재현

run마다source snapshot/모델SHA/정확subset/참조hash를보존했다.실패v1→정책변경v2와samplingverifier를연결한다.verification_video_features.json은1020clip의실PTS16distinct·연속index·span1.000–1.001초·최대grid오차0.033334초,34256decodeframes,cachehash·모든savedfit/held/finalHungarian·그룹/quantile선택을PASS했다.

별도input_pairing_verification_v1은8원본prefix각16frame에서실제두modelprehook입력을역mean/std→×255→round/clamp uint8로복원해원RGB/3D/2D의SHA를대조,PASS했다.이는사후대표8clip의양자화후byte동등검증이며당시1020전체rawRGBhash를소급생성한것이아니다.1020PTS검증과8RGB검증을분리한다.원본byte/검수체크·benchmarkcache는변경하지않았다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
|2026-10-26|v1실패의component재구성|targets/indices/actualPTS/11distinct/중복5/maxdelta를사후addendum으로보존|
|2026-10-26|neareststart連続16のv2|샘플링정책변경·source/failedhash연결,품질지표를본뒤조건변경아님|
|2026-10-26|저장PTS검증59window정정|메시지84는오기,실제verification_video_sampling.json의59를원본대로보존|
|2026-10-26|대표8RGB후검증범위명시|1020전체동등입력의사후확정으로과장하지않음|
|2026-10-26|AI100최신지시로범위전환|사람16/8결과·실패보존,새미검수AI실험은-200에서분리|
'''
(H/'video_report.md').write_text(text,encoding='utf-8')
with (H/'README.md').open('a',encoding='utf-8') as f:f.write('\n후속 사례/gate와가용8편 영상표현 비교를 보존했다: [사례 보고서](case_report.html), [영상 표현 보고서](video_report.html). 새사용자 AI100지시가 우선이며 Task200 전용경로에서 입력/분할 감사를 시작한다.16편linear계획은 미실행이다.\n')
print('VIDEO_REPORT_WRITTEN')
