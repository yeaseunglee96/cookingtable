"""Move manual-labeling history between PCs without replacing existing records."""
import argparse
import json
from pathlib import Path
import server

DEFAULT = server.ROOT / 'checkpoints' / 'latest.json'


def export_checkpoint(path=DEFAULT):
    raw = server.sql("""SELECT json_build_object(
        'format_version',1,
        'collection_id','cooking1080_20261014',
        'videos',(SELECT coalesce(json_agg(t),'[]'::json) FROM
            (SELECT * FROM manual_labeling.video ORDER BY id) t),
        'annotation_revisions',(SELECT coalesce(json_agg(t),'[]'::json) FROM
            (SELECT * FROM manual_labeling.annotation_revision ORDER BY video_id,revision) t));""")
    data = json.loads(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temporary.replace(path)
    return data


def restore_checkpoint(path=DEFAULT):
    data = json.loads(path.read_text(encoding='utf8'))
    if data.get('format_version') != 1 or data.get('collection_id') != server.MANIFEST['collection_id']:
        raise ValueError('Checkpoint collection/version differs from the player.')
    payload = server.literal(json.dumps(data, ensure_ascii=False))
    # Import the entire revision history atomically. A shared revision number with
    # different content is a fork, not an invitation to overwrite either PC.
    server.sql(f"""BEGIN;
SELECT pg_advisory_xact_lock(hashtextextended('manual_labeling:checkpoint',0));
CREATE TEMP TABLE incoming_video ON COMMIT DROP AS
SELECT * FROM jsonb_populate_recordset(NULL::manual_labeling.video,({payload}::jsonb)->'videos');
CREATE TEMP TABLE incoming_revision ON COMMIT DROP AS
SELECT * FROM jsonb_populate_recordset(NULL::manual_labeling.annotation_revision,({payload}::jsonb)->'annotation_revisions');
INSERT INTO manual_labeling.video SELECT * FROM incoming_video ON CONFLICT(id) DO NOTHING;
INSERT INTO manual_labeling.annotation_revision SELECT * FROM incoming_revision
ON CONFLICT(video_id,revision) DO NOTHING;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM incoming_video i JOIN manual_labeling.video v USING(id)
 WHERE (v.sha256,v.duration_s,v.metadata) IS DISTINCT FROM (i.sha256,i.duration_s,i.metadata)) THEN
 RAISE EXCEPTION 'Checkpoint video differs from an existing record'; END IF;
 IF EXISTS(SELECT 1 FROM incoming_revision i JOIN manual_labeling.annotation_revision r USING(video_id,revision)
 WHERE (r.author,r.completed,r.segments,r.saved_at) IS DISTINCT FROM (i.author,i.completed,i.segments,i.saved_at)) THEN
 RAISE EXCEPTION 'Checkpoint revision conflicts with local history'; END IF;
END $$;
COMMIT;""")
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['export', 'restore'])
    parser.add_argument('--file', type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        server.initialize()
        data = export_checkpoint(args.file) if args.action == 'export' else restore_checkpoint(args.file)
        print(f"Checkpoint {args.action}: {len(data['videos'])} videos, {len(data['annotation_revisions'])} revisions.")
    except Exception as error:
        print(f'Checkpoint failed: {error}. Existing history was not replaced.')
        raise SystemExit(1)
