"""Independent scalar reductions for all128 W60 panels;source distances retain W59 scope."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from gated_appearance_saved_model import SavedGatedAppearanceBoundaries
from multiscale_fusion_sources import source_names


def main(run):
    root=HERE/'runs'/run;target=root/'multiscale_fusion_curve_validation.json';assert not target.exists()
    protocol=json.loads((root/'protocol.json').read_text(encoding='utf-8'));cfg=protocol['config'];source=HERE/'runs'/cfg['source_run'];source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    publication=json.loads((source/'publication_validation.json').read_text(encoding='utf-8'));assert publication['status']=='passed'
    validation=json.loads((root/'validation.json').read_text(encoding='utf-8'));assert validation['status']=='passed' and validation['conditions']==339328 and validation['configurations']==10604
    assert sha(HERE/protocol['config_file'])==protocol['config_sha256'] and all(v for k,v in validation.items() if k.endswith('_unchanged'))
    for name,digest in protocol['content_features']['source_hashes'].items():assert sha(source/name)==digest==publication['artifact_hashes'][name]
    assert protocol['content_features']['source_publication_sha256']==sha(source/'publication_validation.json')
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    archive=QueryScoreArchive(source_protocol['config']['score_archive_run']);base=SavedGatedAppearanceBoundaries(archive,source_protocol['config'],source)
    assert archive.protocol['inputs']==protocol['inputs'] and archive.protocol['fold_by_video']==protocol['fold_by_video']
    assert base.receipt==protocol['content_features']['frozen_score_inputs']
    prepared=HERE/'diagnostics'/cfg['fusion_preparation'];prep=json.loads((prepared/'receipt.json').read_text(encoding='utf-8'));assert prep['status']=='passed_real_fusion_preparation_only' and sha(prepared/'receipt.json')==protocol['preflight_sha256']
    assert all(sha(prepared/n)==h for n,h in prep['output_hashes'].items())
    with (prepared/'checks.csv').open(encoding='utf-8-sig',newline='') as stream:checks=list(csv.DictReader(stream))
    prepared_hashes={(int(r['fold']),r['video_id'],r['raw_view'],r['form'],r['operator'],r['positive_mode'],r['negative_mode']):r['values_sha256'] for r in checks};assert len(prepared_hashes)==9216
    seen=set();array_keys=set();arrays=coordinates=0;maximum_error=0.
    with gzip.open(root/'multiscale_fusion_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);f,vid,raw,form,op=(row[k] for k in ['outer_fold','video_id','raw_view','form','operator']);key=f,vid,raw,form,op;assert key not in seen;seen.add(key)
            assert raw in ['paired','content'] and form in ['contrast','profile','both'] and op in ['mean','median','maximum']
            modes=['contrast','profile'] if form=='both' else [form];channels=[(raw+'_'+mode,width) for mode in modes for width in [.5,1.,2.]]
            assert row['channels']==[dict(view=v,half_width_s=w) for v,w in channels]
            anchors=archive.anchors[f,vid];assert row['anchors_sha256']==hashlib.sha256(np.asarray(anchors,dtype='<f8').tobytes()).hexdigest()
            assert set(row['scores'])=={'exact/uniform','exact/proposals','augmented/uniform','augmented/proposals'}
            for pm,nm in itertools.product(['exact','augmented'],['uniform','proposals']):
                values=[base.candidate[f,vid,view,width,pm,nm] for view,width in channels];actual=np.asarray(row['scores'][pm+'/'+nm],float)
                assert actual.shape==anchors.shape and np.isfinite(actual).all() and np.all((actual>=0)&(actual<=1))
                independent=[]
                for i in range(len(anchors)):
                    column=sorted(float(x[i]) for x in values);n=len(column)
                    expected=math.fsum(column)/n if op=='mean' else column[-1] if op=='maximum' else column[n//2] if n%2 else (column[n//2-1]+column[n//2])/2
                    independent.append(expected)
                error=float(abs(actual-np.asarray(independent)).max());assert error<=np.finfo(float).eps*len(channels);maximum_error=max(maximum_error,error)
                array_key=key+(pm,nm);assert array_key not in array_keys;array_keys.add(array_key)
                assert hashlib.sha256(np.asarray(actual,dtype='<f8').tobytes()).hexdigest()==prepared_hashes[array_key]
                arrays+=1;coordinates+=len(actual)
    expected_keys=set(itertools.product(range(4),sorted(archive.protocol['fold_by_video']),['paired','content'],['contrast','profile','both'],['mean','median','maximum']))
    assert seen==expected_keys and len(seen)==2304 and arrays==9216 and array_keys==set(prepared_hashes)
    names=source_names('verify_multiscale_fusion_curves.py','config_multiscale_fusion_search.json','config_gated_appearance_search.json','MULTISCALE_FUSION_SEARCH_PROTOCOL.md')
    for name in names:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip()
    proof=dict(status='passed',curves_checked=2304,full_arrays_recomputed=9216,aligned_panels_checked=128,coordinates_recomputed=coordinates,maximum_scalar_error=maximum_error,real_preparation_arrays_exact=9216,input_hashes={n:sha(root/n) for n in ['protocol.json','validation.json','multiscale_fusion_curves.jsonl.gz']},source_input_hashes={n:sha(source/n) for n in ['publication_validation.json','protocol.json','gated_appearance_curves.jsonl.gz','gated_appearance_curve_validation.json']},preparation_receipt_sha256=sha(prepared/'receipt.json'),source_hashes={n:sha(HERE/n) for n in names},paid_calls=0,scope='All128outer-fold/query panels and9216fusions independently reduced with scalar fsum/sorted order statistics. Not a new distance/encoder audit:source W59 heldout distances fully recomputed,training distances retain original full/sampled scope. No GT metrics or independent generalization claim.')
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['input_hashes','source_input_hashes','source_hashes']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
