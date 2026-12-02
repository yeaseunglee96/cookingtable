"""Discover ingredient-independent cooking-stage vocabulary from <=20 sampled frames/video."""
import argparse, csv, hashlib, json, math, os, re, shutil, subprocess, time, uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import jsonschema
BASE = Path(__file__).resolve().parent
REPO = BASE.parents[2]
MODEL = 'gpt-6-luna'
EFFORT = 'medium'
VERSION = 'open-stage-vocabulary-v1'
PROMPT_VERSION = 'open-stage-vocabulary-v2'

def now(): return datetime.now(timezone.utc).isoformat()
def save(p, data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(p)
def read(p): return json.loads(Path(p).read_text(encoding='utf8'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def inventory():
    rows=list(csv.DictReader((REPO/'video/manifest.csv').open(encoding='utf-8-sig')))
    registered={r['oid'].split(':')[-1] for r in rows}
    for source in sorted((REPO/'video').glob('*/source.json')):
        record=read(source).get('catalog_record')
        if record and record['oid'].split(':')[-1] not in registered:
            rows.append(dict(record,catalog_origin='source.json'))
            registered.add(record['oid'].split(':')[-1])
    previous=read(BASE/'inventory.json') if (BASE/'inventory.json').exists() else []
    identifiers={r['oid']:r['video_id'] for r in previous}
    next_id=max([int(v[1:]) for v in identifiers.values()]+[0])+1
    result=[]
    for index,row in enumerate(rows,1):
        oid=row['oid'].split(':')[-1];p=REPO/row['path'];kind='working_file'
        if not p.is_file():
            matches=list((REPO/'video').glob('*'+oid[:12]+'/*.mp4'))
            p=next((q for q in matches if oid[:12] in q.name),p)
        if p.is_file() and p.stat().st_size<1024:
            p=REPO/'.git/lfs/objects'/oid[:2]/oid[2:4]/oid;kind='lfs_object'
        status='ready' if p.is_file() and p.stat().st_size>1024 else 'missing_media'
        if oid not in identifiers:identifiers[oid]=f'V{next_id:03d}';next_id+=1
        result.append(dict(row,video_id=identifiers[oid],oid=oid,resolved_path=str(p),media_source=kind,status=status))
    save(BASE/'inventory.json',result);return result

def prepare(row):
    folder=BASE/'videos'/row['oid'][:12];folder.mkdir(parents=True,exist_ok=True)
    if (folder/'selection.json').exists():
        data=read(folder/'selection.json')
        if data['oid']==row['oid'] and data['version']==VERSION and (folder/'sheet.jpg').is_file():return row['video_id'],len(data['frames'])
    p=Path(row['resolved_path'])
    if sha(p)!=row['oid']:raise ValueError('Source hash differs: '+row['video_id'])
    cap=cv2.VideoCapture(str(p));cv2.setNumThreads(1)
    if not cap.isOpened():raise ValueError('Cannot decode '+row['video_id'])
    fps=cap.get(cv2.CAP_PROP_FPS);duration=float(row['duration_s']);step=max(1.,duration/120.)
    times=np.arange(0,max(0.001,duration-1/max(fps,1)),step)
    hists=[];actual_times=[]
    try:
        for second in times:
            cap.set(cv2.CAP_PROP_POS_MSEC,float(second)*1000);ok,frame=cap.read()
            if not ok:continue
            small=cv2.resize(frame,(240,135));hsv=cv2.cvtColor(small,cv2.COLOR_BGR2HSV)
            hist=cv2.calcHist([hsv],[0,1,2],None,[12,8,8],[0,180,0,256,0,256]).ravel()
            hist/=max(hist.sum(),1);hists.append(np.sqrt(hist));actual_times.append(float(second))
        if not hists:raise ValueError('No decoded sample frames')
        features=np.stack(hists);n=len(features);budget=min(20,n)
        selected=set(round(q*(n-1)) for q in np.linspace(0,1,min(5,budget)))
        scores=np.r_[0,np.linalg.norm(np.diff(features,axis=0),axis=1)]
        gap=max(1,n//100)
        for k in np.argsort(-scores):
            if len(selected)>=min(12,budget):break
            if all(abs(int(k)-j)>=gap for j in selected):selected.add(int(k))
        while len(selected)<budget:
            distances=np.min(np.stack([np.linalg.norm(features-features[j],axis=1) for j in selected]),axis=0)
            temporal=np.min(np.stack([np.abs(np.arange(n)-j)/max(n-1,1) for j in selected]),axis=0)
            utility=distances+0.15*temporal;utility[list(selected)]=-1
            selected.add(int(np.argmax(utility)))
        selected=sorted(selected);portrait=int(row['height'])>int(row['width'])
        tile=(288,512) if portrait else (512,288);header=30;cols=min(4,len(selected));rows=math.ceil(len(selected)/cols)
        sheet=Image.new('RGB',(cols*tile[0],rows*(tile[1]+header)), '#f4f4f4');draw=ImageDraw.Draw(sheet)
        font=ImageFont.truetype('C:/Windows/Fonts/consola.ttf',18);frames=[]
        for j,k in enumerate(selected):
            second=actual_times[k];cap.set(cv2.CAP_PROP_POS_MSEC,second*1000);ok,frame=cap.read()
            if not ok:raise ValueError('Cannot reread selected frame')
            image=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));image=ImageOps.pad(image,tile,method=Image.Resampling.LANCZOS,color='black')
            x,y=(j%cols)*tile[0],(j//cols)*(tile[1]+header);frame_id=f"{row['video_id']}_F{j+1:02d}"
            draw.text((x+6,y+5),f'{frame_id}  t={second:.2f}s',font=font,fill='black');sheet.paste(image,(x,y+header))
            frames.append(dict(frame_id=frame_id,time_s=round(second,6),selection='temporal_anchor' if k in {round(q*(n-1)) for q in np.linspace(0,1,min(5,budget))} else 'change_or_histogram_diversity'))
        sheet.save(folder/'sheet.jpg',quality=92)
        data=dict(version=VERSION,oid=row['oid'],video_id=row['video_id'],source_path=row['path'],resolved_path=str(p),
                  scan_frames=n,scan_step_s=step,frames=frames,sheet_sha256=sha(folder/'sheet.jpg'),
                  selection_purpose='scene variety, not HSV accuracy evaluation',human_ground_truth=False)
        save(folder/'selection.json',data);return row['video_id'],len(frames)
    finally:cap.release()

STR={'type':'string'}
def obj(properties):return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
def arr(item):return dict(type='array',items=item)
SCHEMA=obj(dict(frames=arr(obj(dict(frame_id=STR,visible_action=STR,visible_state=STR,term_codes=arr(STR),confidence=dict(type='string',enum=['high','medium','low']),ambiguity=STR))),
    candidates=arr(obj(dict(code=STR,label_ko=STR,kind=dict(type='string',enum=['action','state']),definition_ko=STR,evidence_frame_ids=arr(STR),distinguish_from=arr(STR),uncertainty=STR))),
    non_cooking_frame_ids=arr(STR),coverage_note=STR))
PROMPT='''첨부된 조리 영상 표본에서 재료와 음식 종류에 독립적인 요리 단계·동작·상태 어휘 후보를 발견하세요.
우리가 원하는 것은 작업 목적에 가까운 요리 단계의 어휘입니다. 손 뻗기, 칼 내리기, 도구 위치 같은 자세 조각만을 핵심 단계로 잘게 나누지 마세요. 실제 장면 근거가 있으면 썰기, 으깨기, 씻기처럼 반복해서 알아볼 수 있는 작업 단위로 제안하세요. 이 예시는 허용 목록이 아닙니다. 다른 작업도 자유롭게 발견하세요. 목적이 모호하면 더 일반적인 작업명과 불확실 근거를 쓰세요.
각 이미지 타일은 시간순이지만 듬성듬성 고른 장면입니다. 영상마다 최대 20장이고 전체 영상이 아닙니다. 타일의 프레임 ID와 초를 정확히 읽으세요. 이미지 사이의 동작이나 전체 레시피 순서, 정확한 구간 경계를 만들어내지 마세요.
기존 14개 라벨이나 고정 어휘 목록은 없습니다. 눈에 보이는 활동을 짧고 재사용 가능한 한국어 어휘와 영어 snake_case 코드로 제안하세요. 구체적인 재료명·요리명·맛·분량·익음 정도를 라벨과 정의에 넣지 마세요. 투입/회수 대상은 내용물·고형물·액체·조리도구 같은 형태/역할로만 표현하세요.
동작(action)과 관찰 상태(state)를 구분하세요. 손이 없다는 이유만으로 가열 중인 모든 장면을 대기로 부르지 마세요. 가열 근거가 실제로 보이는지, 조작 없이 놓여 있는 상태인지 설명하세요. 영상 한 장에서 움직임이 확정되지 않으면 낮은 확신과 ambiguity/uncertainty를 기록하세요.
한 장면에 복수 동작이 보이면 term_codes를 여러 개 쓸 수 있습니다. 전후 표본의 비교가 필요한 추정은 추정으로 명시하고 확정 동작처럼 쓰지 마세요. 비조리/타이틀/완성 사진만 있는 프레임에는 무리한 동작을 붙이지 마세요.
프레임마다 visible_action/visible_state에 짧은 관찰을 기록하고 후보를 연결하세요. 각 후보는 구별 가능한 정의, 실제 evidence_frame_ids와 혼동할 수 있는 개념을 가져야 합니다. 후보가 없으면 빈 배열을 허용합니다. 이것은 팀 검토용 어휘 후보이지 사람 정답이나 전체 단계 목록이 아닙니다.
첨부 픽셀과 아래 프레임 목록만 사용하세요. 도구 호출, 로컬 파일 읽기, 웹, 제목/재료명/기존 리뷰 참조를 금지합니다. 스키마 JSON만 반환하세요.
프레임 목록: '''
MERGE_SCHEMA=obj(dict(terms=arr(obj(dict(code=STR,label_ko=STR,kind=dict(type='string',enum=['action','state']),broad_stage=STR,definition_ko=STR,aliases_ko=arr(STR),visual_cues=arr(STR),distinguish_from=arr(STR),source_candidate_ids=arr(STR),evidence_frame_ids=arr(STR),uncertainty=STR))),
    design_notes=arr(STR),unresolved_distinctions=arr(STR),coverage_limits=arr(STR)))

def cli_prefix():
    node=shutil.which('node');entry=Path(os.environ.get('APPDATA',''))/'npm/node_modules/@openai/codex/bin/codex.js'
    if node and entry.is_file():return [node,str(entry)]
    cli=shutil.which('codex')
    if not cli:raise RuntimeError('Codex CLI not available; no model fallback')
    return [cli]

def request(folder,prompt,schema,images=()):
    folder.mkdir(parents=True,exist_ok=True);save(folder/'schema.json',schema);(folder/'prompt.txt').write_text(prompt,encoding='utf8')
    fingerprint=hashlib.sha256((MODEL+EFFORT+prompt+''.join(sha(p) for p in images)).encode()).hexdigest()
    result_path=folder/'result.json';receipt_path=folder/'receipt.json'
    if result_path.exists() and receipt_path.exists():
        receipt=read(receipt_path)
        if receipt.get('input_hash')==fingerprint and receipt.get('valid'):
            result=read(result_path);jsonschema.validate(result,schema);return result
    runtime=BASE/'runtime'/folder.name;runtime.mkdir(parents=True,exist_ok=True)
    args=cli_prefix()+['exec','--model',MODEL,'--sandbox','read-only','--skip-git-repo-check','--ephemeral','--ignore-user-config','--ignore-rules',
          '--color','never','--json','--output-schema',str(folder/'schema.json'),'-o',str(result_path),
          '-c','model_reasoning_effort='+json.dumps(EFFORT),'-c','sqlite_home='+json.dumps(str(runtime).replace(chr(92),'/')),
          '-c','log_dir='+json.dumps(str(runtime/'logs').replace(chr(92),'/')),'-c','history.persistence="none"']
    for feature in ('apps','remote_plugin','shell_snapshot','skill_mcp_dependency_install','multi_agent'):args+=['--disable',feature]
    for image in images:args+=['--image',str(image)]
    args+=['-'];start=time.monotonic();exit_code=-1
    with (folder/'events.jsonl').open('w',encoding='utf8') as output,(folder/'stderr.log').open('w',encoding='utf8') as errors:
        try:exit_code=subprocess.run(args,input=prompt,text=True,encoding='utf8',cwd=BASE,stdout=output,stderr=errors,timeout=480).returncode
        except subprocess.TimeoutExpired:pass
    usage={};tool_calls=[];errors=[]
    for line in (folder/'events.jsonl').read_text(encoding='utf8').splitlines():
        try:event=json.loads(line)
        except ValueError:continue
        if event.get('type')=='turn.completed':usage=event.get('usage',{})
        if event.get('type') in ('error','turn.failed'):errors.append(event)
        if event.get('type')=='item.completed' and event.get('item',{}).get('type') in ('command_execution','web_search','mcp_tool_call'):tool_calls.append(event['item']['type'])
    valid=False;validation_error=''
    if exit_code==0 and not tool_calls:
        try:result=read(result_path);jsonschema.validate(result,schema);valid=True
        except Exception as error:validation_error=str(error)[:500]
    save(receipt_path,dict(requested_model=MODEL,reasoning_effort=EFFORT,prompt_version=PROMPT_VERSION,input_hash=fingerprint,exit_code=exit_code,
                           valid=valid,validation_error=validation_error,tool_calls=tool_calls,errors=errors,usage=usage,elapsed_s=round(time.monotonic()-start,3),completed_at=now()))
    if not valid:raise RuntimeError('Luna call failed: '+str(folder)+'; no model fallback')
    return result

def analyze(row):
    folder=BASE/'videos'/row['oid'][:12];selection=read(folder/'selection.json')
    if (folder/'validated.json').exists():return row['video_id'],read(folder/'validated.json')['candidate_count']
    prompt=PROMPT+json.dumps(selection['frames'],ensure_ascii=False)
    result=request(folder,prompt,SCHEMA,[folder/'sheet.jpg'])
    ids=[f['frame_id'] for f in selection['frames']]
    if [f['frame_id'] for f in result['frames']]!=ids:raise ValueError('Missing/duplicate/reordered frame IDs')
    used_codes={code for frame in result['frames'] for code in frame['term_codes']}
    unsupported=[c['code'] for c in result['candidates'] if not c['evidence_frame_ids'] and c['code'] not in used_codes]
    result=dict(result,candidates=[c for c in result['candidates'] if c['code'] not in unsupported])
    codes={c['code'] for c in result['candidates']}
    if len(codes)!=len(result['candidates']):raise ValueError('Duplicate candidate codes')
    if any(not c.strip() or ':' in c or chr(10) in c for c in codes):raise ValueError('Invalid candidate code')
    if any(not set(f['term_codes']).issubset(codes) for f in result['frames']):raise ValueError('Unknown candidate code')
    if any(not c['evidence_frame_ids'] or not set(c['evidence_frame_ids']).issubset(ids) for c in result['candidates']):raise ValueError('Invalid candidate evidence')
    if not set(result['non_cooking_frame_ids']).issubset(ids):raise ValueError('Invalid non-cooking IDs')
    save(folder/'observations.json',result)
    save(folder/'validated.json',dict(valid=True,frame_count=len(ids),candidate_count=len(codes),excluded_unsupported_candidate_codes=unsupported,at=now()))
    return row['video_id'],len(codes)

def summary():
    videos=read(BASE/'inventory.json');prepared=[];completed=[];usage={};terms=0
    for row in videos:
        folder=BASE/'videos'/row['oid'][:12]
        if (folder/'selection.json').exists():prepared.append(row['video_id'])
        if (folder/'validated.json').exists():
            completed.append(row['video_id']);terms+=read(folder/'validated.json')['candidate_count']
            for key,val in read(folder/'receipt.json').get('usage',{}).items():
                if isinstance(val,(int,float)):usage[key]=usage.get(key,0)+val
    data=dict(at=now(),requested_model=MODEL,reasoning_effort=EFFORT,video_budget=20,catalog_videos=len(videos),prepared=len(prepared),completed=len(completed),raw_candidate_count=terms,
              missing=[dict(video_id=r['video_id'],path=r['path']) for r in videos if r['status']!='ready'],usage=usage,human_reviewed=False)
    save(BASE/'summary.json',data);return data

def merge():
    inventory_rows=read(BASE/'inventory.json');sources=[];evidence={};raw_terms=[]
    for row in inventory_rows:
        folder=BASE/'videos'/row['oid'][:12]
        if not (folder/'validated.json').exists():continue
        selection=read(folder/'selection.json');result=read(folder/'observations.json' if (folder/'observations.json').exists() else folder/'result.json')
        evidence.update({f['frame_id']:dict(video_id=row['video_id'],oid=row['oid'],time_s=f['time_s'],source_path=row['path']) for f in selection['frames']})
        for c in result['candidates']:
            sid=row['video_id']+':'+c['code'];raw_terms.append(dict(c,source_candidate_id=sid,video_id=row['video_id']))
    save(BASE/'raw_candidates.json',raw_terms)
    prompt='''将下列各视频的模型观察候选合并为团队审阅用的韩语烹饪阶段词汇候选表。核心关注烹饪工作目的/阶段，而不是伸手、下落刀具、工具朝向等姿势碎片。若只有姿势或工具位置证据而不能识别烹饪工作，把它放在unresolved_distinctions而不是核心terms，不强行推断具体切碎或搅拌。只使用提供的候选与证据，不调用工具，不浏览，不读取文件。
不要使用固定14标签体系，不追求把所有操作塞进粗略标签。合并同义词，但保留可由画面区分的动作与状态、容器/内容物的移入移出、操作与持续加热。用简短韩语写可观察的定义和线索，不写具体材料名或菜名，不推断味道、熟度、温度或完整食谱顺序。broad_stage是开放的阶段分组。词汇是候选而非标准或人类真值。
每个词必须引用真实source_candidate_ids以及这些候选中的evidence_frame_ids，证据最多6个。不得发明证据。对单帧难以确认的动作写明uncertainty，对可能混淆的术语写distinguish_from。保留有证据的必要区别，优先给出约20至40个可用候选，不能为满足数量创造词。不要因为手不在画面就把持续加热归为等待。支持视频计数可能包含同一来源的片段/转码，不是独立统计样本。
输出只用schema JSON。候选: '''+json.dumps(raw_terms,ensure_ascii=False)
    result=request(BASE/'synthesis',prompt,MERGE_SCHEMA)
    adjustments=[]
    for term in result['terms']:
        if term['label_ko']=='깨 넣기':
            adjustments.append(dict(code=term['code'],before=term['label_ko'],after='깨서 넣기',reason='동사 깨뜨리기를 분명히 하여 재료명으로 오해되지 않게 함'))
            term['label_ko']='깨서 넣기'
        if term['label_ko']=='기름에서 조리 중':
            adjustments.append(dict(code=term['code'],before=term['label_ko'],after='내용물 주변 기포',reason='정의와 불확실성에서 액체 종류를 확정하지 않으므로 이름에서도 제외'))
            term['code']='내용물_주변_기포';term['label_ko']='내용물 주변 기포';term['aliases_ko']=['액체 속 내용물 주변 기포']
    save(BASE/'editorial_adjustments.json',adjustments)
    source_map={c['source_candidate_id']:c for c in raw_terms}
    for term in result['terms']:
        if not term['source_candidate_ids'] or not set(term['source_candidate_ids']).issubset(source_map):raise ValueError('Invented source candidate')
        allowed=set(f for sid in term['source_candidate_ids'] for f in source_map[sid]['evidence_frame_ids'])
        if not term['evidence_frame_ids'] or not set(term['evidence_frame_ids']).issubset(allowed):raise ValueError('Invented synthesis evidence')
    if len({t['code'] for t in result['terms']})!=len(result['terms']):raise ValueError('Duplicate vocabulary codes')
    save(BASE/'vocabulary_candidates.json',dict(model=MODEL,human_reviewed=False,editorial_adjustments=adjustments,terms=result['terms'],design_notes=result['design_notes'],unresolved_distinctions=result['unresolved_distinctions'],coverage_limits=result['coverage_limits']))
    with (BASE/'vocabulary_candidates.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        fields=['code','label_ko','kind','broad_stage','definition_ko','aliases_ko','support_videos','evidence','uncertainty'];writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        for term in result['terms']:
            refs=[evidence[f] for f in term['evidence_frame_ids']];writer.writerow({**{k:term[k] for k in ['code','label_ko','kind','broad_stage','definition_ko','uncertainty']},'aliases_ko':';'.join(term['aliases_ko']),
                'support_videos':len({sid.split(':')[0] for sid in term['source_candidate_ids']}),'evidence':';'.join(f"{r['video_id']}@{r['time_s']:.2f}s" for r in refs)})
    lines=['# 조리 단계 어휘 후보','',f'Luna {MODEL} / {len(inventory_rows)}개 영상 파일 / 영상마다 최대20장 / 사람 검수 전 후보.','', f"요리 작업 {sum(t['kind']=='action' for t in result['terms'])}개와 보조 관찰 상태 {sum(t['kind']=='state' for t in result['terms'])}개를 분리했습니다. 근거 링크는 해당 영상의 선택 장면 모음이며 표시 시각은 초 단위입니다.",'']
    for kind,title in [('action','요리 작업 후보'),('state','보조 관찰 상태')]:
        lines += ['## '+title,'','| 단계 | 후보 | 관찰 가능한 정의 | 대표 근거 |','|---|---|---|---|']
        for term in result['terms']:
            if term['kind']!=kind:continue
            refs=[]
            for frame_id in term['evidence_frame_ids'][:2]:
                ref=evidence[frame_id];refs.append(f"[{ref['video_id']} {ref['time_s']:.2f}s](videos/{ref['oid'][:12]}/sheet.jpg)")
            lines.append(f"| {term['broad_stage']} | {term['label_ko']} | {term['definition_ko'].replace('|','/')} | {' / '.join(refs)} |")
        lines.append('')
    lines += ['', '## 설계 메모']+['- '+s for s in result['design_notes']]+['','## 남은 구분 질문']+['- '+s for s in result['unresolved_distinctions']]+['','## 표본 범위']+['- '+s for s in result['coverage_limits']]
    (BASE/'VOCABULARY.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    return len(result['terms'])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['prepare','analyze','merge','status']);parser.add_argument('--workers',type=int,default=3);parser.add_argument('--limit',type=int);parser.add_argument('--video-ids')
    args=parser.parse_args()
    if args.mode=='status':print(json.dumps(summary(),ensure_ascii=False),flush=True);return
    if args.mode=='merge':
        state=summary()
        if state['completed']!=state['catalog_videos']:raise RuntimeError('Complete all videos before synthesis')
        print('Merged terms:',merge(),flush=True);return
    rows=inventory() if args.mode=='prepare' else read(BASE/'inventory.json')
    rows=[r for r in rows if r['status']=='ready']
    if args.mode=='analyze':rows=[r for r in rows if (BASE/'videos'/r['oid'][:12]/'selection.json').exists() and not (BASE/'videos'/r['oid'][:12]/'validated.json').exists()]
    if args.video_ids:rows=[r for r in rows if r['video_id'] in args.video_ids.split(',')]
    if args.limit:rows=rows[:args.limit]
    errors=[];fn=prepare if args.mode=='prepare' else analyze
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs={pool.submit(fn,row):row for row in rows}
        for job in as_completed(jobs):
            row=jobs[job]
            try:print(args.mode,*job.result(),flush=True)
            except Exception as error:errors.append(dict(video_id=row['video_id'],error=str(error)));print('ERROR',row['video_id'],str(error),flush=True)
            summary()
    save(BASE/(args.mode+'_errors.json'),errors)
    print(json.dumps(summary(),ensure_ascii=False),flush=True)
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
