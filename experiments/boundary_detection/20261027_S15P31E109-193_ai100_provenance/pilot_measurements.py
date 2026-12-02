"""Completed pilot chronology and exact-string seam diagnostics; no inference."""
from datetime import datetime, timezone
from pathlib import Path

from prepare_context import dump, sha
from train_pilot import ROOT, read


def main():
    draft, progress = read(ROOT/'contextual-label-draft.json'), read(ROOT/'progress.json')
    assert draft['status'] == 'complete' and progress['validated_frames'] == progress['total_frames'] == 35
    rows = []
    for chunk in progress['chunks']:
        folder = ROOT/'chunks'/f"{chunk['chunk_index']:03d}"
        dispatch, result = read(folder/'dispatch.json'), read(folder/'bridge-result.json')
        started = datetime.fromisoformat(dispatch['createdAt'].replace('Z','+00:00'))
        ended = datetime.fromisoformat(result['completedAt'].replace('Z','+00:00'))
        wall = (ended-started).total_seconds()
        assert wall >= 0
        raw = read(folder/'usage.raw.json')
        rows.append({'chunk_index':chunk['chunk_index'],'request_id':dispatch['id'],
                     'frames':chunk['frames'],'started_at':dispatch['createdAt'],
                     'completed_at':result['completedAt'],'host_logged_bridge_turnaround_s':wall,
                     'actual_JPEG_reads':read(folder/'image-tool-evidence.json')['inspected_frames'],
                     'raw_cli_record_count':len(raw['records']),
                     'raw_cli_last_record':raw['records'][-1] if raw['records'] else None,
                     'raw_usage_file_sha256':sha(folder/'usage.raw.json')})
    observations = draft['observations']
    seams = []
    for second in (12,24,30):
        left, right = observations[second-1], observations[second]
        seams.append({'target_time_s':second,'left_label':left['label'],'right_label':right['label'],
                      'exact_string_transition':left['label']!=right['label'],
                      'computational_role':'new12imagechunk seam' if second in (12,24) else 'historical30score-window grid edge'})
    value = {'created_at':datetime.now(timezone.utc).isoformat(),'code_sha256':sha(Path(__file__)),
             'source_sha256':draft['source']['video_sha256'],'native_draft_sha256':sha(ROOT/'contextual-label-draft.json'),
             'rows':rows,'sum_host_logged_bridge_turnaround_s':sum(r['host_logged_bridge_turnaround_s'] for r in rows),
             'turnaround_scope':'Same-PC logged createdAt->completedAt, includes bridge delivery, image/text tool reads and provider turnaround; not isolated model latency, serviceE2E or an equal-clock cross-model benchmark. Wall clock may adjust; no clock synchronization claim.',
             'total_unique_sampled_images':35,'total_actual_image_reads':sum(r['actual_JPEG_reads'] for r in rows),
             'bridge_label_requests':len(rows),'provider_actual_calls':None,'provider_actual_usage':None,'billed_cost':None,
             'usage_scope':'Original CLI fields retained; semantics unestablished, no summation/deltas/billing/cached-input normalization. Three bridge requests is not three provider internal calls.',
             'seam_diagnostics':seams,'new_exact_string_segment_count':len(draft['segments']),
             'semantic_quality':None,'human_reviewed':False,
             'interpretation':'Exact-string changes at computational seams do not establish true/false events or quality. No old labels or data were rewritten;1fps clips do not expose every source frame.',
             'new_API_calls_for_measurement':0,'new_worker_jobs':0}
    dump(ROOT/'measurement-scope.json',value)
    print({'bridge_requests':len(rows),'images':value['total_actual_image_reads'],
           'host_logged_turnaround_sum_s':value['sum_host_logged_bridge_turnaround_s'],
           'seams':seams,'segments':value['new_exact_string_segment_count']})


if __name__ == '__main__':
    main()
