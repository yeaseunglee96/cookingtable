"""Offline partial-checkpoint verifier. No transport, model, DB or output mutation."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    root=HERE/'runs/broader-context1'
    checkpoint=read(root/'portable-checkpoint.json')
    request_path=HERE/checkpoint['portable_request_file']
    request=read(request_path)
    assert sha(request_path)==read(root/'protocol.json')['request_sha256']
    assert checkpoint['status']=='PARTIAL_USER_WRAP_STOP' and (root/'STOP').is_file()
    assert request['video_sha256']==checkpoint['source_sha256']
    for job in request['jobs']:
        # Relative image/prompt fields are canonical portable locators. Never
        # require or rewrite historical image_absolute_path/prompt receipts.
        assert sha(request_path.parent/job['image'])==job['frame_sha256']
        assert sha(request_path.parent/job['prompt_file'])==job['prompt_sha256']
    observations=[];previous=None
    for item in checkpoint['validated_requests']:
        folder=root/'chunks'/f"{item['chunk_index']:03d}"
        context=read(folder/'input.json');result=read(folder/'validated.json')
        receipt=read(folder/'context-receipt.json');tools=read(folder/'image-tool-evidence.json')
        assert result['session_id']==checkpoint['session_id']
        assert result['conversation_id']==checkpoint['conversation_id']
        assert receipt['response_sha256']==sha(folder/'responses.jsonl')
        assert len(result['observations'])==tools['inspected_frames']==item['frames']
        if previous is not None:assert previous==context['previous_context_summary']
        assert hashlib.sha256(context['previous_context_summary'].encode()).hexdigest()==context['context_summary_sha256']
        for row in result['observations']:
            job=request['jobs'][row['sample_index']]
            assert all(row[k]==job[k] for k in ('sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s'))
        observations.extend(result['observations']);previous=result['context_summary']
    assert [r['sample_index'] for r in observations]==list(range(checkpoint['validated_frames']))
    assert previous==checkpoint['last_validated_context_summary']
    invalid=read(root/'chunks/008/validation-result.json')
    assert hashlib.sha256(invalid['result'].encode()).hexdigest()==checkpoint['unvalidated_completed_request']['original_result_sha256']
    print(json.dumps({'status':'PASS_PARTIAL_NOT_COMPLETE','validated_frames':len(observations),
                      'total_frames':len(request['jobs']),'all205_frame_and_prompt_hashes_verified':True,
                      'context_chain_verified':True,'rejected_chunk_preserved':True,'new_calls':0}))


if __name__=='__main__':main()
