
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Validate source timing, complete selected-frame coverage and DB provenance."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import label_lfs_transitions as pipeline
from lfs_1fps_luna import read, save, now, quota

core=pipeline.core


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--final',action='store_true');parser.add_argument('--offline',action='store_true',help='Verify locally without accessing Codex account quota');parser.add_argument('--report',type=Path,help='Write an isolated verification report instead of the active experiment report');args=parser.parse_args()
    videos=core.inventory();rows=[];problems=[]
    for video in videos:
        ident=video['video_id'];folder=core.OUT/ident;selection_path=folder/'selection.json'
        if not selection_path.exists():
            if args.final:problems.append(f'{ident}: screening incomplete')
            continue
        selection=read(selection_path);seconds=[s for lo,hi in selection['ranges_integer_seconds_end_exclusive'] for s in range(lo,hi)]
        if seconds!=sorted(set(seconds)) or any(s<0 or s>=video['count'] for s in seconds):problems.append(f'{ident}: invalid selected coverage')
        label_path=folder/('labels_corrected.json' if (folder/'latest_annotation_sets.json').exists() else 'labels.json')
        labels=read(label_path) if label_path.exists() else []
        complete=[l['second'] for l in labels]==seconds
        if args.final and not complete:problems.append(f'{ident}: dense coverage incomplete')
        receipts=[read(path) for path in folder.glob('**/attempt_*/receipt.json')]
        consumed={key:sum(r['usage'].get(key,0) for r in receipts) for key in ['input_tokens','cached_input_tokens','output_tokens']}
        latest=read(folder/'latest_annotation_sets.json') if (folder/'latest_annotation_sets.json').exists() else {}
        annotation_file=folder/('annotations_corrected.json' if latest else 'annotations.json')
        event_file=folder/('transition_events_corrected.json' if latest else 'transition_events.json')
        rows.append(dict(video_id=ident,source_seconds=video['duration'],source_frames=video['count'],
            selected_frames=len(seconds),dense_complete=complete,
            dense_db_frames=int(core.psql(f"SELECT count(*) FROM frame_sample WHERE video_id={core.sql_value('lfs-'+ident)} AND id LIKE {core.sql_value(core.PREFIX+':'+ident+':F%')};")),
            sparse_db_frames=int(core.psql(f"SELECT count(*) FROM frame_sample WHERE video_id={core.sql_value('lfs-'+ident)} AND id LIKE {core.sql_value(core.PREFIX+':'+ident+':S%')};")),
            candidate_windows=len(selection['ranges_integer_seconds_end_exclusive']),
            candidate_changes=len(selection['candidates']),
            annotation_intervals=len(read(annotation_file)) if annotation_file.exists() else 0,
            transition_events=len(read(event_file)) if event_file.exists() else 0,
            latest_interval_set=latest.get('interval_set_id',core.PREFIX+':'+ident+':transition-proposal'),
            latest_event_set=latest.get('event_set_id',core.PREFIX+':'+ident+':transition-events'),
            source_time_axis='video seconds; physical cooking time not calibrated',
            known_time_compressed_demo=ident=='U84grB8u_-k',
            cli_attempts=len(receipts),model_calls_with_usage=sum(bool(r['usage']) for r in receipts),**consumed))
        if args.final:
            if rows[-1]['dense_db_frames']!=len(seconds):problems.append(f'{ident}: DB dense frame count mismatch')
            if rows[-1]['sparse_db_frames']!=len(selection['scan_records']):problems.append(f'{ident}: DB sparse frame count mismatch')
            for artifact,setid in [(annotation_file,rows[-1]['latest_interval_set']),(event_file,rows[-1]['latest_event_set'])]:
                if not artifact.exists() or not core.exists('annotation_set',setid):
                    problems.append(f'{ident}: missing finalized {setid}')
                else:
                    observed_count=int(core.psql(f'SELECT count(*) FROM annotation WHERE set_id={core.sql_value(setid)};'))
                    if observed_count!=len(read(artifact)):problems.append(f'{ident}: annotation artifact/DB count mismatch')
            hasher=hashlib.sha256()
            with Path(video['path']).open('rb') as source:
                for block in iter(lambda:source.read(8*1024*1024),b''):hasher.update(block)
            if hasher.hexdigest()!=video['sha256']:problems.append(f'{ident}: source SHA256 mismatch')
    checks=read_db_checks()
    if args.final:
        for key in ['open_runs','open_sets','missing_annotation_evidence','missing_observation_sample','event_evidence_less_than_two','unreviewed_training_exports','machine_reference_sets']:
            if checks[key]:problems.append(f'DB check failed: {key}={checks[key]}')
        for key in ['legacy_videos','legacy_runs','legacy_sets','legacy_vocabularies','legacy_frames']:
            if checks[key]:problems.append(f'Legacy experiment data remains in active DB: {key}={checks[key]}')
        if len(rows)!=len(videos):problems.append('Not all ten videos accounted for')
    early=core.ROOT/'experiments/archive/reference_labels/lfs_cooking_only_20261012'
    early_receipts=[read(p) for p in early.glob('*/**/attempt_*/receipt.json')]
    totals={key:sum(row[key] for row in rows) for key in ['input_tokens','cached_input_tokens','output_tokens','selected_frames','transition_events','annotation_intervals','model_calls_with_usage']}
    preliminary={key:sum(r['usage'].get(key,0) for r in early_receipts) for key in ['input_tokens','cached_input_tokens','output_tokens']}
    summary=dict(at_utc=now(),status='complete' if args.final and not problems else 'in_progress',
        database=core.DB,prefix=core.PREFIX,rows=rows,totals=totals,source_frames=sum(v['count'] for v in videos),
        reduction_percent=round(100*(1-totals['selected_frames']/sum(v['count'] for v in videos)),2),
        preliminary_cooking_screen_usage=preliminary,total_task_usage={key:totals[key]+preliminary[key] for key in preliminary},
        db_checks=checks,problems=problems,human_ground_truth_produced=False,
        caveats=['10-second screening may miss brief transitions entirely between samples.',
                 'Model proposals require human review; model confidence is not measured accuracy.',
                 'Sparse sampling is retained in excluded waits; original source time is preserved.'])
    if args.final and not args.offline:summary['quota_after']=quota()
    save(args.report or core.OUT/('offline_audit.json' if args.offline else ('final_audit.json' if args.final else 'live_audit.json')),summary)
    if rows and not args.report:
        with (core.OUT/'video_results.csv').open('w',encoding='utf-8-sig',newline='') as target:
            writer=csv.DictWriter(target,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps(dict(status=summary['status'],completed_videos=sum(r['dense_complete'] for r in rows),
        selected_frames=totals['selected_frames'],transition_events=totals['transition_events'],problems=problems),ensure_ascii=False),flush=True)
    if args.final and problems:raise RuntimeError('Final validation failed')


