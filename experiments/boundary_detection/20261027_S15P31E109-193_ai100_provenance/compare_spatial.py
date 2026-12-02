"""Three frozen cheap spatial alternatives after HSV failure; no fitting/provider calls."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

import numpy as np

from prepare_context import WS, dump, sha
from verify_triplet import maximum_matching

HERE=Path(__file__).resolve().parent
PARENT=HERE/'runs/hsv3-fixed-v1'
ROOT=HERE/'runs/spatial1'


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))


def peaks(scores,budget):
    chosen=[]
    for i in sorted(range(1,len(scores)-1),key=lambda i:(-scores[i],i)):
        if scores[i]>scores[i-1] and scores[i]>=scores[i+1] and all(abs(i-j)>=2 for j in chosen):chosen.append(i)
        if len(chosen)==budget:break
    return list(map(float,sorted(chosen)))


def main():
    ROOT.mkdir(exist_ok=False);private=ROOT/'private-rgb-cache';private.mkdir()
    parent=read(PARENT/'protocol.json');profiles=parent['profiles']
    import imageio_ffmpeg
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe();assert sha(Path(ffmpeg))==parent['ffmpeg_sha256']
    evaluator=WS/'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3/source/05_ai50_evaluate.py'
    tree=ast.parse(evaluator.read_text(encoding='utf-8'));scope={}
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')],type_ignores=[]),'<frozen-metric>','exec'),scope)
    match,metric=scope['match_boundaries'],scope['counts_metric']
    names=['rgb_mad','illumination_centered_mad','gray_gradient_mad']
    protocol={'created_at':datetime.now(timezone.utc).isoformat(),'run_id':'spatial-cheap-alternatives-v1','task_key':'S15P31E109-193',
              'question':'HSV discards spatial placement. Do fixed pixel/edge changes recover boundary-location agreement at the same per-video candidate budget?',
              'reason_for_switch':'Previous same3source HSV condition was worse than frozen mobile at+/-3s. No parameter sweep to rescue HSV.',
              'parent_protocol_sha256':sha(PARENT/'protocol.json'),'parent_result_sha256':sha(PARENT/'result.json'),'profiles':profiles,
              'new_conditions':names,'primary_tolerance_s':3,'all_tolerances_s':[1,3,5],
              'feature_definitions':{'rgb_mad':'Mean absolute RGB pixel difference on unchanged64x64RGB01 frames.',
                 'illumination_centered_mad':'Subtract each pair difference per-channel spatial median, then mean absolute residual.',
                 'gray_gradient_mad':'Gray0.299R+0.587G+0.114B, sum absolute forward horizontal/vertical differences, then adjacent-map mean absolute difference.'},
              'fixed_parameters':{'sampling_fps':1,'rgb_size':[64,64],'local_peak':'strict>previous,>=next','nms_s':2,'budget':'Per-source frozen mobile count',
                                  'new_fits':0,'new_threshold_search':False,'new_provider_calls':0,'max_new_conditions':3,'max_private_rgb_total_bytes':6*1024*1024,
                                  'decode_threads':1,'filter_threads':'FFmpeg default, unchanged from parent RGB gate','subprocess_timeout_s':60},
              'exact_input_gate':'Reuse parent selected original-frame indices/PTS only for exact same originalSHA and same FFmpeg binary; actual decoded RGB SHA and output PTS must match parent before scoring.',
              'timing_scope':'Decode/cache and representation computation separate; controls are historical cached predictions, no equal-clock speed comparison.',
              'reference_status':'Same previously exposed human-development3,32personal-reviewed boundaries. No independent test claim or automatic adoption.',
              'adoption_rule':'No production/model promotion from this small selected development group regardless of result.',
              'code_sha256':sha(Path(__file__)),'evaluator_sha256':sha(evaluator),'ffmpeg_sha256':sha(Path(ffmpeg))}
    dump(ROOT/'protocol.json',protocol)
    totals={m:{str(t):[0,0,0] for t in [1,3,5]} for m in ['baseline','mobile','hsv_topK']+names};rows=[];checks=0;cache_bytes=0
    for source in profiles:
        prior=read(PARENT/(source['video_id']+'.json'));media=WS/'S15P31E109'/source['path'];assert sha(media)==prior['source_sha256']
        proof=prior['timestamps_and_frame_hashes'];indexes=[f['source_frame_index'] for f in proof]
        filt='select='+'+'.join(f'eq(n\\,{i})' for i in indexes)+',scale=64:64,format=rgb24,showinfo'
        cmd=[ffmpeg,'-hide_banner','-nostdin','-threads','1','-i',str(media),'-map','0:v:0','-an','-vf',filt,'-vsync','0','-threads','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
        clock=time.perf_counter();decoded=subprocess.run(cmd,capture_output=True,check=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW);decode_seconds=time.perf_counter()-clock
        assert len(decoded.stdout)==prior['rgb_bytes'] and hashlib.sha256(decoded.stdout).hexdigest()==prior['rgb_sha256']
        pts=[float(t) for t in re.findall(rb'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',decoded.stderr)]
        assert len(pts)==len(proof) and all(abs(t-f['original_pts_time_s'])<1e-4 for t,f in zip(pts,proof))
        cache_bytes+=len(decoded.stdout);assert cache_bytes<=protocol['fixed_parameters']['max_private_rgb_total_bytes']
        with (private/(source['video_id']+'.rgb')).open('xb') as f:f.write(decoded.stdout)
        pixels=np.frombuffer(decoded.stdout,dtype=np.uint8).reshape(-1,64,64,3).astype(np.float32)/255.0
        feature_times={};scores={}
        clock=time.perf_counter();delta=pixels[1:]-pixels[:-1];scores['rgb_mad']=[0.]+np.mean(np.abs(delta),axis=(1,2,3)).astype(float).tolist();feature_times['rgb_mad']=time.perf_counter()-clock
        clock=time.perf_counter();center=np.median(delta,axis=(1,2),keepdims=True);scores['illumination_centered_mad']=[0.]+np.mean(np.abs(delta-center),axis=(1,2,3)).astype(float).tolist();feature_times['illumination_centered_mad']=time.perf_counter()-clock
        clock=time.perf_counter();gray=pixels@np.array([.299,.587,.114],dtype=np.float32)
        edge=np.abs(np.diff(gray,axis=2,append=gray[:,:,-1:]))+np.abs(np.diff(gray,axis=1,append=gray[:,-1:,:]))
        scores['gray_gradient_mad']=[0.]+np.mean(np.abs(edge[1:]-edge[:-1]),axis=(1,2)).astype(float).tolist();feature_times['gray_gradient_mad']=time.perf_counter()-clock
        predictions={m:prior['methods'][m]['predictions_s'] for m in ['baseline','mobile','hsv_topK']}
        for name in names:predictions[name]=peaks(scores[name],prior['budget'])
        methods={};refs=prior['references_s']
        for method,pred in predictions.items():
            metrics={}
            for tolerance in [1,3,5]:
                tp=len(match(pred,refs,tolerance));assert tp==maximum_matching(pred,refs,tolerance);checks+=1
                values=[tp,len(pred)-tp,len(refs)-tp];metrics[str(tolerance)]=metric(*values)
                if method in prior['methods']:assert metrics[str(tolerance)]==prior['methods'][method]['metrics'][str(tolerance)]
                for j,v in enumerate(values):totals[method][str(tolerance)][j]+=v
            methods[method]={'predictions_s':pred,'metrics':metrics}
        row={'video_id':source['video_id'],'source_sha256':prior['source_sha256'],'sample_count':len(proof),'RGB_and_PTS_exact_parent_match':True,
             'rgb_sha256':prior['rgb_sha256'],'raw_private_cache_bytes':len(decoded.stdout),'candidate_budget':prior['budget'],'references_s':refs,
             'decode_and_capture_seconds':decode_seconds,'representation_seconds':feature_times,'scores':scores,'methods':methods}
        dump(ROOT/(source['video_id']+'.json'),row);rows.append(row)
        print(json.dumps({'video':source['video_id'],'rgb_pts_exact':True,'new_metrics3':{m:methods[m]['metrics']['3'] for m in names}}),flush=True)
    result={'created_at':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(ROOT/'protocol.json'),'micro':{m:{t:metric(*v) for t,v in group.items()} for m,group in totals.items()},
            'sources':3,'samples':432,'references':32,'independent_graph_checks':checks,'exact_RGB_PTS_gates':3,
            'private_cache_bytes':cache_bytes,'new_provider_calls':0,'new_fits':0,'new_conditions':3,
            'timings_s':{'decode_and_capture':sum(row['decode_and_capture_seconds'] for row in rows),'representation':{m:sum(row['representation_seconds'][m] for row in rows) for m in names}},
            'scope':'Fixed exposed-development diagnostic, not semantic label accuracy, independent generalization or equal-clock service speed.',
            'adoption':'No automatic promotion; preserve every condition and failure.'}
    dump(ROOT/'result.json',result);print(json.dumps(result),flush=True)


if __name__=='__main__':main()
