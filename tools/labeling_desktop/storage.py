"""Portable labeling state and lossless migration beside the source video."""
import csv
import json
from pathlib import Path

from core import atomic_json, validate
from observations import collect


def paths(video):
    video = Path(video).resolve()
    return video.with_suffix('.project.json'), video.with_suffix('.audit.jsonl')


def _project(file, sha):
    data = json.loads(file.read_text(encoding='utf-8-sig'))
    if data.get('sha256') != sha:
        raise ValueError('저장 프로젝트의 영상 SHA256이 다릅니다: ' + str(file))
    validate(data['segments'], data['duration_s'])
    validate(data.get('ai_segments', []), data['duration_s'])
    return data


def _events(file, sha):
    if not file.is_file():
        return []
    rows = []
    for line in file.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get('sha256') != sha or not event.get('event_id'):
            raise ValueError('처리 이력의 영상 SHA256 또는 이벤트 ID가 다릅니다: ' + str(file))
        rows.append(event)
    return rows


def prepare(video, sha, legacy_root):
    """Prefer portable state; import old PC state without deleting either history."""
    project, audit = paths(video)
    legacy_root = Path(legacy_root)
    old_project = legacy_root / 'projects' / (sha + '.json')
    old_audit = legacy_root / 'audit' / (sha + '.jsonl')
    source = project if project.is_file() else old_project
    data = _project(source, sha) if source.is_file() else None
    existing = _events(audit, sha)
    incoming = _events(old_audit, sha)
    seen = {}
    merged = []
    for event in existing + incoming:
        identity = event['event_id']
        if identity in seen:
            if seen[identity] != event:
                raise ValueError('같은 이벤트 ID의 처리 이력이 충돌합니다: ' + identity)
        else:
            seen[identity] = event
            merged.append(event)
    # Validate all inputs before writing. Never replace existing video-side edits.
    if data is not None and not project.is_file():
        atomic_json(project, data)
    if merged and not audit.is_file():
        # Keep the original ledger byte-for-byte on the first migration.
        temporary = audit.with_suffix(audit.suffix + '.tmp')
        temporary.write_bytes(old_audit.read_bytes())
        temporary.replace(audit)
    elif len(merged) != len(existing):
        temporary = audit.with_suffix(audit.suffix + '.tmp')
        temporary.write_text(''.join(json.dumps(e, ensure_ascii=False, separators=(',', ':')) + '\n'
                                     for e in merged), encoding='utf-8')
        temporary.replace(audit)
    return project, audit


def save(project, data):
    """Keep full provenance plus a derived, explicitly unreviewed AI draft CSV."""
    project = Path(project)
    validate(data['segments'], data['duration_s'])
    validate(data.get('ai_segments', []), data['duration_s'])
    atomic_json(project, data)
    observations = project.with_name(project.name.removesuffix('.project.json') + '.observations.jsonl')
    temporary = observations.with_suffix(observations.suffix + '.tmp')
    temporary.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in collect(data)), encoding='utf-8')
    temporary.replace(observations)
    if 'ai_segments' in data:
        draft = project.with_name(project.name.removesuffix('.project.json') + '.ai-draft.csv')
        temporary = draft.with_suffix(draft.suffix + '.tmp')
        with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['start_s', 'end_s', 'label'])
            for row in data['ai_segments']:
                writer.writerow([f"{row['start_s']:.6f}", f"{row['end_s']:.6f}", row['label']])
        temporary.replace(draft)
