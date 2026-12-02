"""Bind8actual direct inspections for explicitly posthoc W55 IoU-high export."""
import json
from search import HERE,sha,dump


def main():
    run='20261020_wave55_segment_paths32';root=HERE/'runs'/run;folder=root/'r';target=root/'extra_iou_frame_review_validation.json';assert not target.exists()
    state_path=HERE/'pipeline_receipts'/(run+'_extra_iou.json');state=json.loads(state_path.read_text())
    assert state['status']=='automatic_extra_iou_analysis_complete_actual_frame_review_pending' and state['posthoc'] and len(state['completed_steps'])==8
    for step in state['completed_steps']:
        assert step['exit_code']==0
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
    path=folder/'direct_frame_observations.json';observations=json.loads(path.read_text());direct={r['image']:r for r in observations};assert len(direct)==len(observations)==8
    plots=json.loads((root/'plot_review_complete.json').read_text());assert plots['agent_visual_inspection'] and 'r' in plots['plots']
    assert all(sha(folder/n)==h for n,h in plots['plots']['r'].items())
    proofs=[];total=0
    for sub,filename,doc in [('', 'visual_cases.json','visual_review.md'),('false_positive_review','cases.json','review.md')]:
        base=folder/sub;marker=base/'agent_review_complete.json';assert not marker.exists();cases=json.loads((base/filename).read_text());assert len(cases)==4
        lines=['# Posthoc IoU-high sampled original-frame review','',state['rationale'],'',
            'Actual agent sheet inspections only;not human GT review,full playback or exact decoder PTS validation. Original labels and predeclared24case review remain unchanged.','']
        for case in cases:
            image=base/case['image'];key=image.relative_to(folder).as_posix();observed=direct[key];assert observed['image_sha256']==sha(image)==case['image_sha256'] and observed['observation'].strip()
            lines+=['## '+case['image'],'',observed['observation'],'','Current case metadata: `'+json.dumps({k:v for k,v in case.items() if k not in ['image','image_sha256']},ensure_ascii=False)+'`',''];total+=1
        (base/doc).write_text('\n'.join(lines),encoding='utf-8')
        dump(marker,dict(status='agent_sampled_frame_review_complete',posthoc=True,cases=4,newly_inspected_cases=4,verified_identical_reused_cases=[],case_source_sha256=sha(base/filename),review_sha256=sha(base/doc),image_hashes={r['image']:sha(base/r['image']) for r in cases},human_review=False,full_video_playback=False,exact_decoder_pts_validated=False))
        proofs.append(dict(marker=marker.relative_to(root).as_posix(),sha256=sha(marker)))
    assert total==8
    dump(target,dict(status='passed',posthoc=True,standard_review_preserved=True,sheets=8,direct_case_inspections=8,distinct_image_hashes=len({r['image_sha256'] for r in observations}),markers=proofs,extra_analysis_receipt_sha256=sha(state_path),direct_observations_sha256=sha(path),plot_review_sha256=sha(root/'plot_review_complete.json'),human_review=False,full_video_playback=False,scope='Extra observed-IoU-high condition only;not an independent method selection or new detector execution.'))
    print(json.dumps(dict(status='passed',posthoc=True,sheets=8,direct=8)),flush=True)


if __name__=='__main__':main()