def read_db_checks():
    prefix=core.sql_value(core.PREFIX+':%')
    sql=f'''SELECT json_build_object(
      'open_runs',(SELECT count(*) FROM pipeline_run WHERE id LIKE {prefix} AND NOT sealed),
      'open_sets',(SELECT count(*) FROM annotation_set WHERE id LIKE {prefix} AND NOT sealed),
      'missing_annotation_evidence',(SELECT count(*) FROM annotation a WHERE a.id LIKE {prefix} AND a.observation_status='observed' AND NOT EXISTS(SELECT 1 FROM annotation_evidence e WHERE e.annotation_id=a.id)),
      'missing_observation_sample',(SELECT count(*) FROM observation o WHERE o.id LIKE {prefix} AND NOT EXISTS(SELECT 1 FROM observation_sample os WHERE os.observation_id=o.id)),
      'event_evidence_less_than_two',(SELECT count(*) FROM annotation a WHERE a.id LIKE {prefix} AND a.track='event' AND (SELECT count(*) FROM annotation_evidence e WHERE e.annotation_id=a.id)<2),
      'machine_reference_sets',(SELECT count(*) FROM annotation_set WHERE id LIKE {prefix} AND kind IN ('independent_human','adjudicated_reference')),
      'unreviewed_training_exports',(SELECT count(*) FROM training_export WHERE id LIKE {prefix}),
      'legacy_videos',(SELECT count(*) FROM video WHERE id NOT LIKE 'lfs-%'),
      'legacy_runs',(SELECT count(*) FROM pipeline_run WHERE vocabulary_id<>{core.sql_value(core.VOCAB)}),
      'legacy_sets',(SELECT count(*) FROM annotation_set WHERE vocabulary_id<>{core.sql_value(core.VOCAB)}),
      'legacy_vocabularies',(SELECT count(*) FROM vocabulary_version WHERE id<>{core.sql_value(core.VOCAB)}),
      'legacy_frames',(SELECT count(*) FROM frame_sample WHERE id NOT LIKE {prefix}),
      'new_videos',(SELECT count(*) FROM video WHERE id LIKE 'lfs-%'));
    '''
    return json.loads(core.psql(sql))


if __name__=='__main__':main()
