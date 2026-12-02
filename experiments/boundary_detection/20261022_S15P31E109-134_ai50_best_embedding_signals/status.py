"""Read-only status; in-flight decode counts are never counted as saved embeddings."""
import json,pathlib,re
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2];cfg=json.loads((H/'config.yaml').read_text(encoding='utf-8'))
ds=json.loads((R/cfg['dataset_root']/'data/dataset.json').read_text(encoding='utf-8'))
done={p.stem:json.loads(p.with_suffix('.json').read_text(encoding='utf-8')) for p in (H/'features').glob('*.npz') if p.with_suffix('.json').exists()}
pending=[m for m in ds['videos'] if m['id'] not in done]
result=dict(saved_clips=len(done),total_clips=65,saved_frames=sum(r['samples'] for r in done.values()),total_frames=21268,
 saved_clip_wall_seconds=sum(r['wall_seconds'] for r in done.values()))
if pending:
 m=pending[0];log=H/'features'/(m['id']+'.decode.log');s=log.read_text(encoding='utf-8',errors='replace')[-100000:] if log.exists() else ''
 matches=re.findall(r'\bn:\s*(\d+)\s+pts:',s)
 result.update(current_clip=m['id'][:12],current_duration_s=m['duration_s'],current_decoded_frames=int(matches[-1])+1 if matches else 0,
 current_not_saved=True)
state=H/'continuation-status.json'
if state.exists():result['continuation']=json.loads(state.read_text(encoding='utf-8'))['status']
print(json.dumps(result,ensure_ascii=False))
