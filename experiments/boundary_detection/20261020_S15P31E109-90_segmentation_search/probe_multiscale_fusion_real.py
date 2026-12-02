"""All128 aligned verified W59 cue panels;independent scalar fusion, no GT metrics."""
import argparse
import ast
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import statistics
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump,table
from query_score_archive import QueryScoreArchive
from gated_appearance_saved_model import SavedGatedAppearanceBoundaries
from multiscale_score_fusion import RAW_VIEWS,FORMS,OPERATORS,channel_keys,fuse_aligned

RUN='20261021_wave59_gated_appearance32'


def source_files():
    pending=['probe_multiscale_fusion_real.py','multiscale_score_fusion.py','gated_appearance_saved_model.py','query_score_archive.py'];names=set()
    while pending:
        name=pending.pop()
        if name in names:continue
        names.add(name)
        for node in ast.walk(ast.parse((HERE/name).read_text(encoding='utf-8-sig'))):
            mods=[node.module] if isinstance(node,ast.ImportFrom) else [a.name for a in node.names] if isinstance(node,ast.Import) else []
            for mod in mods:
                if mod and (HERE/(mod.split('.')[0]+'.py')).is_file():pending.append(mod.split('.')[0]+'.py')
    names.update(['MULTISCALE_SCORE_FUSION_PROTOCOL.md','../20261019_label_frequency_benchmark/run.py'])
    return sorted(names)


def main():
    out=HERE/'diagnostics/20261021_multiscale_fusion_real_v1';assert not out.exists()
    root=HERE/'runs'/RUN;numeric_path=HERE/'pipeline_receipts'/(RUN+'_checks.json');numeric=json.loads(numeric_path.read_text())
    assert numeric['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and len(numeric['completed_steps'])==4 and all(s['exit_code']==0 for s in numeric['completed_steps'])
    assert all(sha(HERE/n)==h for n,h in numeric['source_hashes'].items())
    sources=source_files()
    for n in sources:
        relative=(HERE/n).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip()
    protocol=json.loads((root/'protocol.json').read_text());archive=QueryScoreArchive(protocol['config']['score_archive_run']);model=SavedGatedAppearanceBoundaries(archive,protocol['config'],root)
    math_path=HERE/'diagnostics/20261021_multiscale_fusion_math_v2/receipt.json';math=json.loads(math_path.read_text());assert math['status']=='passed_synthetic_fusion_math_only'
    assert all(sha(HERE/n)==h for n,h in math['source_hashes'].items())
    old=json.loads((root/'gated_appearance_prediction_validation.json').read_text());assert old['status']=='passed' and old['control_arrays_exact']==old['control_metric_rows_exact']==64
    raw={};record_count=0
    with gzip.open(root/'gated_appearance_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);fold=r['outer_fold'];vid=r['video_id'];anchors=archive.anchors[fold,vid]
            assert r['anchors_sha256']==hashlib.sha256(np.asarray(anchors,dtype='<f8').tobytes()).hexdigest();record_count+=1
            if r['view'].split('_')[0] not in RAW_VIEWS:continue
            for pm,nm in itertools.product(protocol['config']['positive_modes'],protocol['config']['negative_modes']):
                key=fold,vid,r['view'],r['half_width_s'],pm,nm;values=np.asarray(r['scores'][pm+'/'+nm],float)
                assert key not in raw and values.shape==anchors.shape;np.testing.assert_array_equal(values,model.candidate[key]);raw[key]=values
    assert record_count==3072 and len(raw)==6144
    checks=[];coordinates=0;maximum_error=0.
    for (fold,vid),anchors in sorted(archive.anchors.items()):
        for raw_view,form,pm,nm in itertools.product(RAW_VIEWS,FORMS,protocol['config']['positive_modes'],protocol['config']['negative_modes']):
            keys=channel_keys(raw_view,form);matrix=np.asarray([raw[fold,vid,view,width,pm,nm] for view,width in keys]);tolerance=float(np.finfo(float).eps*len(keys))
            for operator in OPERATORS:
                actual=fuse_aligned(matrix,operator);fn={'mean':statistics.fmean,'median':statistics.median,'maximum':max}[operator]
                expected=np.asarray([fn([float(matrix[i,j]) for i in range(len(keys))]) for j in range(len(anchors))]);error=float(abs(actual-expected).max());assert error<=tolerance
                coordinates+=len(actual);maximum_error=max(maximum_error,error)
                checks.append(dict(fold=fold,video_id=vid,raw_view=raw_view,form=form,positive_mode=pm,negative_mode=nm,operator=operator,channels=len(keys),coordinates=len(actual),maximum_scalar_error=error,absolute_roundoff_bound=tolerance,values_sha256=hashlib.sha256(np.asarray(actual,dtype='<f8').tobytes()).hexdigest()))
    assert len(checks)==9216 and len(archive.anchors)==128
    out.mkdir();table(out/'checks.csv',checks)
    inputs={n:sha(root/n) for n in ['protocol.json','gated_appearance_curves.jsonl.gz','gated_appearance_curve_validation.json','gated_appearance_prediction_validation.json']}
    dump(out/'receipt.json',dict(status='passed_real_fusion_preparation_only',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in sources},input_hashes=inputs,numeric_receipt_sha256=sha(numeric_path),math_receipt_sha256=sha(math_path),aligned_outer_query_panels=128,source_curve_anchor_hashes_checked=record_count,selected_channel_arrays_exact=6144,fused_arrays=9216,coordinates_independently_checked=coordinates,maximum_scalar_error=maximum_error,old_control_arrays_independently_verified=64,output_hashes={'checks.csv':sha(out/'checks.csv')},detector_benchmark_run=False,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,scope='All aligned real cue reductions checked with independent scalar arithmetic/order statistics. No predictions,GT-based cut selection or detector performance. Source heldout distance verification and training sampling retain their original scope.'))
    print(json.dumps(dict(status='passed_real_fusion_preparation_only',panels=128,arrays=9216,coordinates=coordinates,maximum_error=maximum_error)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--show-plan',action='store_true');args=parser.parse_args()
    if args.show_plan:print(json.dumps(dict(source_files=source_files(),panels=128,fused_arrays=9216,detector_metrics=False)))
    else:main()
