"""Register LFS originals and atomically collect human JSON submissions."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
REGISTRY = ROOT / 'video-registry.json'


def digest(file):
    h = hashlib.sha256()
    with file.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_registry():
    data = json.loads(REGISTRY.read_text(encoding='utf8'))
    if data.get('format_version') != 1:
        raise ValueError('Unsupported video registry')
    rows = data['videos']
    if len({v['sha256'] for v in rows}) != len(rows) or len({v['id'] for v in rows}) != len(rows):
        raise ValueError('Duplicate registry video')
    return data


def original(video):
    file = (REPO / video['lfs_path']).resolve()
    if not file.is_relative_to(REPO) or not file.is_file():
        raise ValueError('Missing original: ' + video['lfs_path'])
    return file


def verify_original(video):
    file = original(video)
    if file.stat().st_size != video['file_size'] or digest(file) != video['sha256']:
        raise ValueError('Original bytes differ or still contain an LFS pointer: ' + video['lfs_path'])
    # The Git index must contain the LFS pointer for these exact bytes, not a
    # large ordinary Git blob. Staging does not publish the original remotely.
    pointer = subprocess.run(['git', 'show', ':' + video['lfs_path']], cwd=REPO,
                             capture_output=True, encoding='utf8', errors='replace', check=True).stdout
    expected = f"oid sha256:{video['sha256']}"
    if not pointer.startswith('version https://git-lfs.github.com/spec/v1\n') or expected not in pointer.splitlines() or f"size {video['file_size']}" not in pointer.splitlines():
        raise ValueError('Git index is not the matching LFS pointer. Run git add for: ' + video['lfs_path'])


def number(value, name, low=0):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= low:
        raise ValueError('Invalid ' + name)
    return value


def validate_document(data, registry):
    if type(data) is not dict:
        raise ValueError('Invalid JSON document')
    if data.get('tool') not in ('robotable-personal-labeling', 'robotable-labeling-desktop') or data.get('schema_version') != 1:
        raise ValueError('Use JSON exported by the personal labeling tool')
    provenance = data.get('provenance', {})
    desktop = data.get('tool') == 'robotable-labeling-desktop'
    if desktop:
        if provenance.get('annotator_type') not in ('human', 'human_reviewed_ai') or provenance.get('human_reviewed') is not True:
            raise ValueError('Desktop submissions require explicit human review')
        if type(provenance.get('model_calls')) is not int or provenance['model_calls'] < 0:
            raise ValueError('Invalid model-call provenance')
        if provenance['annotator_type'] == 'human_reviewed_ai':
            if provenance.get('backend','gemini-api') == 'terminal':
                if not isinstance(provenance.get('model'),str) or not provenance['model'].strip():
                    raise ValueError('Terminal submissions require their declared model')
                if not provenance.get('ai_evidence'):
                    raise ValueError('Terminal submissions require imported observation evidence')
            elif provenance.get('backend','gemini-api') != 'gemini-api' or provenance.get('model') != 'gemini-3.8-flash' or provenance.get('thinking_level') != 'medium':
                raise ValueError('Unexpected AI model/setting')
    elif provenance.get('annotator_type') != 'human' or provenance.get('model_calls') != 0:
        raise ValueError('Expected human annotations without model calls')
    videos = data.get('videos')
    if type(videos) is not list or not 1 <= len(videos) <= 1000:
        raise ValueError('Invalid video list')
    by_hash = {v['sha256']: v for v in registry['videos']}
    result, seen = [], set()
    for item in videos:
        if type(item) is not dict:
            raise ValueError('Invalid video entry')
        ann = item.get('annotation')
        if type(ann) is not dict or type(ann.get('segments')) is not list or type(ann.get('completed')) is not bool:
            raise ValueError('Invalid annotation')
        segments = ann['segments']
        # Backup JSON may include untouched videos. They are not submissions.
        if not segments and not ann['completed']:
            continue
        sha = item.get('sha256')
        if not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}', sha) or sha not in by_hash:
            raise ValueError('Unregistered/missing SHA256. Register the original first: ' + str(item.get('filename')))
        v = by_hash[sha]
        if sha in seen:
            raise ValueError('Same video appears twice in one submission')
        seen.add(sha)
        if item.get('registered_video_id') not in (None, v['id']):
            raise ValueError('Registered video ID differs from SHA256')
        if item.get('file_size') != v['file_size'] or item.get('width') != v['width'] or item.get('height') != v['height']:
            raise ValueError('Video size/resolution differs from registry')
        if abs(number(item.get('duration_s'), 'duration') - v['duration_s']) > .05:
            raise ValueError('Video duration differs from registry')
        if abs(number(item.get('nominal_fps'), 'fps') - v['fps']) > .01:
            raise ValueError('FPS differs from registry')
        author = ann.get('author')
        if not isinstance(author, str) or not author.strip() or len(author) > 100:
            raise ValueError('Each labeled video requires an author (1–100 characters)')
        if not 1 <= len(segments) <= 2000:
            raise ValueError('Invalid segment count')
        cleaned, ids, previous = [], set(), 0
        for seg in segments:
            if type(seg) is not dict:
                raise ValueError('Invalid segment')
            if desktop and seg.get('reviewed') is not True:
                raise ValueError('Unreviewed AI/manual segment cannot be collected')
            sid = seg.get('id')
            if not isinstance(sid, str) or not 1 <= len(sid) <= 200 or sid in ids:
                raise ValueError('Invalid/duplicate segment ID')
            a, b = seg.get('start_s'), seg.get('end_s')
            if type(a) not in (int, float) or not math.isfinite(a) or a < 0:
                raise ValueError('Invalid start time')
            number(b, 'end time')
            if not a < b <= v['duration_s'] + .001 or a < previous - .00001:
                raise ValueError('Overlapping/out-of-range segments')
            # Description-v2 desktop exports only editable time/label fields.
            # Populate unused legacy DB columns without requiring them in JSON.
            normalized = dict(seg)
            if desktop:
                normalized.setdefault('notes', '')
                normalized.setdefault('uncertain', False)
            if any(type(normalized.get(k)) is not str or len(normalized[k]) > 2000 for k in ('label', 'notes')) or type(normalized.get('uncertain')) is not bool:
                raise ValueError('Invalid segment text/uncertainty')
            cleaned.append({k: normalized[k] for k in ('id', 'start_s', 'end_s', 'label', 'notes', 'uncertain')})
            cleaned[-1].update(start_s=float(a), end_s=float(b))
            ids.add(sid); previous = b
        payload = dict(video_id=v['id'], sha256=sha, author=author.strip(), completed=ann['completed'], segments=cleaned)
        if desktop: payload['provenance'] = provenance
        encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        result.append({**payload, 'submission_id': hashlib.sha256(encoded.encode('utf8')).hexdigest()})
    if not result:
        raise ValueError('No labeled videos to collect')
    return result


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def sql(query, database):
    if not re.fullmatch('[a-z][a-z0-9_]{0,62}', database):
        raise ValueError('Invalid database')
    command = ['docker', 'compose', '--project-directory', str(REPO / 'db'), '-f', str(REPO / 'db/compose.yaml'),
               'exec', '-T', 'db', 'psql', '-X', '-q', '-At', '-v', 'ON_ERROR_STOP=1', '-U', 'robotable', '-d', database]
    result = subprocess.run(command, input=query, encoding='utf8', capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'PostgreSQL is unavailable')
    return result.stdout.strip()


def ensure_database(database):
    if not re.fullmatch('[a-z][a-z0-9_]{0,62}', database):
        raise ValueError('Invalid database')
    if sql(f'SELECT 1 FROM pg_database WHERE datname={literal(database)};', 'postgres') != '1':
        try:
            sql(f'CREATE DATABASE "{database}" OWNER robotable;', 'postgres')
        except RuntimeError:
            if sql(f'SELECT 1 FROM pg_database WHERE datname={literal(database)};', 'postgres') != '1':
                raise


def collect(files, database, dry_run=False):
    registry = load_registry()
    submissions = {}
    for file in files:
        data = json.loads(file.read_text(encoding='utf8'))
        for entry in validate_document(data, registry):
            submissions[entry['submission_id']] = entry
    selected = {s['video_id'] for s in submissions.values()}
    videos = [v for v in registry['videos'] if v['id'] in selected]
    for video in videos:
        verify_original(video)
    if dry_run:
        return {'validated_submissions': len(submissions), 'videos': len(videos), 'database_written': False}
    ensure_database(database)
    sql((ROOT / 'collection-schema.sql').read_text(encoding='utf8'), database)
    payload = literal(json.dumps({'videos': videos, 'submissions': list(submissions.values())}, ensure_ascii=False))
    # All submitted files were validated first; originals and submissions then
    # enter one transaction. Existing personal/manual revisions are never touched.
    query = f"""BEGIN;
