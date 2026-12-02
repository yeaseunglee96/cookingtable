"""Check actual completed-batch tool targets without exporting transcript content."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from prepare_context import HERE, dump, sha


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def key(path):
    return str(Path(str(path).strip('"')).resolve()).casefold()


def audit(root, out):
    assert root.resolve().is_relative_to(HERE.resolve()) and out.resolve().is_relative_to(root.resolve())
    progress=read(root/'progress.json')
    rows=[]
    for chunk in progress['chunks']:
        folder=root/'chunks'/f"{chunk['chunk_index']:03d}"
        dispatched=read(folder/'dispatch.json')
        source=read(folder/'validation-result.json')['result_source']
        transcript=Path(source['transcript'])
        text=transcript.read_text(encoding='utf-8')
        lines=text.splitlines() if text.endswith('\n') else text.splitlines()[:-1]
        events=[json.loads(line) for line in lines if line.strip()]
        events=[x for x in events if dispatched['baseline']<=x.get('step_index',-1)<=source['step_index']]
        inputs=read(folder/'input.json')
        images={key(x['image_absolute_path']) for x in inputs['jobs']}
        metadata={key(folder/'input.json'),key(folder/'output-schema.json')}
        calls=[]
        for event in events:
            for call in event.get('tool_calls',[]):
                name=call.get('name')
                path=call.get('args',{}).get('Path','')
                normalized=key(path) if path else ''
                allowed=name=='read_file' and normalized in images|metadata
                calls.append({'step_index':event['step_index'],'tool':name,'allowed_current_batch_target':allowed,
                              'target_kind':'image' if normalized in images else 'metadata' if normalized in metadata else 'unlisted',
                              'target_path_sha256':hashlib.sha256(normalized.encode()).hexdigest()})
        assert calls and all(x['allowed_current_batch_target'] for x in calls),'Unlisted tool/target: preserve evidence and investigate, never call it authorized'
        rows.append({'chunk_index':chunk['chunk_index'],'request_id':dispatched['id'],
                     'metadata_tool_calls':sum(x['target_kind']=='metadata' for x in calls),
                     'image_tool_calls':sum(x['target_kind']=='image' for x in calls),'calls':calls,
                     'response_step_index':source['step_index']})
    result={'created_at':datetime.now(timezone.utc).isoformat(),'code_sha256':sha(Path(__file__)),
            'completed_chunks_checked':len(rows),'validated_samples_at_snapshot':progress['validated_frames'],
            'expected_total_samples':progress['total_frames'],'actual_calls':rows,
            'all_observed_tools_read_file_and_current_batch_only':True,
            'scope':'Tool args/record boundaries only, no exported prompt/transcript/hidden reasoning. Does not prove semantic accuracy or globally absent prior-context data. No model/API invocation.',
            'new_model_calls':0,'source_files_modified':False}
    dump(out,result)
    print({'chunks':len(rows),'validated_samples':progress['validated_frames'],
           'actual_image_reads':sum(x['image_tool_calls'] for x in rows),'scope_check':'PASS'})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();audit(args.run,args.out)
