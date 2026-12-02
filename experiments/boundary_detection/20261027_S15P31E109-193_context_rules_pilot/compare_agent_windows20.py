"""Side-by-side root-agent notes and AGY output; no automatic semantic score."""
import json
import pilot20 as p
import run as base

if __name__=='__main__':
    plan=base.read(p.ROOT/'agent-window-plan.json');rows=[]
    for w in plan['windows']:
        notes=p.ROOT/'agent-window-notes'/f"{w['ordinal']:03d}.json"
        note=base.read(notes) if notes.exists() else None
        core={};scope={}
        for folder in sorted((p.ROOT/'clips'/w['clip_sha256']/'chunks').glob('*')):
            if not (folder/'validated.json').exists():continue
            manifest=base.read(folder/'input.json');v=base.read(folder/'validated.json')
            core.update({o['sample_index']:o for o in v['observations'] if o['sample_index'] in manifest['core_samples']})
            evidence=base.read(folder/'image-tool-evidence.json')
            scope.update({i:evidence.get('protocol_compliant',True) for i in manifest['core_samples']})
        selected=[core[s['sample_index']] for s in w['samples'] if s['sample_index'] in core]
        rows.append({'ordinal':w['ordinal'],'original_sha256':w['original_sha256'],'clip_sha256':w['clip_sha256'],
          'samples':w['samples'],'old_labels_path':w['old_labels_path'],'root_agent_note':note,
          'AGY_observations':selected,'AGY_window_complete':len(selected)==len(w['samples']),
          'protocol_compliant':all(scope.get(s['sample_index'],False) for s in w['samples']) if len(selected)==len(w['samples']) else None,
          'replacement_reference_eligible':False,
          'human_reviewed':False,'semantic_judgment':'pending_root_agent_contrast; not human GT'})
    p.write(p.ROOT/'agent-window-comparison.json',{'scope':'20 aggregate-duration midpoint windows; first7 not blind; later notes recorded before seeing corresponding AGY outputs. Never a human accuracy estimate or full boundary-recall test.',
      'planned_images':sum(len(w['samples']) for w in plan['windows']),'agent_note_windows':sum(r['root_agent_note'] is not None for r in rows),
      'AGY_complete_windows':sum(r['AGY_window_complete'] for r in rows),'human_reviewed':False,'windows':rows})
    for r in rows:
        print(json.dumps({'ordinal':r['ordinal'],'complete':r['AGY_window_complete'],
          'AGY':[(o['sample_index'],o['phase'],o['visibility'],o['occurrence_id']) for o in r['AGY_observations']]}))