SELECT pg_advisory_xact_lock(hashtextextended('team_labeling:collect',0));
CREATE TEMP TABLE incoming_video ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(({payload}::jsonb)->'videos') AS v(id text,sha256 text,lfs_path text,file_size bigint,duration_s double precision,width integer,height integer,fps double precision);
INSERT INTO team_labeling.video SELECT * FROM incoming_video ON CONFLICT(id) DO NOTHING;
DO $$ BEGIN IF EXISTS(SELECT 1 FROM incoming_video i JOIN team_labeling.video v USING(id) WHERE (v.sha256,v.lfs_path,v.file_size,v.duration_s,v.width,v.height,v.fps) IS DISTINCT FROM (i.sha256,i.lfs_path,i.file_size,i.duration_s,i.width,i.height,i.fps)) THEN RAISE EXCEPTION 'Existing registered video differs'; END IF; END $$;
WITH inserted AS (INSERT INTO team_labeling.submission(submission_id,video_id,sha256,author,completed,segments,provenance)
SELECT e.value->>'submission_id',e.value->>'video_id',e.value->>'sha256',e.value->>'author',(e.value->>'completed')::boolean,e.value->'segments',coalesce(e.value->'provenance','{{"annotator_type":"human","model_calls":0}}'::jsonb) FROM jsonb_array_elements(({payload}::jsonb)->'submissions') WITH ORDINALITY AS e(value,n) ORDER BY e.n
ON CONFLICT(submission_id) DO NOTHING RETURNING submission_id)
SELECT json_build_object('inserted',count(*),'validated_submissions',{len(submissions)},'duplicates',{len(submissions)}-count(*)) FROM inserted;
COMMIT;"""
    output = sql(query, database)
    return json.loads(next(line for line in output.splitlines() if line.startswith('{')))


def register(args):
    file = args.file.resolve()
    if not file.is_relative_to(REPO):
        raise ValueError('Copy the original inside docs/team_labeling/videos first')
    sha = digest(file)
    if args.metadata:
        exported = json.loads(args.metadata.read_text(encoding='utf8'))
        matches = [v for v in exported.get('videos', []) if v.get('sha256') == sha]
        if len(matches) != 1:
            raise ValueError('Metadata JSON must contain exactly one entry matching original SHA256')
        meta = matches[0]
        duration, width, height, fps = meta['duration_s'], meta['width'], meta['height'], meta['nominal_fps']
    else:
        duration, width, height, fps = args.duration, args.width, args.height, args.fps
    number(duration, 'duration'); number(fps, 'fps')
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0 or fps > 240:
        raise ValueError('Specify --metadata JSON or --duration/--width/--height/--fps')
    video = dict(id='sha256-' + sha, sha256=sha, lfs_path=file.relative_to(REPO).as_posix(), file_size=file.stat().st_size,
                 duration_s=duration, width=width, height=height, fps=fps)
    verify_original(video)
    data = load_registry()
    existing = next((v for v in data['videos'] if v['sha256'] == sha), None)
    if existing:
        verify_original(existing)
        return {'already_registered': existing['id']}
    data['videos'].append(video)
    temporary = REGISTRY.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temporary.replace(REGISTRY)
    return {'registered': video['id'], 'lfs_path': video['lfs_path']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    reg = commands.add_parser('register')
    reg.add_argument('--file', type=Path, required=True)
    reg.add_argument('--metadata', type=Path)
    reg.add_argument('--duration', type=float); reg.add_argument('--width', type=int); reg.add_argument('--height', type=int); reg.add_argument('--fps', type=float)
    imp = commands.add_parser('import')
    imp.add_argument('files', type=Path, nargs='+')
    imp.add_argument('--database', default=os.environ.get('ROBOTABLE_LABEL_DATABASE', 'robotable_research'))
    imp.add_argument('--dry-run', action='store_true')
    init = commands.add_parser('init-db')
    init.add_argument('--database', default=os.environ.get('ROBOTABLE_LABEL_DATABASE', 'robotable_research'))
    args = parser.parse_args()
    try:
        if args.command == 'register': result = register(args)
        elif args.command == 'init-db': ensure_database(args.database); sql((ROOT / 'collection-schema.sql').read_text(encoding='utf8'), args.database); result = {'initialized': args.database}
        else: result = collect(args.files, args.database, args.dry_run)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')
