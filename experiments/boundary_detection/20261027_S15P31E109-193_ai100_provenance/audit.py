"""Audit manifest-selected historical AI drafts without inference or artifact edits."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def audit(dataset, human_protocol):
    started = time.perf_counter()
    evidence = {}

    def read(p):
        raw = p.read_bytes()
        evidence[p.relative_to(dataset.parent.parent).as_posix()] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw.decode('utf-8-sig'))

    manifest = read(dataset / 'manifest.json')
    human = load(human_protocol)
    exposed = {r['oid'].removeprefix('sha256:') for r in human['manifest_rows']}
    rows, phase_count, model_count, backend_count = [], Counter(), Counter(), Counter()
    all_conversations, phase_rows = set(), []
    raw_status = Counter()
    for clip in manifest['clips']:
        root = dataset / Path(clip['project']).parent
        project = read(root / 'project.ai.json')
        receipts = read(root / 'provider-receipts.json')
        windows = {}
        for receipt in receipts:
            window, phase = str(receipt['window']), receipt['phase']
            p = root / 'evidence' / window / (phase + '.json')
            d = read(p)
            conversation = d.get('conversation_id')
            backend = d.get('backend') or ('agy-conversation-receipt' if conversation else 'unknown')
            model = d.get('actual_model') or 'unknown'
            item = {'window': window, 'phase': phase, 'conversation_id': conversation,
                    'backend': backend, 'actual_model': model,
                    'duration_seconds': d.get('duration_seconds'),
                    'usage_raw': d.get('usage'), 'receipt_sha256': evidence[p.relative_to(dataset.parent.parent).as_posix()]}
            raw_name = d.get('raw_receipt_name') or (phase + '.agy.json' if conversation else None)
            assert not raw_name or Path(raw_name).name == raw_name, 'Raw receipt must stay within this window'
            raw_path = p.parent / raw_name if raw_name else None
            if raw_path and raw_path.exists():
                original = read(raw_path)
                item['raw_receipt_sha256'] = evidence[raw_path.relative_to(dataset.parent.parent).as_posix()]
                if backend == 'gemini-api':
                    body = original.get('body') or {}
                    verified = (original.get('http_status') == 200 and body.get('modelVersion') == model
                                and body.get('usageMetadata') == d.get('usage')
                                and bool(body.get('candidates'))
                                and all(c.get('finishReason') == 'STOP' for c in body['candidates']))
                    item['raw_provider_metadata_matches'] = verified
                    raw_status['api_metadata_match' if verified else 'api_metadata_mismatch'] += 1
                elif conversation:
                    verified = original.get('conversation_id') == conversation and original.get('status') == 'SUCCESS'
                    item['raw_provider_metadata_matches'] = verified
                    raw_status['agy_conversation_match' if verified else 'agy_conversation_mismatch'] += 1
            else:
                raw_status['raw_receipt_missing'] += 1
                item['raw_provider_metadata_matches'] = None
            windows.setdefault(window, []).append(item)
            phase_rows.append(item)
            phase_count[phase] += 1
            model_count[model] += 1
            backend_count[backend] += 1
            if conversation:
                all_conversations.add(conversation)
        convs = [x['conversation_id'] for w in windows.values() for x in w if x['conversation_id']]
        window_rows = []
        for window, phases in sorted(windows.items()):
            frame_path = root / 'evidence' / window / 'frame-evidence.json'
            frames = read(frame_path)
            f = frames.get('frames', [])
            window_rows.append({'window': window, 'phases': phases,
                                'sampling_fps': frames.get('sampling_fps'), 'frame_count': len(f),
                                'timestamp_fields': sorted({k for row in f for k in row if 'time' in k or 'pts' in k}),
                                'original_pts_recorded': any('pts' in k for row in f for k in row),
                                'distinct_conversations': len({x['conversation_id'] for x in phases if x['conversation_id']})})
        segments = project.get('segments', [])
        grid_edges = [s['start_s'] for s in segments[1:] if s.get('start_s', 0) > 0 and abs(s['start_s'] / 30 - round(s['start_s'] / 30)) < 1e-8]
        rows.append({'clip_sha256': clip['clip_sha256'], 'original_sha256': clip['original_sha256'],
                     'duration_s': clip['duration_s'], 'human_reviewed': clip['human_reviewed'],
                     'human16_exposure_match': clip['clip_sha256'] in exposed or clip['original_sha256'] in exposed,
                     'window_count': len(windows), 'phase_count': sum(map(len, windows.values())),
                     'distinct_conversations': len(set(convs)),
                     'each_agy_phase_has_distinct_conversation': bool(convs) and len(set(convs)) == len(convs),
                     'segment_count': len(segments), 'internal_30s_grid_edges': grid_edges,
                     'windows': window_rows,
                     'all_project_segments_unreviewed': all(s.get('reviewed') is False for s in segments),
                     'label_projection': bool(clip.get('label_projection') or project.get('label_projection'))})
    # Hash every consumed file again: analysis must not change its historical inputs.
    unchanged = all(hashlib.sha256((dataset.parent.parent / name).read_bytes()).hexdigest() == digest for name, digest in evidence.items())
    assert unchanged
    return {'schema_version': 'robotable.ai100-provenance-audit.v1',
            'created_at': datetime.now(timezone.utc).isoformat(), 'task_key': 'S15P31E109-193',
            'scope': 'Manifest-selected AI100/129 historical draft provenance; no inference, relabeling, human review or quality scoring.',
            'manifest_sha256': hashlib.sha256((dataset / 'manifest.json').read_bytes()).hexdigest(),
            'human_exposure_protocol_sha256': hashlib.sha256(human_protocol.read_bytes()).hexdigest(),
            'summary': {'clips': len(rows), 'originals': len({x['original_sha256'] for x in rows}),
                        'windows': sum(x['window_count'] for x in rows), 'phases': dict(phase_count),
                        'actual_models': dict(model_count), 'backends': dict(backend_count),
                        'distinct_agy_conversations': len(all_conversations),
                        'raw_receipt_validation': dict(raw_status),
                        'clips_with_each_agy_phase_distinct_conversation': sum(x['each_agy_phase_has_distinct_conversation'] for x in rows),
                        'human16_exposure_matches': sum(x['human16_exposure_match'] for x in rows),
                        'clips_with_internal_30s_grid_edges': sum(bool(x['internal_30s_grid_edges']) for x in rows),
                        'internal_30s_grid_edges': sum(len(x['internal_30s_grid_edges']) for x in rows),
                        'windows_with_original_pts': sum(w['original_pts_recorded'] for x in rows for w in x['windows']),
                        'all_unreviewed': all(not x['human_reviewed'] and x['all_project_segments_unreviewed'] for x in rows)},
            'interpretation': ['1fps is sampling, not proof of stateless per-frame annotation: historical windows contain multiple chronological frames.',
                               'Distinct conversation IDs show phase/conversation discontinuity; prior proposal text can still provide explicit within-window context.',
                               'Original PTS absence in packaged frame evidence is not proof of extraction timestamp error.',
                               '30-second grid edges are computational candidates, not established false positives. Existing boundary masks must remain applied.',
                               'No quality improvement delta may be inferred against contextual107: source cohorts differ unless an exact source match is established.',
                               'Raw usage preserved per phase; cumulative/cache semantics and billing not normalized or summed.'],
            'cost': {'new_direct_api_calls': 0, 'new_agy_requests': 0, 'new_model_processes': 0, 'currency_amount': None},
            'measurement': {'wall_seconds': time.perf_counter() - started, 'scope': 'JSON read/hash/aggregate audit only'},
            'historical_inputs_unchanged': unchanged, 'evidence_sha256': evidence, 'clips': rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--human-protocol', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    result = audit(a.dataset.resolve(), a.human_protocol.resolve())
    result['code_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(result['summary']))


if __name__ == '__main__':
    main()
