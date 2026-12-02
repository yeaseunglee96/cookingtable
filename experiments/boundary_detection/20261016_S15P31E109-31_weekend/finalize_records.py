"""Consolidate completed phases without double-counting reused model calls."""
import json,re,subprocess
from dotenv import dotenv_values
import run
def main():
    out=run.HERE/'runs/20261016_initial';phases=[json.loads((out/folder/'summary.json').read_text(encoding='utf-8')) for folder in ['s2','s2_finalists']]
    rows=[r for phase in phases for r in phase['results']];assert len({(r['video_id'],r['method']) for r in rows})==len(rows)
    fields=['promptTokenCount','candidatesTokenCount','thoughtsTokenCount','totalTokenCount']
    usage={k:sum(p['usage'][k] for p in phases) if all(p['usage'].get(k) is not None for p in phases) else None for k in fields}
    combined={'status':'completed','videos':3,'methods':sorted({r['method'] for r in rows}),'video_method_results':rows,'actual_benchmark_requests':sum(p['calls'] for p in phases),'successful_batches':sum(p['successful_batches'] for p in phases),'failed_attempts':sum(p['failed_attempts'] for p in phases),'usage':usage,'missing_usage_calls':sum(p['missing_usage_calls'] for p in phases),'probe_requests_separate':1,'probe_usage':json.loads((out/'s2/api_probe/receipt.json').read_text(encoding='utf-8'))['usage'],'reused_uniform_calls_counted_once':True,'evaluation_scope':'3 videos, single repeat, heuristic coarse taxonomy and carry-forward reconstruction; not full recipe labeling or production S2 performance'}
    manifests=[p for phase in ['s2','s2_finalists'] for p in (out/phase/'calls').rglob('request_manifest.json')]
    combined['actual_image_input_instances_including_retries']=sum(len(json.loads(p.read_text(encoding='utf-8'))['images']) for p in manifests)
    run.dump(out/'s2_comparison_summary.json',combined)
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'));embedding=json.loads((out/'embedding/protocol.json').read_text(encoding='utf-8'))
    assert embedding['status']=='completed'
    run.dump(out/'experiment_summary.json',{'status':'completed','input_videos':13,'development_videos':2,'evaluation_videos':11,'s1_conditions':31,'equal_frame_budget_observations':1209,'candidate_metric_rows':1209,'phase_scope':{'protocol.json':'Frozen initial non-model run.py phase only: its model_inference_calls=0 does not describe later embedding/S2 extensions','reference_baselines':'Two fixed reference score definitions, post-hoc audit; no S2 shortlist change','embedding':'User-approved CLIP ViT-B-16 LAION2B and facebook/dinov2-base; 13 completed videos on CPU; interrupted initial local attempt retained separately and its extra compute is unmeasured','s2_and_s2_finalists':'Gemini 3.8 Flash / medium; 95 actual benchmark requests plus 1 separately recorded API probe'},'model_settings_files':['embedding/protocol.json','embedding/weight_fingerprints.json','s2/protocol.json','s2_finalists/protocol.json'],'candidate_selection_scope':'selection_scope_addendum.json','reference_scope':'exported human review flags, not newly created independent human consensus','automatic_pan_tracking_measured':False,'video_and_label_edits':False})
    run.dump(out/'repository_checks.json',{'dataset_hash_validation':{'command':'python tools/dataset/validate.py --hash','exit_code':0,'videos':211,'lfs_pointers':0,'label_segments':488},'experiment_index_validation':{'command':'python tools/dataset/validate_experiments.py','exit_code':0,'index_rows':39,'families':6,'aliases':158},'tests':[{'command':'python -m unittest discover -s tests -p test_experiment_layout.py','passed':5},{'command':'python -m unittest discover -s tests -p test_dataset.py','passed':4},{'command':'node --test tests/test_label_csv.cjs','passed':3},{'command':'node --test tests/test_recorded_paths.cjs','passed':3},{'command':'python -m unittest discover -s experiments/boundary_detection/20261016_S15P31E109-31_weekend -p test_protocol.py','passed':5}],'evidence':'Commands executed successfully during this session after the 48-alias repair; raw media and labels were not edited.'})
    env=dotenv_values(run.ROOT.parent/'.env');secrets=[v.encode() for k,v in env.items() if v and re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>=12]
    matches=[];checked=0
    for p in run.HERE.rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts:
            raw=p.read_bytes();checked+=1
            if any(secret in raw for secret in secrets):matches.append(p.relative_to(run.HERE).as_posix())
    assert not matches,'Credential literal detected in owned artifact files; do not publish'
    changed=subprocess.check_output(['git','diff','--name-only','e8378e7e','--','video'],cwd=run.ROOT,text=True).splitlines();assert not changed
    run.dump(out/'publication_checks.json',{'credential_literals_detected':False,'owned_files_scanned':checked,'credential_values_never_serialized':True,'video_and_label_paths_changed':changed,'provider_responses_and_receipts_preserved':True})
    print('Final records consolidated:',combined['actual_benchmark_requests'],'actual benchmark requests;',combined['failed_attempts'],'failed attempts preserved; credential scan passed')
if __name__=='__main__':main()
