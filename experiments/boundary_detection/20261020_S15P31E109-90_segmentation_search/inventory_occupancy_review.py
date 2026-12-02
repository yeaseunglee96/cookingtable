"""Identify exact published-sheet reuse; never auto-complete new frame judgment."""
import argparse
import json
from pathlib import Path
from search import HERE, sha, dump


def main(run, prior):
    for name in [run, prior]:assert Path(name).name == name and name not in ['.', '..']
    target = HERE/'runs'/run;before = HERE/'runs'/prior
    post = json.loads((HERE/'pipeline_receipts'/(run+'_postprocess.json')).read_text(encoding='utf-8'))
    if post['status'] != 'automatic_postprocess_complete_agent_frame_review_pending':
        completion = json.loads((target/'postprocess_completion_validation.json').read_text(encoding='utf-8'))
        recovery_path = HERE/'pipeline_receipts'/(run+'_post_recovery.json')
        recovery = json.loads(recovery_path.read_text(encoding='utf-8'))
        assert completion['status'] == 'passed' and completion['total_steps'] == 20
        assert completion['original_failure_sha256'] == sha(HERE/'pipeline_receipts'/(run+'_postprocess.json'))
        assert completion['recovery_receipt_sha256'] == sha(recovery_path)
        assert recovery['status'] == 'passed_remaining_steps_only_agent_review_pending'
        assert len(post['completed_steps']) == 18 and len(recovery['completed_steps']) == 2
        assert all(r['exit_code'] == 0 for r in post['completed_steps']+recovery['completed_steps'])
    publication = before/'publication_validation.json'
    validated = json.loads(publication.read_text(encoding='utf-8'));assert validated['status'] == 'passed'
    hashes = validated['artifact_hashes'];candidates = {}
    def published(path):
        digest = sha(path);assert hashes[path.relative_to(before).as_posix()] == digest
        return digest
    for suffix in ['', 'c', 'b']:
        for sub, cases_name, doc_name in [('', 'visual_cases.json', 'visual_review.md'),
                                           ('false_positive_review', 'cases.json', 'review.md')]:
            base = before/suffix/sub;marker_path = base/'agent_review_complete.json'
            marker = json.loads(marker_path.read_text(encoding='utf-8'))
            assert marker['status'] == 'agent_sampled_frame_review_complete'
            assert marker['human_review'] is False and marker['full_video_playback'] is False
            assert marker['case_source_sha256'] == published(base/cases_name)
            assert marker['review_sha256'] == published(base/doc_name)
            marker_sha = published(marker_path);review_sha = published(base/doc_name)
            cases = json.loads((base/cases_name).read_text(encoding='utf-8'));assert len(cases) == 4
            for case in cases:
                path = base/case['image'];digest = published(path)
                assert marker['image_hashes'][case['image']] == case['image_sha256'] == digest
                candidates.setdefault(digest, []).append(dict(source_image=path.relative_to(HERE).as_posix(),
                    source_marker=marker_path.relative_to(HERE).as_posix(), source_review=(base/doc_name).relative_to(HERE).as_posix(),
                    source_image_sha256=digest, source_marker_sha256=marker_sha, source_review_sha256=review_sha,
                    source_publication=publication.relative_to(HERE).as_posix(), source_publication_sha256=sha(publication)))
    inventory = []
    for suffix in ['', 'c', 'b']:
        for sub, filename in [('', 'visual_cases.json'), ('false_positive_review', 'cases.json')]:
            base = target/suffix/sub;casefile = base/filename
            cases = json.loads(casefile.read_text(encoding='utf-8'));assert len(cases) == 4
            for case in cases:
                path = base/case['image'];digest = sha(path);assert case['image_sha256'] == digest
                matches = sorted(candidates.get(digest, []), key=lambda r:r['source_image'])
                inventory.append(dict(image=path.relative_to(HERE).as_posix(), sha256=digest,
                    case_file=casefile.relative_to(HERE).as_posix(), matches=len(matches),
                    reuse=matches[0] if matches else None))
    assert len(inventory) == 24
    out = target/'review_reuse_candidate_inventory.json';assert not out.exists()
    dump(out, inventory)
    print(json.dumps(dict(status='inventory_only_new_images_still_pending', total=24,
        exact_published_reuse=sum(r['reuse'] is not None for r in inventory),
        new_images_requiring_direct_inspection=sum(r['reuse'] is None for r in inventory),
        generator_sha256=sha(Path(__file__)))))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');parser.add_argument('--prior',required=True)
    args=parser.parse_args();main(args.run,args.prior)
