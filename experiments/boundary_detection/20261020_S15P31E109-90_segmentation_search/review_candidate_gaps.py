"""Extract all previously unreviewed candidate-gap cases; no new inference."""
from pathlib import Path
import csv
import json
import subprocess
from datetime import datetime,timezone
from analyze_run import make_strip
from search import HERE,ROOT,sha,dump


def main():
    prior=HERE/'diagnostics/20261020_candidate_coverage_v2'
    previous=json.loads((prior/'visual_cases.json').read_text(encoding='utf-8'))
    reviewed={(r['video_id'],int(r['boundary_index'])) for r in previous}
    with (prior/'per_boundary_nearest.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
    gaps=[r for r in rows if float(r['nearest_abs_error_s'])>1+1e-9 and (r['video_id'],int(r['boundary_index'])) not in reviewed]
    assert len(gaps)==11
    out=HERE/'diagnostics/20261020_remaining_candidate_gaps_v1';out.mkdir(parents=True,exist_ok=False);(out/'images').mkdir()
    protocol=json.loads((HERE/'runs/20261020_wave19_late_fusion_all32/protocol.json').read_text(encoding='utf-8'));items={i['id']:i for i in protocol['inputs']};cases=[];hashes={}
    dump(out/'protocol.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),
         selection='All 11 remaining GT boundaries with nearest pooled candidate farther than 1s; exclude exactly the three previously inspected largest-gap cases.',
         input_csv_sha256=sha(prior/'per_boundary_nearest.csv'),previous_cases_sha256=sha(prior/'visual_cases.json'),model_calls=0,paid_calls=0,
         limitations='Post-hoc agent frame inspection, not human relabeling or independent test. GT times and labels stay unchanged. The separate one-to-one collision is not among these nearest-distance gaps.'))
    for row in gaps:
        item=items[row['video_id']];ref=item['boundaries'][int(row['boundary_index'])]
        assert sha(ROOT/item['label'])==item['label_sha256']
        if item['id'] not in hashes:
            hashes[item['id']]=sha(ROOT/item['video']);assert hashes[item['id']]==item['video_sha256']
        image=out/'images'/(item['id']+'_'+row['boundary_index']+'.jpg')
        make_strip(ROOT/item['video'],float(row['gt_time_s']),image,ref['raw_label'])
        cases.append(dict(**row,raw_label=ref['raw_label'],image='images/'+image.name,image_sha256=sha(image),original_video_sha256=hashes[item['id']],label_sha256=item['label_sha256'],status='sampled_agent_review_pending_not_human_reviewed'))
        dump(out/'visual_cases.json',cases)
        print(json.dumps(dict(event='case_extracted',video_id=item['id'],boundary_index=row['boundary_index'],time_s=row['gt_time_s'],label=ref['raw_label'],completed=len(cases),total=len(gaps))),flush=True)
    dump(out/'validation.json',dict(status='extraction_passed_agent_review_pending',cases=len(cases),original_video_hashes_checked=True,label_hashes_checked=True,model_calls=0,paid_calls=0))


if __name__=='__main__':main()
