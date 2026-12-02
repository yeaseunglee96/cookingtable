"""Bind actual recorded observations and exact published-image reuse to24cases."""
import json
from search import HERE,sha,dump


def main():
    root=HERE/'runs/20261021_wave60_multiscale_fusion32'
    post=json.loads((HERE/'pipeline_receipts/20261021_wave60_multiscale_fusion32_post.json').read_text())
    assert post['status']=='automatic_postprocess_complete_agent_frame_review_pending'
    inventory=json.loads((root/'review_reuse_candidate_inventory.json').read_text())
    observations=json.loads((root/'direct_frame_observations.json').read_text());direct={r['image']:r for r in observations};assert len(direct)==len(observations)
    assert not (root/'standard_frame_review_validation.json').exists()
    # Validate every case before creating any completion marker or editing notes.
    inventory_by_image={r['image']:r for r in inventory};assert len(inventory_by_image)==len(inventory)==24
    expected=set()
    for short in ['', 'p','s']:
        for sub,filename in [('', 'visual_cases.json'),('false_positive_review','cases.json')]:
            base=root/short/sub;assert not (base/'agent_review_complete.json').exists()
            cases=json.loads((base/filename).read_text());assert len(cases)==4
            for case in cases:
                path=base/case['image'];key=path.relative_to(root).as_posix();assert key not in expected;expected.add(key)
                digest=sha(path);assert digest==case['image_sha256']
                entry=inventory_by_image[path.relative_to(HERE).as_posix()];assert entry['sha256']==digest
                if key in direct:
                    assert direct[key]['image_sha256']==digest and direct[key]['observation'].strip()
                else:
                    source=entry['reuse'];assert source is not None,'Actual observation required:'+key
                    assert source['source_image_sha256']==digest
                    for field in ['source_image','source_marker','source_review','source_publication']:
                        assert sha(HERE/source[field])==source[field+'_sha256']
                    published=json.loads((HERE/source['source_publication']).read_text());assert published['status']=='passed'
                    marker=json.loads((HERE/source['source_marker']).read_text());assert marker['status']=='agent_sampled_frame_review_complete' and not marker['human_review']
    assert set(direct)<=expected and len(expected)==24
    total=new=reused=0;proofs=[]
    for short in ['', 'p','s']:
        for sub,filename,reviewfile in [('', 'visual_cases.json','visual_review.md'),('false_positive_review','cases.json','review.md')]:
            base=root/short/sub;cases=json.loads((base/filename).read_text());assert len(cases)==4
            target=base/'agent_review_complete.json';assert not target.exists()
            lines=['','## Recorded agent frame observations','',
                'Sampled original-video sheets only;not human review,full video playback or exact decoder PTS validation. Original human labels and matching status are unchanged. Meaningful subactions inside broad labels remain benchmark unmatched predictions.','']
            reused_cases=[];new_cases=0
            for case in cases:
                path=base/case['image'];key=path.relative_to(root).as_posix();digest=sha(path);assert digest==case['image_sha256']
                entry=next(r for r in inventory if r['image']==path.relative_to(HERE).as_posix());assert entry['sha256']==digest
                if key in direct:
                    observed=direct[key];assert observed['image_sha256']==digest and observed['observation'].strip()
                    note=observed['observation'];new+=1;new_cases+=1
                else:
                    source=entry['reuse'];assert source is not None,'New image requires actual observation:'+key
                    for field in ['source_image','source_marker','source_review','source_publication']:assert sha(HERE/source[field])==source[field+'_sha256']
                    publication=json.loads((HERE/source['source_publication']).read_text());assert publication['status']=='passed'
                    marker=json.loads((HERE/source['source_marker']).read_text());assert marker['status']=='agent_sampled_frame_review_complete' and not marker['human_review']
                    reused_cases.append(dict(image=case['image'],**source));reused+=1
                    note='Exact published image and prior agent scene interpretation reused from '+source['source_review']+'. Current timestamp/prediction metadata below is separate from that prior policy.'
                lines+=['### '+case['image'],'',note,'', 'Current case metadata: `'+json.dumps({k:v for k,v in case.items() if k not in ['image','image_sha256']},ensure_ascii=False)+'`','']
                total+=1
            existing=(base/reviewfile).read_text(encoding='utf-8') if (base/reviewfile).exists() else '# Agent sampled original-frame review\n';(base/reviewfile).write_text(existing+'\n'+'\n'.join(lines),encoding='utf-8')
            marker=dict(status='agent_sampled_frame_review_complete',cases=4,newly_inspected_cases=new_cases,verified_identical_reused_cases=reused_cases,case_source_sha256=sha(base/filename),review_sha256=sha(base/reviewfile),image_hashes={c['image']:sha(base/c['image']) for c in cases},human_review=False,full_video_playback=False,exact_decoder_pts_validated=False)
            dump(target,marker);proofs.append(dict(marker=target.relative_to(root).as_posix(),sha256=sha(target)))
    assert total==24 and new==len(direct) and new+reused==24
    dump(root/'standard_frame_review_validation.json',dict(status='passed',sheets=24,newly_inspected_cases=new,verified_identical_reused_cases=reused,distinct_new_image_hashes=len({r['image_sha256'] for r in observations}),markers=proofs,direct_observations_sha256=sha(root/'direct_frame_observations.json'),inventory_sha256=sha(root/'review_reuse_candidate_inventory.json'),human_review=False,full_video_playback=False,scope='Agent sampled original frames and exact published-image reuse;not a new human GT review or exact decoder PTS audit.'))
    print(json.dumps(dict(status='passed',sheets=total,direct=new,reused=reused)),flush=True)


if __name__=='__main__':main()
