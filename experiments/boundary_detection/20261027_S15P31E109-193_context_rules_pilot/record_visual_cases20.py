"""Record the root agent's limited image spot-checks, not human review."""
from pathlib import Path
import pilot20 as p
import run as base

if __name__=='__main__':
    notes=[]
    for prefix,indices,note in [
      ('b59cc7f2',[1,4], 'Selected images show chopsticks at the pan edge, then a folded white pad touching the yellow surface. Distinct manipulation phases are plausible within the older single Cooking egg crepe interval; not a full temporal or human validation.'),
      ('152a518d',[2,5], 'Selected images support knife/strip manipulation and relocating a brown strip. Exact cooked-meat identity is not established visually; old AI says konjac, which is also not human GT. Preserve motion distinctions but flag identity overstatement.'),
      ('580ee22d',[15,24], 'Counterexample: sample15 has no visible hand, but the model labels pointing with visibility=observed. At24 a blurred hand is near the top edge, which does not clearly establish pointing. This exposes unsupported action certainty despite image receipts/schema success. It was the first32image batch, followed by12 explicit rereads; contribution of batch presentation versus context inference is unmeasured. Do not silently correct the raw label or count this targeted spot-check as an error-rate estimate.'),
    ]:
        c=next(c for c in p.all_clips() if c['clip_sha256'].startswith(prefix))
        jobs=base.read(p.clip_root(c)/'frames.json')['jobs']
        notes.append({'original_sha256':c['original_sha256'],'clip_sha256':c['clip_sha256'],
          'inspected_samples':[{'sample_index':i,'frame_sha256':jobs[i]['frame_sha256'],'path':jobs[i]['image_absolute_path']} for i in indices],
          'finding':note,'old_labels_path':c['labels_path'],'new_summary':str((p.clip_root(c)/'descriptive-summary.json').relative_to(p.REPO)).replace('\\','/')})
    p.write(p.ROOT/'agent-visual-spot-checks.json',{'reviewer':'root agent visual spot-check','human_reviewed':False,
      'independent_quality_evaluation':False,'scope':'6 selected images in3 previously read clips; not representative accuracy','cases':notes})
