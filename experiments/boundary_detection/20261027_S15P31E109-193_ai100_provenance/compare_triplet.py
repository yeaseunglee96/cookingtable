"""One bounded, frozen HSV condition on the three previously selected dev media."""
import ast
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

import numpy as np
from PIL import Image

from prepare_context import WS, OLD, dump, sha

HERE = Path(__file__).resolve().parent
REPO = WS / 'S15P31E109'
FROZEN = REPO / 'experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def main():
    out = HERE / 'runs/hsv3-fixed-v1'
    out.mkdir(exist_ok=False)
    selection = HERE.with_name('20261026_S15P31E109-193_resume_decode') / 'runs/decode_abba_v1/protocol.json'
    profiles = read(selection)['profiles']
    assert len(profiles)==3 and [x['video_id'] for x in profiles]==['sha256-dccab305e722','sha256-714664eea0a8','sha256-cb17d5707819']
    saved = read(FROZEN/'results.json')
    selected = {key:{r['id']:r for r in group['per_clip']} for key,group in saved.items() if 'per_clip' in group}
    evaluator = FROZEN/'source/05_ai50_evaluate.py'
    tree = ast.parse(evaluator.read_text(encoding='utf-8'))
    functions = [n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')]
    scope={};exec(compile(ast.Module(body=functions,type_ignores=[]),'<frozen-matching>','exec'),scope)
    match, metric = scope['match_boundaries'], scope['counts_metric']
    import imageio_ffmpeg
    ffmpeg, ffprobe = imageio_ffmpeg.get_ffmpeg_exe(), shutil.which('ffprobe')
    protocol={'run_id':out.name,'created_at':datetime.now(timezone.utc).isoformat(),'task_key':'S15P31E109-193',
              'question':'Does the fixed cheap HSV condition help on the same three previously selected exposed development files?',
              'selection':'Exact three source IDs from earlier decode protocol; that selection preceded label/output inspection. No new selection by quality.',
              'profiles':profiles,'original_selection_sha256':sha(selection),'saved_results_sha256':sha(FROZEN/'results.json'),
              'evaluator_sha256':sha(evaluator),'code_sha256':sha(Path(__file__)),
              'configuration':{'sampling_fps':1,'rgb_size':[64,64],'histogram_bins':[8,8,8],'adjacent_distance':'L1',
                               'peak_rule':'strictly greater than previous, >=next, ties earliest','nms_s':2,
                               'budget':'Per video number of frozen mobile predictions; no reference-derived threshold search.',
                               'software_decode_threads':1,'max_source_duration_s':220,'max_samples':220,'subprocess_timeout_s':60},
              'comparison_group':'human-dev3-softwareRGB64-PTS1fps-HSV-fixed-v1',
              'different_from_previous_single_source':'Previous HSV used exported JPEG/PIL resize. This run uniformly decodes RGB64 directly for all3; do not attribute differences solely to source count.',
              'reference_status':'Existing personal human-reviewed development boundaries, historically selected/exposed; no sealed-final access.',
              'requested_paid_model':None,'new_model_calls':0,'new_training_fits':0,
              'timing_scope':'Own sequential JSON probe/PTS, software decode+resize/raw capture, histogram/selection and scoring measured separately. Hash verification is before clocks. Not model or service E2E.',
              'ffmpeg_sha256':sha(Path(ffmpeg)),'ffprobe_sha256':sha(Path(ffprobe))}
    dump(out/'protocol.json',protocol)
    spec=importlib.util.spec_from_file_location('pts_alignment',OLD/'prepare.py');align=importlib.util.module_from_spec(spec);spec.loader.exec_module(align)
    rows=[];totals={m:{str(t):[0,0,0] for t in [1,3,5]} for m in ['baseline','mobile','hsv_topK']}
    for source in profiles:
        media=REPO/source['path'];digest=source['oid'].removeprefix('sha256:');assert sha(media)==digest
        started=time.perf_counter()
        cmd=[ffprobe,'-v','error','-select_streams','v:0','-show_frames','-show_format','-show_entries',
             'frame=pts,pts_time,best_effort_timestamp,best_effort_timestamp_time:format=duration','-of','json',str(media)]
        raw=subprocess.run(cmd,capture_output=True,check=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW).stdout
        assert len(raw)<16*1024*1024
        info=json.loads(raw);duration=float(info['format']['duration']);assert duration<=220
        frames=info['frames'];pts=[float(f.get('pts_time',f.get('best_effort_timestamp_time'))) for f in frames]
        targets,indexes,relative=align.align_1fps(pts,duration);assert len(indexes)<=220
        probe_seconds=time.perf_counter()-started
        filt='select='+'+'.join(f'eq(n\\,{i})' for i in indexes)+',scale=64:64,format=rgb24,showinfo'
        cmd2=[ffmpeg,'-hide_banner','-nostdin','-threads','1','-i',str(media),'-map','0:v:0','-an','-vf',filt,
              '-vsync','0','-threads','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
        start=time.perf_counter();decoded=subprocess.run(cmd2,capture_output=True,check=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        decode_seconds=time.perf_counter()-start
        assert len(decoded.stdout)==len(indexes)*64*64*3 and len(decoded.stdout)<5*1024*1024
        observed=[float(t) for t in re.findall(rb'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',decoded.stderr)]
        assert len(observed)==len(indexes) and all(abs(a-pts[i])<1e-4 for a,i in zip(observed,indexes))
        start=time.perf_counter();hist=[];frame_proof=[];stride=64*64*3
        for n,i in enumerate(indexes):
            pixels=decoded.stdout[n*stride:(n+1)*stride]
            hsv=np.asarray(Image.frombytes('RGB',(64,64),pixels).convert('HSV'),dtype=np.uint16)
            bins=(hsv//32).reshape(-1,3);h=np.bincount(bins[:,0]*64+bins[:,1]*8+bins[:,2],minlength=512).astype(np.float64);hist.append(h/h.sum())
            frame_proof.append({'sample_index':n,'target_time_s':targets[n],'source_frame_index':i,'original_pts':frames[i].get('pts',frames[i].get('best_effort_timestamp')),
                                'original_pts_time_s':pts[i],'normalized_pts_time_s':relative[i],'rgb_sha256':hashlib.sha256(pixels).hexdigest()})
        scores=[0.]+[float(np.abs(a-b).sum()) for a,b in zip(hist,hist[1:])]
        budget=len(selected['mobile'][source['video_id']]['predictions_s']);chosen=[]
        for i in sorted(range(1,len(scores)-1),key=lambda i:(-scores[i],i)):
            if scores[i]>scores[i-1] and scores[i]>=scores[i+1] and all(abs(i-j)>=2 for j in chosen):chosen.append(i)
            if len(chosen)==budget:break
        hist_seconds=time.perf_counter()-start
        refs=selected['baseline'][source['video_id']]['references_s'];assert refs==selected['mobile'][source['video_id']]['references_s']
        predictions={m:selected[m][source['video_id']]['predictions_s'] for m in ['baseline','mobile']};predictions['hsv_topK']=list(map(float,sorted(chosen)))
        methods={}
        for method,pred in predictions.items():
            metrics={}
            for tol in [1,3,5]:
                pairs=match(pred,refs,tol);tp=len(pairs);a,b,c=tp,len(pred)-tp,len(refs)-tp
                metrics[str(tol)]=metric(a,b,c)
                if method in ['baseline','mobile']:assert metrics[str(tol)]==selected[method][source['video_id']]['metrics'][str(tol)]
                for j,v in enumerate([a,b,c]):totals[method][str(tol)][j]+=v
            methods[method]={'predictions_s':pred,'metrics':metrics}
        row={'video_id':source['video_id'],'source_sha256':digest,'duration_s':duration,'source_frames':len(frames),'sample_count':len(indexes),
             'rgb_sha256':hashlib.sha256(decoded.stdout).hexdigest(),'rgb_bytes':len(decoded.stdout),'probe_json_sha256':hashlib.sha256(raw).hexdigest(),
             'decode_stderr_sha256':hashlib.sha256(decoded.stderr).hexdigest(),'timestamps_and_frame_hashes':frame_proof,
             'timings_s':{'probe_and_alignment':probe_seconds,'software_decode_and_resize':decode_seconds,'histogram_and_selection':hist_seconds},
             'reference_count':len(refs),'references_s':refs,'budget':budget,'scores':scores,'methods':methods}
        rows.append(row);dump(out/(source['video_id']+'.json'),row)
        print(json.dumps({'video_id':source['video_id'],'samples':len(indexes),'timings_s':row['timings_s'],'hsv_metrics3':methods['hsv_topK']['metrics']['3']}),flush=True)
    micro={m:{t:metric(*v) for t,v in group.items()} for m,group in totals.items()}
    result={'created_at':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(out/'protocol.json'),'micro':micro,
            'sources':3,'source_duration_s':sum(r['duration_s'] for r in rows),'sample_count':sum(r['sample_count'] for r in rows),
            'new_model_calls':0,'new_training_fits':0,'historical_metrics_reproduced':'PASS2methods*3sources*3tolerances',
            'quality_scope':'Boundary-location agreement on selected exposed human-development3 only; no semantic label accuracy or independent-generalization claim.',
            'total_timings_s':{k:sum(r['timings_s'][k] for r in rows) for k in rows[0]['timings_s']},
            'limitations':['One frozen HSV condition, no new fitted model/threshold search.','Offline topK sees full video. No online/model/service throughput claim.',
                           'Direct RGB/PIL HSV preprocessing differs from previous JPEG-only diagnostic.','All input-PTS/frame proofs are measured; no historical experiment artifacts modified.']}
    dump(out/'result.json',result);print(json.dumps(result),flush=True)


if __name__=='__main__':main()
