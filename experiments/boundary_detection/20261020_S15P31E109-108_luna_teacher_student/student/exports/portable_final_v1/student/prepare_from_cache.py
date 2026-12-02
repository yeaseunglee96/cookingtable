"""Add validated AI auxiliary targets to immutable prepared human cache; no91 NPZ."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE.parents[2]


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    global HERE,BASE,ROOT
    p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--baseline',default='human_v1')
    p.add_argument('--student-root',default=str(HERE));p.add_argument('--context-root')
    p.add_argument('--teacher-ids-from');p.add_argument('--archive-only',action='store_true');args=p.parse_args()
    HERE=Path(args.student_root).resolve();BASE=Path(args.context_root).resolve() if args.context_root else HERE.parent;ROOT=BASE.parents[2]
    baseline=HERE/'datasets'/args.baseline;meta=read(baseline/'metadata.json')
    assert not meta['teacher_inputs'],'Base must be the immutable human-only snapshot'
    assert sha(baseline/'data.npz')==meta['data_sha256']
    assert sha(BASE/'cohort.json')==meta['root_cohort_sha256'] and sha(BASE/'config.yaml')==meta['root_config_sha256']
    assert hashlib.sha256(json.dumps(meta['config'],sort_keys=True).encode()).hexdigest()==meta['config_sha256']
    # Verify original checked reference bytes, or coordinator's portable archive.
    manifest_file=BASE/'portable/review_sources/manifest.json'
    archive=read(manifest_file) if manifest_file.exists() else None
    def reference(v,kind):
        wanted=v[kind+'_sha256'];original=ROOT/v[kind+'_path']
        if not args.archive_only and original.exists() and sha(original)==wanted:return original
        root=BASE/'portable/review_sources'
        if archive:
            entry=next(r for r in archive['files'] if r['id']==v['id'] and r['kind']==kind+'_path')
            snapshot=BASE/entry['snapshot_path']
            assert entry['sha256']==wanted and sha(snapshot)==wanted
            return snapshot
        if root.exists():
            # Content-address lookup avoids depending on archive filename conventions.
            ext='.json' if kind=='review' else '.csv'
            for f in root.rglob('*'+ext):
                if f.name!='manifest.json' and sha(f)==wanted:return f
        raise RuntimeError('Missing exact archived '+kind+' for '+v['id'])
    for v in meta['videos']:
        review=read(reference(v,'review'));reference(v,'csv')
        segments=[s for item in review['videos'] if item['sha256'].removeprefix('sha256:')==v['oid'] for s in item['annotation']['segments']]
        assert len(segments)==v['segments_count'] and all(s.get('reviewed') is True for s in segments)
    source=HERE/'student_v2.py'
    if not source.exists():
        options=[p for p in (HERE/'datasets').glob('*/student_source.py') if b"teacher_validated" in p.read_bytes()]
        source=options[0]
    source_hash=sha(source)
    out=HERE/'datasets'/args.dataset;out.mkdir(parents=True,exist_ok=False)
    with np.load(baseline/'data.npz',allow_pickle=False) as z:payload={k:z[k].copy() for k in z.files}
    for k in payload:
        if k.startswith(('teacher__','teacher_mask__')):payload[k].fill(0)
    registry_bytes=(BASE/'state.json').read_bytes();registry=json.loads(registry_bytes)['jobs']
    wanted={x['job_id'] for x in read(HERE/'datasets'/args.teacher_ids_from/'metadata.json')['teacher_inputs']} if args.teacher_ids_from else None
    videos={v['id']:v for v in meta['videos']};teacher_inputs=[];snap=out/'teacher_sources';snap.mkdir()
    (out/'prepare_source.py').write_bytes(Path(__file__).read_bytes())
    (snap/'registry_snapshot.json').write_bytes(registry_bytes)
    for jobfile in sorted((BASE/'jobs').glob('*/request.json')):
        job=read(jobfile);vid=job['video_id'].removeprefix('sha256-');jid=job['job_id']
        if vid not in videos or videos[vid]['split']!='train' or job['split']!='train':continue
        if wanted is not None and jid not in wanted:continue
        record=registry.get(jid,{})
        if record.get('status')!='teacher_validated':continue
        response=(BASE/record['response_path']).resolve()
        assert sha(jobfile)==record['request_sha256'] and sha(response)==record['response_sha256']
        assert job['sample_fps']==1 and job['frame_height']==720
        data=read(response);assert data['job_id']==jid and all(s.get('reviewed') is False for s in data['segments'])
        ts=payload['times__'+vid]
        excluded_start=int(np.sum(payload['mask__'+vid] & (ts==job['window_start_s'])))
        mask=payload['mask__'+vid] & (ts>job['window_start_s']) & (ts<job['window_end_s'])
        target=np.zeros(len(ts),dtype=np.float32)
        for b in data['boundaries']:
            when=b['time_s'];point=(ts-1.<when)&(when<=ts)
            if b.get('uncertain') or b['kind'] in ['uncertain','shot_change']:mask &= ~(np.abs(ts-when)<=1.)
            elif b['kind'] in ['cooking_event','both']:target[point]=1.
            else:raise ValueError('Unknown boundary kind')
        for s in data['segments']:
            if s.get('uncertain'):mask &= ~((ts>=s['start_s'])&(ts<s['end_s']))
        assert not np.any(payload['teacher_mask__'+vid]&mask)
        payload['teacher__'+vid][mask]=target[mask];payload['teacher_mask__'+vid]|=mask
        (snap/(jid+'.request.json')).write_bytes(jobfile.read_bytes());(snap/(jid+'.response.json')).write_bytes(response.read_bytes())
        teacher_inputs.append(dict(job_id=jid,id=vid,split='train',response_path=str(response),response_sha256=sha(response),
                 request_sha256=record['request_sha256'],used_samples=int(mask.sum()),positive_samples=int(target[mask].sum()),
                 reference_type='AI auxiliary; never human GT',actual_model=data.get('actual_model'),registry_status='teacher_validated',
                 policy='core_start_excluded_v2; cooking_event/both positive; shot_change-only/uncertain +/-1s masked',
                 excluded_core_start_samples=excluded_start))
    assert teacher_inputs and (wanted is None or {t['job_id'] for t in teacher_inputs}==wanted)
    np.savez_compressed(out/'data.npz',**payload)
    result=copy.deepcopy(meta);result.update(dataset=args.dataset,teacher_inputs=teacher_inputs,teacher_samples=sum(t['used_samples'] for t in teacher_inputs),
               data_sha256=sha(out/'data.npz'),code_sha256=source_hash,
               cache_preparation=dict(base_dataset=args.baseline,base_data_sha256=meta['data_sha256'],raw91_features_required=False,
                   tool_sha256=sha(Path(__file__)),checked_reference_archive_available=archive is not None,
                   registry_sha256=hashlib.sha256(registry_bytes).hexdigest()),
               teacher_edge_policy='core_start_excluded_v2',excluded_core_start_samples=sum(t['excluded_core_start_samples'] for t in teacher_inputs))
    (out/'metadata.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'student_source.py').write_bytes(source.read_bytes())
    print(json.dumps(dict(dataset=args.dataset,jobs=len(teacher_inputs),samples=result['teacher_samples'],data_sha256=result['data_sha256'],raw91_features_required=False)),flush=True)


if __name__=='__main__':main()
