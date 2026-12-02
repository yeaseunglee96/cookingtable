
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Restore into a new DB and verify full row content and inference-free resume.

Asset hashes are checked separately by handoff.py check-db. This verification
reuses the same local files and does not hash those files a second time.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

import handoff


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', default='robotable_checkpoint_verify')
    args = parser.parse_args()
    handoff.restore(args.database, verify_assets=False)
    checkpoint = json.loads((handoff.REPO/'db/snapshots/checkpoint.json').read_text(encoding='utf8'))
    migration = json.loads((handoff.REPO/'research/database_cleanup_verification.json').read_text(encoding='utf8'))
    uri = lambda value: PureWindowsPath(value).as_uri() if re.match(r'^[A-Za-z]:', value) else Path(value).as_uri()
    uris = sorted({uri(checkpoint[k]) for k in ('original_repository','original_workspace')} | {handoff.REPO.as_uri()}, key=len, reverse=True)

    def fingerprints():
        result = {}
        for table in checkpoint['tables']:
            normalized = 'row_to_json(t)::text'
            for value in uris:
                normalized = "replace("+normalized+",'"+value.replace("'","''")+"','$REPOSITORY$')"
            result[table] = handoff.sql(args.database, f"SELECT md5(COALESCE(string_agg(md5({normalized}),'' ORDER BY md5({normalized})),'')) FROM recipe_pilot.\"{table}\" t;")
        return result

    before = fingerprints()
    if before != migration['retained_row_fingerprints']:
        raise ValueError('Fresh restore full row content differs from retained source rows')
    invalid = int(handoff.sql(args.database, "SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='recipe_pilot' AND c.contype IN ('f','c') AND NOT c.convalidated;"))
    disabled = int(handoff.sql(args.database, "SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='recipe_pilot' AND t.tgenabled<>'O';"))
    if invalid or disabled:
        raise ValueError('Restored constraints/triggers are not fully active')
    os.environ['ROBOTABLE_DB'] = args.database
    import label_lfs_transitions as pipeline
    core = pipeline.core
    calls = []

    def forbid_inference(*args, **kwargs):
        calls.append(True)
        raise RuntimeError('Cached resume unexpectedly requested new inference')

    core.model_call = forbid_inference
    video = next(v for v in core.inventory() if v['video_id']=='U84grB8u_-k')
    pipeline.dense_video(video)
    if calls or handoff.counts(args.database)!=checkpoint['tables'] or fingerprints()!=before:
        raise ValueError('Cached resume changed restored data or requested inference')
    subprocess.run([sys.executable,str(handoff.REPO/'tools/dataset/audit_lfs_transitions.py'),'--final','--offline','--report',str(handoff.REPO/'research/checkpoint_offline_audit.json')],check=True,env=os.environ)
    report = dict(at_utc=datetime.now(timezone.utc).isoformat(),status='passed',
                  database=args.database,active_database=checkpoint['database'],tables_verified=29,
                  all_retained_source_row_fingerprints_match=True,
                  all_foreign_keys_and_checks_validated=True,all_triggers_enabled=True,
                  cached_resume_video=video['video_id'],new_model_calls=0,
                  db_counts_and_row_content_unchanged_after_resume=True,
                  final_offline_audit='passed',asset_hashes_verified_separately=True)
    (handoff.REPO/'research/checkpoint_restore_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    # This database was created above, with a validated SQL identifier and an
    # existence guard. Keep it on failure for diagnosis; remove only on success.
    handoff.sql('postgres','DROP DATABASE "'+args.database+'";')
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
