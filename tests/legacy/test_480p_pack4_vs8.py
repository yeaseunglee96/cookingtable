
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Compare four/eight tiles with the exact same 480x853 input pixels.

Two repeats; eight common frames. The extra two-sheet control keeps temporal
context at eight frames while changing image packing. Native eight-image calls
are comparison references, not ground truth.
"""
import html
import os
from pathlib import Path
import statistics

from PIL import Image

import benchmark_luna_packing as bench
from lfs_1fps_luna import ROOT, read, save, digest, now, quota
from report_luna_packing import agreement

SOURCE = ROOT/'experiments/image_packing/lfs_packing_benchmark_20261012'
OUT = ROOT/'experiments/image_packing/480p_pack4_vs8_20261012'
JOBS = [
    dict(id='native8',label='Native eight individual images',capacity=8,individual=True,selection=[0,8]),
    dict(id='pack4_a',label='480p four frames A',capacity=4,grid=[2,2],selection=[0,4]),
    dict(id='pack4_b',label='480p four frames B',capacity=4,grid=[2,2],selection=[4,8]),
    dict(id='pack8',label='480p eight frames',capacity=8,grid=[4,2],selection=[0,8]),
    dict(id='pack4_two_sheets',label='480p four frames per sheet, two sheets per call',capacity=4,grid=[2,2],selection=[0,8]),
]


def dataset():
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'frames_480').mkdir(exist_ok=True)
    frames=read(SOURCE/'dataset.json')['frames'][:8]
    for frame in frames:
        original=SOURCE/frame['path']
        if digest(original)!=frame['sha256']:raise ValueError('Source frame changed')
        frame['path']=Path(os.path.relpath(original,OUT)).as_posix()
        resized=OUT/'frames_480'/f'{frame["id"]}.png'
        Image.open(original).convert('RGB').resize((480,853),Image.Resampling.LANCZOS).save(resized)
        frame['resized_path']=resized.relative_to(OUT).as_posix()
        frame['resized_sha256']=digest(resized)
    data=dict(frames=frames,frame_count=8,created_at_utc=now(),scene_cuts=[])
    save(OUT/'dataset.json',data)
    save(OUT/'protocol.json',dict(model='gpt-6-luna',reasoning_effort='low',repeats=2,
        fixed_source_frames=[frame['id'] for frame in frames],tile_pixels=[480,853],
        png_lossless=True,no_overlay=True,no_padding=True,job_configs=JOBS,
        reference_is_ground_truth=False,model_internal_image_preprocessing='not measured',
        note='4+4 separate calls versus one eight-frame call changes context; two four-frame sheets in one call controls this.'))
    return data


def prepare(config,data):
    folder=OUT/'inputs'/config['id']
    if (folder/'manifest.json').exists():return read(folder/'manifest.json')
    folder.mkdir(parents=True,exist_ok=True)
    images,tiles=[],[]
    frames=data['frames']
    if config.get('individual'):
        for frame in frames:
            images.append(dict(path=frame['path'],sha256=frame['sha256'],width=720,height=1280))
            tiles.append(dict(id=frame['id'],sheet=len(images)-1,effective_width=720,effective_height=1280))
    else:
        cols,rows=config['grid']
        for first in range(0,len(frames),config['capacity']):
            sheet=Image.new('RGB',(cols*480,rows*853))
            selected=frames[first:first+config['capacity']]
            for i,frame in enumerate(selected):
                image=Image.open(OUT/frame['resized_path']).convert('RGB')
                if image.size!=(480,853):raise ValueError('Unexpected resized dimensions')
                x,y=i%cols*480,i//cols*853
                sheet.paste(image,(x,y))
                tiles.append(dict(id=frame['id'],sheet=len(images),row=i//cols+1,column=i%cols+1,
                    x=x,y=y,effective_width=480,effective_height=853,resized_sha256=frame['resized_sha256']))
            path=folder/f'sheet_{len(images):02d}.png'
            sheet.save(path)
            decoded=Image.open(path).convert('RGB')
            for i,frame in enumerate(selected):
                crop=decoded.crop((i%cols*480,i//cols*853,(i%cols+1)*480,(i//cols+1)*853))
                if crop.tobytes()!=Image.open(OUT/frame['resized_path']).convert('RGB').tobytes():
                    raise ValueError('Packed frame pixels changed')
            images.append(dict(path=path.relative_to(OUT).as_posix(),sha256=digest(path),
                width=sheet.width,height=sheet.height,occupied_frames=len(selected)))
    result=dict(config=config,images=images,tiles=tiles,
        total_image_bytes=sum((OUT/image['path']).stat().st_size for image in images),
        packed_tiles_equal_saved_480p_pixels=True)
    save(folder/'manifest.json',result)
    return result


def summarize(data):
    references=[read(OUT/'calls'/f'native8_r{repeat}'/'result.json') for repeat in range(2)]
    routes=[('native8',['native8']),('4장씩 별도 호출',['pack4_a','pack4_b']),
            ('8장 한 시트',['pack8']),('4장 두 시트 한 호출',['pack4_two_sheets'])]
    metrics=[]
    all_receipts=[]
    for label,job_ids in routes:
        runs=[]
        for repeat in range(2):
            receipts=[read(OUT/'calls'/f'{job_id}_r{repeat}'/'receipt.json') for job_id in job_ids]
            all_receipts+=receipts
            frames,events=[],[]
            for job_id in job_ids:
                path=OUT/'calls'/f'{job_id}_r{repeat}'/'result.json'
                if path.exists():
                    result=read(path)
                    frames+=result['frames'];events+=result['events']
            result=dict(frames=frames,events=events)
            comparisons=[agreement(result,reference) for i,reference in enumerate(references)
                         if label!='native8' or i!=repeat]
            runs.append(dict(repeat=repeat,usage={key:sum(receipt['usage'].get(key,0) for receipt in receipts)
                for key in ['input_tokens','cached_input_tokens','output_tokens']},calls=len(receipts),
                image_count=sum(receipt['image_count'] for receipt in receipts),
                valid=all(receipt['valid'] for receipt in receipts),
                event_count=len(events),result=result,agreements=comparisons,receipts=receipts))
        f1s=[comparison['active_action_f1'] for run in runs for comparison in run['agreements']]
        metrics.append(dict(label=label,job_ids=job_ids,calls_per_8_frames=runs[0]['calls'],
            images_per_8_frames=runs[0]['image_count'],valid_runs=sum(run['valid'] for run in runs),
            input_tokens_mean=statistics.mean(run['usage']['input_tokens'] for run in runs),
            input_tokens_min=min(run['usage']['input_tokens'] for run in runs),
            input_tokens_max=max(run['usage']['input_tokens'] for run in runs),
            output_tokens_mean=statistics.mean(run['usage']['output_tokens'] for run in runs),
            cached_input_tokens_mean=statistics.mean(run['usage']['cached_input_tokens'] for run in runs),
            active_action_f1_mean=statistics.mean(f1s),active_action_f1_min=min(f1s),active_action_f1_max=max(f1s),
            exact_action_agreement_mean=statistics.mean(comparison['exact_frame_action_agreement'] for run in runs for comparison in run['agreements']),
            runs=runs))
    summary=dict(created_at_utc=now(),frames=8,model='gpt-6-luna',tile_pixels=[480,853],
        routes=metrics,total_calls=len(all_receipts),
        total_usage={key:sum(receipt['usage'].get(key,0) for receipt in all_receipts)
                     for key in ['input_tokens','cached_input_tokens','output_tokens']},quota_final=quota(),
        warning='Baseline agreement is not accuracy; eight frames of one scene are a small pilot.')
    four_receipts=[receipt for receipt in all_receipts if receipt['config'] in ['pack4_a','pack4_b']]
    summary['four_frame_input_usage_records']=[dict(config=receipt['config'],repeat=receipt['repeat'],
        input_tokens=receipt['usage']['input_tokens']) for receipt in four_receipts]
    summary['recorded_usage_anomaly']='pack4_b r0 reported 33,623 input tokens; the other three four-frame calls reported 16,733. Preserved without adjustment; cause unverified.'
    save(OUT/'summary.json',summary)
    rows=''.join(f'<tr><td>{html.escape(route["label"])}</td><td>{route["calls_per_8_frames"]}</td><td>{route["images_per_8_frames"]}</td><td>{route["input_tokens_mean"]:,.0f}<br><small>{route["input_tokens_min"]:,}–{route["input_tokens_max"]:,}</small></td><td>{route["output_tokens_mean"]:,.0f}</td><td>{route["active_action_f1_mean"]:.1%}<br><small>{route["active_action_f1_min"]:.1%}–{route["active_action_f1_max"]:.1%}</small></td><td>{route["valid_runs"]}/2</td></tr>' for route in metrics)
    examples=''
    for frame in data['frames']:
        examples+=f'<tr><td>{frame["id"]}<br><a href="{frame["path"]}"><img src="{frame["resized_path"]}" width="160"></a></td>'
        for route in metrics:
            examples+='<td>'
            for run in route['runs']:
                found=next((row for row in run['result']['frames'] if row['id']==frame['id']),None)
                examples+=f'<p>r{run["repeat"]}: '+(html.escape(', '.join(found['actions'])+' / '+found['observation']) if found else '출력 누락')+'</p>'
            examples+='</td>'
        examples+='</tr>'
    images=''.join(f'<li>{job["id"]}: '+ ' · '.join(f'<a href="{image["path"]}">{image["width"]}×{image["height"]}</a>' for image in read(OUT/'inputs'/job['id']/'manifest.json')['images'])+'</li>' for job in JOBS if not job.get('individual'))
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>480p 4장·8장 비교</title><style>body{font:15px/1.6 system-ui;color:#213d45;background:#f1f6f6;margin:30px}main{max-width:1400px;margin:auto}section{background:white;padding:24px;margin:20px 0;border-radius:12px}table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #dbe7e7;text-align:left;padding:10px;vertical-align:top}th{background:#e8f1f1}img{max-width:100%}a{color:#147b8c}</style><main><h1>480×853 고정: 4장과 8장 묶음</h1><p>같은 영상의 0~7초 8프레임. 두 번 반복. 프레임을 한 번만 축소한 뒤, 같은 픽셀을 각 조건에 붙였고 저장 후 일치를 검증했습니다. PNG, 여백·프레임 번호 없음. 시간·위치는 프롬프트로 제공.</p><section><h2>동일한 8프레임 처리 비용과 원본 출력 일치도</h2><table><tr><th>조건</th><th>호출 수</th><th>이미지 수</th><th>입력 토큰 평균</th><th>출력 토큰 평균</th><th>활성 행동 F1</th><th>정상 출력</th></tr>'''+rows+'''</table><p>토큰은 공통 시스템 지침을 포함하며 캐시 토큰은 summary.json에 따로 기록했습니다. 원본 모델 결과와의 일치율이며 정답 정확도가 아닙니다. 같은 장면 8프레임의 작은 시험입니다. 모델 내부 이미지 처리 후의 프레임 해상도는 측정하지 않았습니다.</p></section><section><h2>실제 입력 이미지</h2><ul>'''+images+'''</ul></section><section><h2>프레임별 두 반복의 결과</h2><table><tr><th>원본 프레임</th>'''+''.join(f'<th>{html.escape(route["label"])}</th>' for route in metrics)+'''</tr>'''+examples+'''</table></section><p><a href="summary.json">전체 결과·사용량</a> · <a href="protocol.json">실험 조건</a></p></main></html>'''
    page=page.replace('원본 모델 결과와의 일치율이며',
        '4장 별도 호출 중 한 번은 입력 33,623토큰, 나머지 세 번은 각각 16,733토큰으로 기록됐습니다. 원인이 확인되지 않아 원래 기록을 평균에 포함했습니다. 원본 모델 결과와의 일치율이며')
    (OUT/'report.html').write_text(page,encoding='utf-8')
    for route in metrics:
        print(route['label'],f'input={route["input_tokens_mean"]:.0f}',f'output={route["output_tokens_mean"]:.0f}',
              f'F1={route["active_action_f1_mean"]:.3f}',f'valid={route["valid_runs"]}/2',flush=True)


def main():
    data=dataset()
    original_prompt=bench.prompt
    def mapped_prompt(selected):
        config=selected['config']
        text=original_prompt(selected).replace('matching printed IDs',
            'using the explicit attachment and cell map below; no IDs are drawn on image pixels')
        text+='\nAttachment and frame map:\n'
        for i,frame in enumerate(selected['frames']):
            if config.get('individual'):position=f'attachment {i+1}'
            else:position=f'attachment {i//config["capacity"]+1}, row {i%config["capacity"]//config["grid"][0]+1}, column {i%config["grid"][0]+1}'
            text+=f'{position}: {frame["id"]} at {frame["second"]}s\n'
        return text
    bench.OUT=OUT;bench.prepare=prepare;bench.prompt=mapped_prompt
    # Interleave conditions across repeats to avoid always charging a cold cache to one condition.
    for repeat,order in [(0,JOBS),(1,list(reversed(JOBS)))]:
        for job in order:
            lo,hi=job['selection']
            selected=dict(data,frames=data['frames'][lo:hi],config=job)
            try:bench.run(job,selected,repeat)
            except RuntimeError as error:print(str(error),flush=True)
    summarize(data)


if __name__=='__main__':main()
