"""Migration, conflict handling, and portable unreviewed draft regression checks."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from core import Document, atomic_json, segment
from storage import paths, prepare, save
from core import MODEL, THINKING, PROMPT_VERSION
from observations import collect


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / 'videos' / 'original.mp4'
        self.video.parent.mkdir()
        self.video.write_bytes(b'untouched-video')
        self.legacy = self.root / 'legacy'
        self.sha = 'a' * 64
        self.doc = Document(2, 30, self.sha)
        self.doc.samples = {str(i): dict(label='stir', uncertain=False, reason='evidence', usage={'totalTokenCount': 10}) for i in range(2)}
        self.doc.apply_ai()
        self.old_project = self.legacy / 'projects' / (self.sha + '.json')
        self.old_audit = self.legacy / 'audit' / (self.sha + '.jsonl')
        atomic_json(self.old_project, self.doc.to_dict())
        self.event = dict(event_id='event-1', sha256=self.sha, event_type='call_finished', payload={'second': 0})
        self.old_audit.parent.mkdir()
        self.old_audit.write_text(json.dumps(self.event) + '\n', encoding='utf-8')

    def test_migration_keeps_legacy_cache_provenance_and_video(self):
        project, audit = prepare(self.video, self.sha, self.legacy)
        self.assertEqual(json.loads(project.read_text(encoding='utf-8')), self.doc.to_dict())
        self.assertEqual(audit.read_bytes(), self.old_audit.read_bytes())
        self.assertTrue(self.old_project.is_file())
        self.assertEqual(self.video.read_bytes(), b'untouched-video')
        restored = Document(2, 30, self.sha)
        restored.restore(json.loads(project.read_text(encoding='utf-8')))
        self.assertEqual(restored.samples, self.doc.samples)
        self.assertFalse(restored.completed)
        with self.assertRaises(ValueError):
            restored.export_csv(self.root / 'human.csv')

    def test_canonical_edits_win_and_repeated_migration_is_idempotent(self):
        project, audit = prepare(self.video, self.sha, self.legacy)
        self.doc.segments[0]['notes'] = 'new review note'
        save(project, self.doc.to_dict())
        before = audit.read_bytes()
        prepare(self.video, self.sha, self.legacy)
        self.assertEqual(json.loads(project.read_text(encoding='utf-8'))['segments'][0]['notes'], 'new review note')
        self.assertEqual(audit.read_bytes(), before)

    def test_audit_merges_new_legacy_events_once(self):
        _, audit = prepare(self.video, self.sha, self.legacy)
        new = dict(self.event, event_id='event-2')
        with self.old_audit.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(new) + '\n')
        prepare(self.video, self.sha, self.legacy)
        prepare(self.video, self.sha, self.legacy)
        self.assertEqual(len(audit.read_text(encoding='utf-8').splitlines()), 2)

    def test_wrong_project_hash_stops_before_writing(self):
        atomic_json(self.old_project, dict(self.doc.to_dict(), sha256='b' * 64))
        with self.assertRaises(ValueError):
            prepare(self.video, self.sha, self.legacy)
        self.assertFalse(paths(self.video)[0].exists())
        self.assertFalse(paths(self.video)[1].exists())

    def test_conflicting_audit_ids_preserve_both_files(self):
        project, audit = paths(self.video)
        audit.write_text(json.dumps(dict(self.event, payload={'second': 1})) + '\n', encoding='utf-8')
        before = audit.read_bytes()
        with self.assertRaises(ValueError):
            prepare(self.video, self.sha, self.legacy)
        self.assertEqual(audit.read_bytes(), before)
        self.assertFalse(project.exists())

    def test_two_videos_in_one_directory_get_separate_work_files(self):
        self.assertNotEqual(paths(self.video), paths(self.video.with_name('second.mp4')))

    def test_draft_csv_round_trip_preserves_ai_intervals_without_review(self):
        project, _ = prepare(self.video, self.sha, self.legacy)
        save(project, self.doc.to_dict())
        draft = self.video.with_suffix('.ai-draft.csv')
        with draft.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 1)
        self.assertEqual(float(rows[0]['end_s']), 2)
        self.assertEqual(rows[0]['label'], 'stir')
        self.assertFalse(json.loads(project.read_text(encoding='utf-8'))['segments'][0]['reviewed'])

    def test_corpus_keeps_complete_description_and_source_without_cache_duplicates(self):
        project,_=prepare(self.video,self.sha,self.legacy)
        description='잘게 썬 고형물을 팬으로 옮기는 모습과 도구의 위치. ' * 100
        sample=dict(label='고형물 넣기',description=description,run_id='run-1',call_id='call-1',response_event_id='event-1')
        self.doc.samples={'0':sample}
        self.doc.analysis_history=[dict(model=MODEL,thinking_level=THINKING,prompt_version=PROMPT_VERSION,samples={'0':sample})]
        save(project,self.doc.to_dict());save(project,self.doc.to_dict())
        corpus=self.video.with_suffix('.observations.jsonl')
        rows=[json.loads(line) for line in corpus.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['description'],description)
        self.assertEqual(rows[0]['video_sha256'],self.sha);self.assertEqual(rows[0]['second'],0)
        self.assertEqual(rows[0]['prompt_version'],PROMPT_VERSION);self.assertEqual(rows[0]['response_event_id'],'event-1')
        # Existing v1 short reasons remain readable, but are not rich descriptions.
        self.assertEqual(collect(dict(self.doc.to_dict(),analysis_history=[],samples={'0':dict(label='stir',reason='legacy')})),[])


if __name__ == '__main__':
    unittest.main()
