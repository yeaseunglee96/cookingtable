
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Archive a mixed research DB and restore only a chosen experiment lineage.

No DELETE, trigger bypass or schema changes are applied to the source database.
The destination is new; its COPY data is filtered before foreign keys/triggers
are restored. Counts and complete row fingerprints must match the source scope.
"""
import argparse
import gzip
import json
import re
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

import handoff

REPO = handoff.REPO


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--target', default='robotable_research')
    parser.add_argument('--vocabulary', default='lfs480-transition-v1')
    parser.add_argument('--archive', type=Path, required=True)
    args = parser.parse_args()
    for name in (args.source, args.target):
        if not re.fullmatch('[a-z][a-z0-9_]{0,62}', name):
            raise ValueError('Invalid database name')
    if args.source == args.target:
        raise ValueError('Destination must differ from source')
    if handoff.sql('postgres', f'SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname={literal(args.target)});') == 't':
        raise ValueError('Destination already exists; existing data is never overwritten')
    archive = args.archive.resolve()
    if not archive.is_relative_to((REPO/'db/archive').resolve()):
        raise ValueError('Archive must be inside this repository db/archive directory')
    if (archive/'checkpoint.json').exists():
        raise ValueError('Archive already exists')
    previous = json.loads((REPO/'db/snapshots/checkpoint.json').read_text(encoding='utf8'))
    handoff.backup(args.source, archive)
    archived = json.loads((archive/'checkpoint.json').read_text(encoding='utf8'))
    # The live DB still contains paths from the original workspace, even when
    # this migration is invoked from its nested team repository.
    for key in ('original_workspace', 'original_repository'):
        archived[key] = previous[key]
    (archive/'checkpoint.json').write_text(json.dumps(archived, ensure_ascii=False, indent=2), encoding='utf8')

    def query(sql):
        return handoff.sql(args.source, 'SET search_path=recipe_pilot,public;\n'+sql)

    vocabulary = literal(args.vocabulary)
    runs = f'SELECT id FROM pipeline_run WHERE vocabulary_id={vocabulary}'
    observations = f'SELECT id FROM observation WHERE vocabulary_id={vocabulary}'
    sets = f'SELECT id FROM annotation_set WHERE vocabulary_id={vocabulary}'
    annotations = f'SELECT id FROM annotation WHERE vocabulary_id={vocabulary}'
    frames = f'SELECT sample_id FROM selected_sample WHERE run_id IN ({runs}) UNION SELECT sample_id FROM observation_sample WHERE observation_id IN ({observations})'
    scopes = {
        'vocabulary_version': ('id', f'id={vocabulary}'),
        'vocabulary_term': ('vocabulary_id', f'vocabulary_id={vocabulary}'),
        'vocabulary_alias': ('vocabulary_id', f'vocabulary_id={vocabulary}'),
        'vocabulary_track': ('vocabulary_id', f'vocabulary_id={vocabulary}'),
        'video': ('id', f'id IN (SELECT video_id FROM pipeline_run WHERE vocabulary_id={vocabulary})'),
        'pipeline_run': ('id', f'vocabulary_id={vocabulary}'),
        'frame_sample': ('id', f'id IN ({frames})'),
        'sample_roi': ('id', f'id IN (SELECT roi_id FROM observation_sample WHERE observation_id IN ({observations}))'),
        'scan_signal': ('run_id', f'run_id IN ({runs})'),
        'transition_candidate': ('run_id', f'run_id IN ({runs})'),
        'selected_sample': ('run_id', f'run_id IN ({runs})'),
        'model_response': ('run_id', f'run_id IN ({runs})'),
        'observation': ('id', f'vocabulary_id={vocabulary}'),
        'observation_sample': ('observation_id', f'observation_id IN ({observations})'),
        'annotation_set': ('id', f'vocabulary_id={vocabulary}'),
        'annotation_fact': ('set_id', f'set_id IN ({sets})'),
        'annotation': ('id', f'vocabulary_id={vocabulary}'),
        'annotation_evidence': ('annotation_id', f'annotation_id IN ({annotations})'),
    }
    # These tables are currently empty. Refuse to silently discard review,
    # recipe or training data when this migration is reused in the future.
    for table, count in archived['tables'].items():
        if table not in scopes and count:
            raise ValueError('Manual scope required for nonempty table: '+table)
    allowed = {}
    expected = {}
    uris = sorted({PureWindowsPath(previous[k]).as_uri() for k in ('original_repository', 'original_workspace')} | {REPO.as_uri()}, key=len, reverse=True)

    def fingerprint_sql(table, predicate):
        text = 'row_to_json(t)::text'
        for uri in uris:
            text = f'replace({text},{literal(uri)},\'$REPOSITORY$\')'
        return f"SELECT md5(COALESCE(string_agg(md5({text}),'' ORDER BY md5({text})),'')) FROM recipe_pilot.\"{table}\" t WHERE {predicate};"

    for table in archived['tables']:
        if table in scopes:
            column, predicate = scopes[table]
            allowed[table] = set(query(f'SELECT DISTINCT "{column}" FROM "{table}" WHERE {predicate};').splitlines())
        else:
            predicate = 'false'
        expected[table] = query(fingerprint_sql(table, predicate))
    destination = REPO/'db/snapshots'/(args.target+'.sql.gz')
    table = None
    columns = []
    counts = {}
    source_dump = archive/archived['snapshot_file']
    with gzip.open(source_dump, 'rt', encoding='utf8', newline='') as src, gzip.open(destination, 'wt', encoding='utf8', newline='', compresslevel=6) as dst:
        for line in src:
            match = re.match(r'COPY recipe_pilot\."?([a-z_]+)"? \((.*?)\) FROM stdin;', line)
            if match:
                table = match.group(1)
                columns = [c.strip().strip('"') for c in match.group(2).split(',')]
                counts[table] = 0
                dst.write(line)
            elif table and line.rstrip('\r\n') == r'\.':
                dst.write(line)
                table = None
            elif table:
                if table in scopes:
                    column = scopes[table][0]
                    key = line.rstrip('\r\n').split('\t')[columns.index(column)]
                    if key in allowed[table]:
                        dst.write(line)
                        counts[table] += 1
            else:
                dst.write(line)
    if counts.get('video') != 10 or counts.get('vocabulary_version') != 1:
        raise ValueError('Unexpected retained video/vocabulary count')
    checkpoint = dict(archived, database=args.target, snapshot_file=destination.name,
                      sha256=handoff.sha(destination), tables=counts,
                      retained_vocabulary=args.vocabulary,
                      archived_checkpoint=str((archive/'checkpoint.json').relative_to(REPO)).replace('\\','/'))
    (REPO/'db/snapshots/checkpoint.json').write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding='utf8')
    handoff.restore(args.target)
    fingerprints = {}
    for table in counts:
        digest = handoff.sql(args.target, fingerprint_sql(table, 'true'))
        fingerprints[table] = digest
        if digest != expected[table]:
            raise ValueError('Retained row content differs: '+table)
    report = dict(at_utc=datetime.now(timezone.utc).isoformat(), status='passed',
                  source_database=args.source, target_database=args.target,
                  retained_vocabulary=args.vocabulary, source_untouched=True,
                  source_tables=archived['tables'], retained_tables=counts,
                  removed_tables={t:archived['tables'][t]-counts[t] for t in counts},
                  retained_row_fingerprints=fingerprints,
                  archived_checkpoint=checkpoint['archived_checkpoint'])
    (REPO/'research/database_cleanup_verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(status='passed', database=args.target, videos=counts['video'], frames=counts['frame_sample'], sets=counts['annotation_set']), ensure_ascii=False))


if __name__ == '__main__':
    main()
