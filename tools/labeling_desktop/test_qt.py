"""Isolated Qt widget tests; no live desktop input and no model calls."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
os.environ['LOCALAPPDATA']=str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tmp/desktop-qt-test-data')
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QPoint,QSettings
from app import Studio,BoundaryComparison
from core import Document,segment

QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,str(Path(__file__).resolve().parents[2]/'tmp/desktop-qt-test-settings'))
app=QApplication([]);window=Studio();window.resize(1460,940)
window.doc=Document(20,30,'f'*64);window.doc.segments=[segment(0,10,'볶기'),segment(10,20,'담기')]
window.doc.ai_segments=[segment(0,9,'볶기'),segment(9,20,'담기')]
window.doc.samples={'0':dict(label='볶기',description='그릇에서 넣은 고형물을 팬 안에서 주걱으로 섞는 모습이 보인다.')}
window.doc.author='widget-test';window.author.setText('widget-test');window.project=None
window.timeline.set_document(window.doc,[]);window.show();app.processEvents();window.refresh();window.fit_timeline();app.processEvents()
window.timeline.selected.emit(0);x=round(window.timeline.x(10))
QTest.mousePress(window.timeline,Qt.MouseButton.LeftButton,pos=QPoint(x,171))
QTest.mouseMove(window.timeline,QPoint(round(window.timeline.x(12)),171));QTest.mouseRelease(window.timeline,Qt.MouseButton.LeftButton,pos=QPoint(round(window.timeline.x(12)),171));app.processEvents()
assert abs(window.doc.segments[0]['end_s']-12)<.1
assert abs(window.doc.segments[1]['start_s']-12)<.1
window.undo();assert window.doc.segments[0]['end_s']==10
window.redo();assert abs(window.doc.segments[0]['end_s']-12)<.1
window.select(0);window.start_spin.setValue(0);window.end_spin.setValue(11);window.label.setText('볶기 수정');assert window.apply_editor()
assert window.doc.segments[0]['label']=='볶기 수정';assert window.doc.segments[1]['start_s']==11
window.review();assert window.doc.segments[0]['reviewed'];assert window.selected==1
assert not window.doc.segments[1]['reviewed']
window.review();assert all(s['reviewed'] for s in window.doc.segments) and window.doc.completed
assert window.doc.submission({})['provenance']['human_reviewed']
assert not hasattr(window,'notes') and not hasattr(window,'uncertain')
window.select(0);assert window.description.isReadOnly() and '고형물' in window.description.toPlainText()
window.grab().save(str(Path(__file__).resolve().parents[2]/'tmp/labeling-studio-layout.png'))
window.doc=Document(.1,30,'f'*64)
window.doc.segments=[segment(i/30,(i+1)/30,'동작') for i in range(3)]
window.timeline.set_document(window.doc,[]);window.selected=0;window.refresh()
for _ in range(3):window.review()
assert all(s['reviewed'] for s in window.doc.segments)
assert window.doc.segments[0]['end_s']==1/30
window.doc=None;window.close();app.processEvents()
print('PASS: Qt editing, complete review and submission, sub-millisecond boundary preservation, description-only inspector, layout render')

# Opening a video must restore legacy AI work and then save beside that video.
import json
import tempfile
from unittest.mock import patch
import app as app_module
from core import atomic_json, hash_file
import cv2
import numpy as np
with tempfile.TemporaryDirectory() as directory:
    root=Path(directory);video=root/'original.mp4';legacy=root/'legacy'
    encoder=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),2,(64,48))
    for _ in range(4):encoder.write(np.zeros((48,64,3),np.uint8))
    encoder.release();sha=hash_file(video)
    cached=Document(2,2,sha);cached.samples={str(i):dict(label='stir',description='cached observation') for i in range(2)};cached.apply_ai()
    old=legacy/'projects'/(sha+'.json');atomic_json(old,cached.to_dict());before=old.read_bytes()
    with patch.object(app_module,'APPDIR',legacy):
        restored=Studio();restored.file=video;restored.opened(dict(sha256=sha,duration_s=2,nominal_fps=2,width=64,height=48,filename=video.name),[])
        assert restored.project==video.with_suffix('.project.json')
        assert restored.journal.path==video.with_suffix('.audit.jsonl')
        assert restored.doc.samples==cached.samples and len(restored.doc.ai_segments)==1
        restored.doc.segments[0]['notes']='portable edit';restored.save()
        assert json.loads(restored.project.read_text(encoding='utf-8'))['segments'][0]['notes']=='portable edit'
        assert old.read_bytes()==before and video.with_suffix('.ai-draft.csv').is_file()
        from PySide6.QtCore import QUrl
        restored.doc=None;restored.player.stop();restored.player.setSource(QUrl());restored.close();app.processEvents()
print('PASS: native open restores legacy AI cache; project, draft and audit save beside video; legacy state preserved')

# Comparison is read-only, and its explicit export stays beside the video.
from audit import Journal
from policy import POLICY_VERSION
import copy
with tempfile.TemporaryDirectory() as directory:
    root=Path(directory);studio=Studio();studio.file=root/'original.mp4'
    studio.doc=Document(10,30,'a'*64);studio.doc.segments=[segment(0,4,'Cooking',True),segment(4,10,'Adding rice',True)]
    studio.doc.author='widget-test';studio.doc.completed=True;studio.journal=Journal(root,studio.doc.sha)
    reference=root/'labels_other.csv';reference.write_text('start_s,end_s,label\n0,4.2,Cooking\n4.2,10,Adding rice\n',encoding='utf8')
    before=copy.deepcopy(studio.doc.to_dict());source=reference.read_bytes()
    dialog=BoundaryComparison(studio,reference,[segment(0,4.2,'Cooking'),segment(4.2,10,'Adding rice')],None,'user_confirmed_csv')
    dialog.show();app.processEvents();assert len(dialog.result['matches'])==1
    dialog.tolerance.setValue(.1);assert len(dialog.result['matches'])==0
    dialog.grab().save(str(Path(__file__).resolve().parents[2]/'tmp/labeling-boundary-comparison.png'))
    dialog.save_report();report=json.loads(next(root.glob('original.boundary-comparison.*.json')).read_text(encoding='utf8'))
    assert report['criteria_version']==POLICY_VERSION and report['status']=='comparison_only_not_consensus'
    assert report['current_segments']==before['segments'] and report['tolerance_s']==.1
    assert studio.doc.to_dict()==before and reference.read_bytes()==source
    assert not (root/'labels.csv').exists()
    studio.doc=None;studio.close();app.processEvents()
print('PASS: read-only comparison, tolerance updates, portable report with snapshots; no consensus or review changes')

# File-based terminal responses populate only the AI draft until explicit apply.
from test_sampling_terminal import SamplingTerminal
from terminal import prepare_import
from PySide6.QtWidgets import QMessageBox,QDialog
with tempfile.TemporaryDirectory() as directory,patch('urllib.request.urlopen',side_effect=AssertionError('Unexpected API call')):
    root=Path(directory);helper=SamplingTerminal();video,doc,record,request=helper.fixture(root)
    doc.segments=[segment(0,2,'Original human label',True)];doc.annotation_source=dict(annotator_type='human');doc.completed=True
    studio=Studio();studio.doc=doc;studio.file=video;studio.project=video.with_suffix('.project.json');studio.journal=Journal(root,doc.sha)
    studio.author.setText('widget-test');studio.timeline.set_document(doc,[]);studio.refresh()
    assert not studio.terminal_model.isEditable() and not studio.terminal_thinking.isEditable()
    studio.select_terminal_model('gpt-6-luna',None)
    assert studio.terminal_provider.currentText()=='Codex' and studio.terminal_thinking.findData('ultra')<0
    studio.select_terminal_model('gpt-6.1-sol','ultra');assert studio.selected_config()['thinking']=='ultra'
    studio.select_terminal_model('claude:opus','high');assert studio.terminal_provider.currentText()=='Claude'
    assert studio.selected_config()['model']=='claude:opus' and studio.selected_config()['thinking']=='high'
    studio.terminal_provider.setCurrentText('Codex');assert studio.terminal_model.currentData()=='codex:auto'
    studio.select_terminal_model('test-terminal',None)
    studio.lock_analysis_controls(True);assert not studio.terminal_provider.isEnabled()
    studio.lock_analysis_controls(False)
    before=copy.deepcopy(doc.segments)
    with patch.object(QDialog,'exec',return_value=0):
        studio.terminal_export_ready(dict(record,reused_request=True,reused_frames=4,extracted_frames=0))
    assert len(doc.terminal_batches)==1 and doc.segments==before and doc.completed
    assert '4장 재사용 / 0장 새 추출' in studio.ai_status.text()
    response=root/'responses.jsonl';response.write_text('\n'.join(json.dumps(helper.response(request,j)) for j in request['jobs']),encoding='utf-8')
    result=prepare_import(video,doc.to_dict(),response)
    studio.pending_import_config=dict(rate=2,backend='terminal',model='test-terminal',thinking=None)
    studio.terminal_import_ready(result)
    assert doc.segments==before and doc.completed and doc.calls==0
    assert len(doc.samples)==4 and studio.apply_ai_button.isEnabled()
    assert studio.backend_combo.currentData()=='terminal' and studio.fps_options[studio.fps_slider.value()]==2
    with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):studio.apply_ai_draft()
    assert [s['end_s'] for s in doc.segments]==[.5,1,2]
    assert not any(s['reviewed'] for s in doc.segments) and not doc.completed
    assert doc.annotation_source['backend']=='terminal' and doc.annotation_source['model']=='test-terminal'
    saved=json.loads(studio.project.read_text(encoding='utf-8'));restored=Document(2,4,doc.sha);restored.restore(saved)
    assert len(restored.samples)==4 and restored.sampling_fps==2 and restored.backend=='terminal'
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'personal_labeling'))
    from preprocessing import ingest
    assert ingest([studio.journal.path],dry_run=True)['database_written'] is False
    studio.resize(1460,1020);studio.show();app.processEvents()
    studio.grab().save(str(Path(__file__).resolve().parents[2]/'tmp/labeling-terminal-roundtrip.png'))
    studio.doc=None;studio.close();app.processEvents()
print('PASS: terminal UI round trip, explicit AI apply, fractional intervals, unchanged human review before apply, portable context and valid audit; zero API calls')

# Human chooses a subset of suggested stage groups; original evidence stays intact.
from app import StageGrouping
with tempfile.TemporaryDirectory() as directory:
    root=Path(directory);studio=Studio();studio.doc=Document(5,30,'a'*64)
    studio.doc.segments=[segment(i,i+1,label,True) for i,label in enumerate(['Frying onions','Stirring onions','Adding rice','Frying rice','Mixing rice'])]
    studio.doc.ai_segments=copy.deepcopy(studio.doc.segments);studio.doc.completed=True
    studio.author.setText('widget-test');studio.file=root/'video.mp4';studio.project=root/'video.project.json';studio.journal=Journal(root,studio.doc.sha)
    studio.timeline.set_document(studio.doc,[]);studio.refresh();before=copy.deepcopy(studio.doc.segments)
    dialog=StageGrouping(studio);dialog.show();app.processEvents()
    assert len(dialog.proposals)==2 and '5개 → 3개' in dialog.summary.text()
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Unchecked)
    dialog.table.item(0,2).setText('Cooking onion mixture');app.processEvents()
    assert '5개 → 4개' in dialog.summary.text() and studio.doc.segments==before
    dialog.grab().save(str(Path(__file__).resolve().parents[2]/'tmp/labeling-stage-grouping.png'))
    dialog.apply_selected();assert len(studio.doc.segments)==4
    assert studio.doc.segments[0]['label']=='Cooking onion mixture' and not studio.doc.segments[0]['reviewed']
    assert studio.doc.segments[1:]==before[2:] and studio.doc.ai_segments==before
    saved=json.loads(studio.project.read_text(encoding='utf8'))
    assert saved['segments'][0]['grouping_provenance']['source_segments']==before[:2]
    studio.undo();assert studio.doc.segments==before and studio.doc.completed
    cancelled=StageGrouping(studio);cancelled.reject();assert studio.doc.segments==before
    studio.doc=None;studio.close();app.processEvents()
print('PASS: stage grouping preview, partial selection, name editing, event retention, portable originals, undo and cancel')
