"""Robotable Labeling Studio: native Windows video review and rolling boundaries."""
import copy
import csv
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
import uuid

import cv2
from PySide6.QtCore import Qt, Signal, QThread, QTimer, QUrl, QSettings, QLockFile, QSize, QEventLoop, qVersion
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QShortcut, QKeySequence, QFontDatabase, QFont
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QSplitter, QListWidget, QListWidgetItem, QLineEdit,
    QDoubleSpinBox, QTextEdit, QProgressBar, QMessageBox, QScrollArea, QSlider,
    QDialog, QFormLayout, QDialogButtonBox, QComboBox, QStackedLayout,
    QTableWidget, QTableWidgetItem, QHeaderView)
from core import Document, hash_file, atomic_json, merge_samples, segment, validate, MODEL, THINKING
from ai import classify, read_key, make_prompt
from audit import Journal, fingerprint
from storage import prepare as prepare_storage, save as save_project
from observations import collect as collect_observations
from core import PROMPT_VERSION, OUTPUT_LANGUAGE, UNLABELED, EMPTY_LABELS
from policy import POLICY_VERSION, POLICY_TEXT, load_reference, compare_boundaries
from sampling import rates as sampling_rates, count as sampling_count, time_at, FrameReader
from terminal import export_request, prepare_import
from grouping import GROUPING_VERSION, propose as propose_groups
from model_catalog import catalog as terminal_catalog, preference_name

APPDIR = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'RobotableLabeling'
APPDIR.mkdir(parents=True, exist_ok=True)
REPO = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[2]
PALETTE = ['#426471', '#3d596a', '#3a6261', '#506278', '#4d6674', '#457567']


def timecode(t):
    return f'{int(t)//60:02}:{t%60:06.3f}'


class Probe(QThread):
    loaded = Signal(dict, list); failed = Signal(str)
    def __init__(self, file): super().__init__(); self.file = file
    def run(self):
        cap = cv2.VideoCapture(str(self.file))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS); frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            if not cap.isOpened() or fps <= 0 or frames <= 0: raise ValueError('영상이 없거나 지원하지 않는 형식입니다. LFS 원본 다운로드 여부도 확인하세요.')
            meta = dict(filename=self.file.name, file_size=self.file.stat().st_size, duration_s=frames/fps,
                        width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), nominal_fps=fps,
                        frame_count=round(frames),sha256=hash_file(self.file), registered_video_id=None)
            manifest = REPO / 'video/manifest.csv'
            if manifest.is_file():
                with manifest.open(encoding='utf-8-sig', newline='') as stream:
                    row = next((r for r in csv.DictReader(stream) if r['oid'] == 'sha256:' + meta['sha256']), None)
                if row:
                    meta.update(repo_path=row['path'], display_title=row['dish'], registered_video_id=row['legacy_id'] or 'sha256-' + meta['sha256'])
                    meta['duration_s'] = float(row['duration_s']); meta['nominal_fps'] = float(row['fps'])
            thumbs = []
            for i in range(14):
                cap.set(cv2.CAP_PROP_POS_MSEC, i * meta['duration_s'] / 14 * 1000)
                ok, frame = cap.read()
                if ok:
                    size=(960,round(frame.shape[0]*960/frame.shape[1])) if i==0 else (120,68)
                    frame = cv2.resize(frame, size); thumbs.append(cv2.imencode('.jpg', frame)[1].tobytes())
            self.loaded.emit(meta, thumbs)
        except Exception as error: self.failed.emit(str(error))
        finally: cap.release()


class Analysis(QThread):
    sample = Signal(int, dict); progress = Signal(int, int); attempted = Signal(); failed = Signal(str); complete = Signal(bool)
    def __init__(self, file, duration, samples, key, journal, sampling_fps=1, source_fps=None, frame_count=None):
        super().__init__(); self.file = file; self.duration = duration; self.samples = copy.deepcopy(samples); self.key = key; self.cancel = threading.Event(); self.journal=journal
        self.sampling_fps=sampling_fps;self.source_fps=source_fps;self.frame_count=frame_count
    def run(self):
        reader=None; total = sampling_count(self.duration,self.sampling_fps,self.source_fps,self.frame_count); previous = None
        run_id=str(uuid.uuid4()); started=time.monotonic(); reused=0; attempted=0; finished=False
        try:
            self.journal.write('run_started',dict(stage='preprocessing',model=MODEL,thinking_level=THINKING,
                prompt_version=PROMPT_VERSION,provider='gemini',sample_interval_s=1/self.sampling_fps,total_samples=total,
                sampling_fps=self.sampling_fps,source_fps=self.source_fps,backend='gemini-api',
                image_max_width=1280,jpeg_quality=85,segmentation='merge adjacent equal labels; ignore legacy uncertainty',
                seek='native frames at maximum FPS; otherwise CAP_PROP_POS_MSEC',app_version='variable-fps-terminal-v1',output_language=OUTPUT_LANGUAGE,
                annotation_policy=POLICY_VERSION),run_id)
            for index in range(total):
                timestamp=time_at(index,self.sampling_fps);second=math.floor(timestamp)
                if self.cancel.is_set(): self.complete.emit(False); return
                timing=dict(second=second,time_s=timestamp,sample_index=index,sampling_fps=self.sampling_fps)
                if str(index) in self.samples:
                    reused+=1;self.journal.write('cache_reused',dict(**timing,source='video_project',usage=self.samples[str(index)].get('usage',{})),run_id)
                    previous = self.samples[str(index)]['label']; self.progress.emit(index + 1, total); continue
                if reader is None:reader=FrameReader(self.file,self.source_fps or self.sampling_fps,self.sampling_fps)
                jpeg,frame_meta=reader.read(index,timestamp);call_id=str(uuid.uuid4());receipt={}
                self.journal.write('call_started',dict(call_id=call_id,**timing,model=MODEL,thinking_level=THINKING,
                    prompt_version=PROMPT_VERSION,output_language=OUTPUT_LANGUAGE,prompt_sha256=fingerprint(make_prompt(timestamp,previous)),jpeg_sha256=fingerprint(jpeg),
                    **frame_meta),run_id)
                attempted+=1;self.attempted.emit();call_start=time.monotonic()
                def received(record):
                    saved=self.journal.write('response_received',dict(call_id=call_id,**timing,**record),run_id)
                    receipt.update({k:v for k,v in record.items() if not k.startswith('raw_response')})
                    receipt['response_event_id']=saved['event_id']
                try:
                    data = classify(jpeg, timestamp, previous, self.key,received)
                except Exception as error:
                    self.journal.write('call_finished',dict(call_id=call_id,**timing,outcome='invalid' if receipt.get('http_status')==200 else 'failed',
                        elapsed_ms=(time.monotonic()-call_start)*1000,error=str(error),**receipt),run_id)
                    raise
                data.update(run_id=run_id, call_id=call_id, response_event_id=receipt.get('response_event_id'),
                            model=MODEL, thinking_level=THINKING, prompt_version=PROMPT_VERSION, output_language=OUTPUT_LANGUAGE,
                            backend='gemini-api',sample_index=index,sampling_fps=self.sampling_fps,time_s=timestamp)
                self.journal.write('call_finished',dict(call_id=call_id,**timing,outcome='valid',
                    elapsed_ms=(time.monotonic()-call_start)*1000,label=data['label'],description=data['description'],**receipt),run_id)
                self.samples[str(index)] = data; previous = data['label']; self.sample.emit(index, data)
                self.progress.emit(index + 1, total)
            finished=True;self.complete.emit(True)
        except Exception as error: self.failed.emit(str(error)); self.complete.emit(False)
        finally:
            if reader:reader.close()
            self.key = None
            try:self.journal.write('run_finished',dict(completed=finished,attempted_calls=attempted,reused_seconds=reused,
                elapsed_ms=(time.monotonic()-started)*1000),run_id)
            except OSError as error:self.failed.emit('처리 이력 저장 실패: '+str(error))


class TerminalWork(QThread):
    result=Signal(dict);progress=Signal(int,int);failed=Signal(str);ended=Signal()
    def __init__(self, mode, video, data, response_file=None):
        super().__init__();self.mode=mode;self.video=video;self.data=copy.deepcopy(data)
        self.response_file=response_file;self.cancel=threading.Event()
    def run(self):
        try:
            if self.mode=='export':result=export_request(self.video,self.data,self.progress.emit,self.cancel)
            else:result=prepare_import(self.video,self.data,self.response_file,self.progress.emit,self.cancel)
            self.result.emit(result)
        except Exception as error:self.failed.emit(str(error))
        finally:self.ended.emit()


class Poster(QWidget):
    def __init__(self):super().__init__();self.pixmap=QPixmap();self.setMinimumSize(400,240)
    def paintEvent(self,event):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor('#050707'))
        if self.pixmap.isNull():
            painter.setPen(QColor('#8b9da4'));painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'영상 파일을 여기에 끌어놓으세요');return
        scaled=self.pixmap.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        painter.drawPixmap((self.width()-scaled.width())//2,(self.height()-scaled.height())//2,scaled)


class Timeline(QWidget):
    seek = Signal(float); selected = Signal(int); editStarted = Signal(); boundaryMoved = Signal(int, str, float); editFinished = Signal()
    def __init__(self):
        super().__init__(); self.doc = None; self.cursor = 0; self.active = -1; self.thumbs = []; self.scale = 5; self.drag = None
        self.setMinimumHeight(235); self.setMouseTracking(True)
    def set_document(self, doc, thumbs):
        self.doc = doc; self.thumbs = []
        for data in thumbs: p = QPixmap(); p.loadFromData(data); self.thumbs.append(p)
        self.update()
    def x(self, seconds): return 100 + seconds*self.scale
    def seconds(self, x): return min(max((x-100)/self.scale, 0), self.doc.duration)
    def paintEvent(self, event):
        p = QPainter(self); p.fillRect(self.rect(), QColor('#181b1d'))
        if not self.doc: p.setPen(QColor('#858996')); p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, '영상 파일을 열거나 화면에 끌어놓으세요'); return
        duration = self.doc.duration
        interval = max(1, 2**math.ceil(math.log2(max(1, 70/self.scale))))
        p.setPen(QColor('#545968'))
        for t in range(0, math.ceil(duration)+1, interval):
            x = int(self.x(t)); p.drawLine(x, 23, x, self.height()); p.setPen(QColor('#969aaa')); p.drawText(x+4, 17, timecode(t)[:5]); p.setPen(QColor('#353944'))
        labels = [(43, 'VIDEO'), (105, 'AI 초안'), (158, '검수 구간')]
        for y, text in labels:
            p.fillRect(0, y, 95, 43, QColor('#22252d')); p.setPen(QColor('#bac0cc')); p.drawText(12, y+25, text)
        if self.thumbs:
            clip_width = max(1, duration*self.scale/len(self.thumbs))
            for i, pix in enumerate(self.thumbs): p.drawPixmap(int(self.x(i*duration/len(self.thumbs))), 40, math.ceil(clip_width), 48, pix)
        for rows, y, editable in [(self.doc.ai_segments, 99, False), (self.doc.segments, 151, True)]:
            for i, s in enumerate(rows):
                x = self.x(s['start_s']); w = max(2, (s['end_s']-s['start_s'])*self.scale)
                color = QColor('#3e7469' if editable and s.get('reviewed') else PALETTE[i % len(PALETTE)])
                if not editable: color.setAlpha(110)
                p.setBrush(color); p.setPen(QPen(QColor('#addbef' if editable and i==self.active else '#252c2f'), 2))
                p.drawRoundedRect(int(x), y, int(w), 42, 4, 4)
                p.save(); p.setClipRect(int(x)+5, y, max(0, int(w)-10), 42); p.setPen(QColor('#eff2f9')); p.drawText(int(x)+9, y+25, s['label'] or '미입력'); p.restore()
                if editable and i==self.active:
                    p.fillRect(int(x), y+4, 4, 34, QColor('#addbef')); p.fillRect(int(x+w)-4, y+4, 4, 34, QColor('#addbef'))
        x = int(self.x(self.cursor)); p.setPen(QPen(QColor('#f2f4f8'), 2)); p.drawLine(x, 23, x, 216)
        p.setPen(QColor('#6c7383')); p.drawText(101, 225, '경계 핸들 드래그 · 타임라인 클릭으로 이동 · Ctrl+Z 실행 취소')
    def mousePressEvent(self, event):
        if not self.doc: return
        x, y = event.position().x(), event.position().y()
        if 151 <= y <= 193:
            # Selected handles win where two neighboring clips share a boundary.
            indices = ([self.active] if self.active >= 0 else []) + [i for i in range(len(self.doc.segments)) if i!=self.active]
            for i in indices:
                s = self.doc.segments[i]
                for edge, field in [('start','start_s'),('end','end_s')]:
                    if abs(x-self.x(s[field])) <= 7:
                        self.active=i; self.selected.emit(i); self.editStarted.emit(); self.drag=(i,edge); return
                if self.x(s['start_s']) < x < self.x(s['end_s']):
                    self.active=i; self.selected.emit(i); self.seek.emit(self.seconds(x)); self.update(); return
        self.seek.emit(self.seconds(x))
    def mouseMoveEvent(self, event):
        if self.drag:
            i, edge = self.drag; seconds = self.seconds(event.position().x())
            seconds = round(seconds*self.doc.fps)/self.doc.fps
            self.boundaryMoved.emit(i, edge, seconds); self.seek.emit(seconds); self.update()
    def mouseReleaseEvent(self, event):
        if self.drag: self.drag=None; self.editFinished.emit()


STYLE = '''
QMainWindow,QDialog {background:#070909;color:#e5e8ef} QWidget {color:#dce4e8;font-family:"Malgun Gothic";font-size:12px}
QWidget#sidepanel {background:#181b1d;border-radius:18px} QWidget#viewer {background:#101415;border-radius:18px}
QLabel#brand {font-size:19px;font-weight:700;color:#f5f6fb} QLabel#section {font-size:14px;font-weight:600;color:#c6ccd9}
QLabel#muted {color:#8d999f} QPushButton {background:#262c2f;border:1px solid #343c40;padding:8px 12px;border-radius:10px}
QPushButton:hover {background:#344249} QPushButton:disabled {color:#647076} QPushButton#primary {background:#acd9ef;border-color:#b5e3f5;color:#112b37;font-weight:600;border-radius:15px}
QLineEdit,QTextEdit,QDoubleSpinBox,QComboBox {background:#242a2d;border:1px solid #343d41;padding:6px;border-radius:8px}
QListWidget {background:#181b1d;border:none;padding:4px} QListWidget::item {padding:12px 8px;border-bottom:1px solid #293034;border-radius:9px}
QListWidget::item:selected {background:#2e424b;border:1px solid #80bacf} QSplitter::handle {background:#070909;width:12px}
QTableWidget {background:#181b1d;color:#dce4e8;gridline-color:#343d41;selection-background-color:#2e424b;selection-color:#e5e8ef}
QHeaderView::section,QTableCornerButton::section {background:#242a2d;color:#dce4e8;padding:6px;border:1px solid #343d41}
QScrollArea {border:none;border-radius:18px;background:#181b1d} QProgressBar {background:#252e32;border:none;border-radius:3px;height:6px} QProgressBar::chunk {background:#a7d8ee}
QSlider::groove:horizontal {height:4px;background:#3a494f} QSlider::handle:horizontal {background:#abdcef;width:12px;margin:-5px 0;border-radius:6px}
QScrollBar:vertical {background:#1b2225;width:7px} QScrollBar::handle:vertical {background:#46575f;min-height:25px;border-radius:3px} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
'''


class BoundaryComparison(QDialog):
    def __init__(self, studio, file, rows, policy, identity):
        super().__init__(studio)
        self.studio=studio;self.reference_file=Path(file);self.reference_sha=hash_file(file);self.current=copy.deepcopy(studio.doc.segments)
        self.reference=copy.deepcopy(rows);self.reference_policy=policy;self.identity=identity
        self.current_policy=(studio.doc.annotation_source or {}).get('annotation_policy')
        self.setWindowTitle('두 라벨 경계 비교 · 합의 전 검토');self.resize(880,650)
        layout=QVBoxLayout(self)
        note=QLabel(f'현재 기준: {self.current_policy or "미기록"} / 상대 기준: {policy or "미기록"}\n'
            '시간 일치는 사건 종류의 합의를 뜻하지 않습니다. 라벨과 전후 영상을 함께 확인하세요.\n'
            '기준이 다르거나 미기록이면 공통 기준부터 확인하세요. 이 화면은 S1 평가·합의본 생성이 아닙니다.')
        note.setWordWrap(True);layout.addWidget(note)
        bar=QHBoxLayout();bar.addWidget(QLabel('경계 비교 허용 오차 (초)'))
        self.tolerance=QDoubleSpinBox();self.tolerance.setDecimals(3);self.tolerance.setRange(0,10);self.tolerance.setValue(.5)
        self.tolerance.valueChanged.connect(self.refresh);bar.addWidget(self.tolerance);bar.addStretch();layout.addLayout(bar)
        self.summary=QLabel();layout.addWidget(self.summary)
        self.items=QListWidget();self.items.setWordWrap(True);self.items.itemDoubleClicked.connect(lambda item:studio.seek(item.data(Qt.ItemDataRole.UserRole)))
        layout.addWidget(self.items);layout.addWidget(QLabel('항목을 두 번 누르면 해당 시각으로 이동합니다. 창을 닫고 기존 경계 편집으로 합의 내용을 반영하세요.'))
        buttons=QHBoxLayout();save=QPushButton('비교 기록을 영상 옆에 저장');save.clicked.connect(self.save_report);buttons.addWidget(save)
        close=QPushButton('닫기');close.clicked.connect(self.accept);buttons.addWidget(close);layout.addLayout(buttons);self.refresh()

    def refresh(self):
        self.result=compare_boundaries(self.current,self.reference,self.tolerance.value());self.items.clear()
        self.summary.setText(f'경계 일치 {len(self.result["matches"])} · 현재에만 {len(self.result["current_only"])} · 상대에만 {len(self.result["reference_only"])} · 일대일 대응')
        lines=[]
        for match in self.result['matches']:
            a,b=match['current'],match['reference'];kind='시간·라벨 일치' if match['labels_equal'] else '시간 일치 / 라벨 확인 필요'
            lines.append((a['time_s'],f'{kind}  현재 {a["time_s"]:.3f}s / 상대 {b["time_s"]:.3f}s\n현재: {a["before"]} → {a["after"]}\n상대: {b["before"]} → {b["after"]}'))
        for key,title in [('current_only','현재에만 있는 경계'),('reference_only','상대에만 있는 경계')]:
            for edge in self.result[key]:lines.append((edge['time_s'],f'{title}  {edge["time_s"]:.3f}s  {edge["before"]} → {edge["after"]}'))
        for second,text in sorted(lines):
            item=QListWidgetItem(text);item.setData(Qt.ItemDataRole.UserRole,second);self.items.addItem(item)

    def save_report(self):
        studio=self.studio
        try:
            report=dict(format='boundary-comparison-v1',sha256=studio.doc.sha,criteria_version=POLICY_VERSION,
                criteria_text=POLICY_TEXT,current_policy=self.current_policy,reference_policy=self.reference_policy,
                reference_filename=self.reference_file.name,reference_sha256=self.reference_sha,
                identity_check=self.identity,current_segments=self.current,reference_segments=self.reference,**self.result)
            file=studio.file.with_name(studio.file.stem+'.boundary-comparison.'+uuid.uuid4().hex[:8]+'.json')
            atomic_json(file,report)
            studio.journal.write('boundary_comparison_saved',dict(filename=file.name,sha256=hash_file(file),status=report['status']))
            studio.statusBar().showMessage('합의 전 비교 기록 저장 · '+str(file),15000);self.accept()
        except Exception as error:studio.message(str(error))


class StageGrouping(QDialog):
    def __init__(self,studio):
        super().__init__(studio);self.studio=studio;self.proposals=propose_groups(studio.doc.segments)
        self.setWindowTitle('유사 단계 묶기 · 미리보기');self.resize(1000,640);layout=QVBoxLayout(self)
        note=QLabel('같은 대상의 반복 볶기·젓기·섞기를 묶는 후보입니다. 전후 영상을 확인하고 선택하세요.\n'
            '재료 투입·불 조절·뚜껑·명시된 조리 방식·다른 재료·시간 공백은 넘지 않습니다.\n'
            '라벨만으로 실제 조건의 지속을 확정할 수 없으며, 미판별 행동은 그대로 둡니다. AI 호출은 없습니다.')
        note.setWordWrap(True);layout.addWidget(note)
        self.summary=QLabel();layout.addWidget(self.summary)
        self.table=QTableWidget(len(self.proposals),4);self.table.setHorizontalHeaderLabels(['선택','시간 범위 (초)','묶은 단계명 (수정 가능)','원래 구간'])
        for row,proposal in enumerate(self.proposals):
            check=QTableWidgetItem();check.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked);self.table.setItem(row,0,check)
            time_item=QTableWidgetItem(f'{proposal["start_s"]:.3f} → {proposal["end_s"]:.3f}')
            time_item.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable);self.table.setItem(row,1,time_item)
            self.table.setItem(row,2,QTableWidgetItem(proposal['label']))
            detail=QTableWidgetItem('\n'.join(f'{s["start_s"]:.3f}–{s["end_s"]:.3f}  {s["label"]}' for s in proposal['source_segments']))
            detail.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable);self.table.setItem(row,3,detail)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Interactive);self.table.setColumnWidth(2,240)
        self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
        self.table.resizeRowsToContents();self.table.itemChanged.connect(self.update_summary)
        self.table.cellDoubleClicked.connect(lambda row,column:studio.seek(self.proposals[row]['start_s']) if column in (1,3) else None)
        layout.addWidget(self.table)
        hint=QLabel('시간·원래 구간을 두 번 누르면 해당 시각으로 이동합니다. 적용한 묶음만 재검수 대기가 됩니다.\n'
            '원래 구간은 프로젝트 JSON에 보존되고 AI 초안·상세 관찰은 유지됩니다. Ctrl+Z로 되돌릴 수 있습니다.')
        hint.setWordWrap(True);layout.addWidget(hint)
        bar=QHBoxLayout();self.apply_button=QPushButton('선택한 묶음 적용');self.apply_button.clicked.connect(self.apply_selected)
        bar.addWidget(self.apply_button);cancel=QPushButton('취소');cancel.clicked.connect(self.reject);bar.addWidget(cancel);layout.addLayout(bar)
        self.update_summary()

    def selections(self):
        return [dict(proposal,label=self.table.item(row,2).text()) for row,proposal in enumerate(self.proposals)
                if self.table.item(row,0).checkState()==Qt.CheckState.Checked]

    def update_summary(self,*args):
        selected=self.selections();reduction=sum(len(p['source_ids'])-1 for p in selected);before=len(self.studio.doc.segments)
        self.summary.setText(f'{len(selected)}개 묶음 선택 · {before}개 → {before-reduction}개 구간 · 사건·미선택 구간 유지')
        self.apply_button.setEnabled(bool(selected))

    def apply_selected(self):
        try:
            selected=self.selections()
            if not selected:return
            before=len(self.studio.doc.segments);count=self.studio.doc.group_stages(selected)
            if getattr(self.studio,'journal',None):
                self.studio.journal.write('stage_groups_applied',dict(version=GROUPING_VERSION,groups=count,
                    segments_before=before,segments_after=len(self.studio.doc.segments),human_reviewed=False,
                    source_segment_ids=[p['source_ids'] for p in selected]))
            self.studio.refresh();self.studio.save();self.accept()
        except Exception as error:self.studio.message(str(error))


class Studio(QMainWindow):
    def __init__(self):
        # Explicitly load the installed Windows font, including in Qt's isolated
        # offscreen tests. Font files are not redistributed in the executable.
        for name in ('malgun.ttf','segoeui.ttf'):
            fontfile=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/name
            if fontfile.is_file():QFontDatabase.addApplicationFont(str(fontfile))
        QApplication.instance().setFont(QFont('Malgun Gothic',9))
        super().__init__(); self.setWindowTitle('Robotable Labeling Studio'); self.resize(1460, 940); self.setAcceptDrops(True)
        self.doc=None; self.file=None; self.meta={}; self.selected=-1; self.analysis=None; self.probe=None
        self.settings=QSettings('Robotable','LabelingStudio'); self.updating=False; self.project=None
        self.controls_doc=None;self.fps_options=[1.0];self.processing=False
        if not self.settings.value('env_file'):
            for candidate in (REPO/'.env',REPO.parent/'.env',APPDIR/'.env'):
                if candidate.is_file():self.settings.setValue('env_file',str(candidate));break
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root); layout.setContentsMargins(16,14,16,12); layout.setSpacing(12)
        top=QHBoxLayout(); brand=QLabel('ROBOTABLE  /  Labeling Studio'); brand.setObjectName('brand'); top.addWidget(brand); top.addStretch()
        self.open_button=self.button('영상 열기', self.choose_video); top.addWidget(self.open_button)
        top.addWidget(self.button('기존 라벨 불러오기',self.import_csv)); top.addWidget(self.button('처리 이력',self.export_audit)); top.addWidget(self.button('설정',self.preferences))
        top.addWidget(self.button('프로젝트 저장',self.save)); top.addWidget(self.button('검수 결과 제출',self.export,primary=True)); layout.addLayout(top)
        self.title=QLabel('영상 파일을 끌어놓으면 편집을 시작합니다'); self.title.setObjectName('muted'); layout.addWidget(self.title)
        splitter=QSplitter(); layout.addWidget(splitter,1)
        left=QWidget(); left.setObjectName('sidepanel');ll=QVBoxLayout(left); ll.setContentsMargins(14,18,14,14)
        heading=QLabel('구간 목록'); heading.setObjectName('section'); ll.addWidget(heading)
        self.summary=QLabel('AI 초안 → 사람 검수'); self.summary.setObjectName('muted'); ll.addWidget(self.summary)
        self.search=QLineEdit();self.search.setPlaceholderText('구간 검색');self.search.textChanged.connect(self.filter_segments);ll.addWidget(self.search)
        criteria_row=QHBoxLayout();criteria_row.addWidget(self.button('라벨링 기준',self.show_policy));criteria_row.addWidget(self.button('두 라벨 비교',self.compare_labels));ll.addLayout(criteria_row)
        ll.addWidget(self.button('유사 단계 묶기',self.group_similar_stages))
        self.list=QListWidget();self.list.setWordWrap(True);self.list.setTextElideMode(Qt.TextElideMode.ElideNone);self.list.currentRowChanged.connect(self.select);ll.addWidget(self.list);splitter.addWidget(left)
        center=QWidget();center.setObjectName('viewer');cl=QVBoxLayout(center); cl.setContentsMargins(12,12,12,12)
        self.video=QVideoWidget(); self.video.setMinimumSize(400,240); self.video.setStyleSheet('background:black')
        preview=QWidget();self.preview_stack=QStackedLayout(preview);self.preview_stack.setContentsMargins(0,0,0,0);self.preview_stack.addWidget(self.video)
        self.poster=Poster();self.preview_stack.addWidget(self.poster);self.preview_stack.setCurrentIndex(1);cl.addWidget(preview,1)
        self.player=QMediaPlayer(self); self.audio=QAudioOutput(self); self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self.position); self.player.errorOccurred.connect(lambda *a:self.statusBar().showMessage('영상 재생 오류: '+self.player.errorString()))
        self.player.playbackStateChanged.connect(lambda state:self.preview_stack.setCurrentIndex(0 if state!=QMediaPlayer.PlaybackState.StoppedState else 1))
        controls=QHBoxLayout(); controls.addWidget(self.button('◀ 1f',lambda:self.step(-1))); controls.addWidget(self.button('−1초',lambda:self.seek(self.player.position()/1000-1)))
        self.play=self.button('재생 / 정지',self.toggle); controls.addWidget(self.play); controls.addWidget(self.button('+1초',lambda:self.seek(self.player.position()/1000+1))); controls.addWidget(self.button('1f ▶',lambda:self.step(1)))
        self.clock=QLabel('00:00.000 / 00:00.000'); controls.addStretch(); controls.addWidget(self.clock); cl.addLayout(controls)
        self.scrub=QSlider(Qt.Orientation.Horizontal); self.scrub.setRange(0,0); self.scrub.sliderMoved.connect(lambda n:self.seek(n/1000)); cl.addWidget(self.scrub)
        sampling_row=QHBoxLayout();sampling_row.addWidget(QLabel('분석 FPS'))
        self.fps_slider=QSlider(Qt.Orientation.Horizontal);self.fps_slider.setRange(0,0);self.fps_slider.valueChanged.connect(self.update_sampling_info)
        sampling_row.addWidget(self.fps_slider,1);self.fps_info=QLabel('영상을 여세요');sampling_row.addWidget(self.fps_info);cl.addLayout(sampling_row)
        backend_row=QHBoxLayout();backend_row.addWidget(QLabel('결과 확인 방식'));self.backend_combo=QComboBox();self.backend_combo.addItem('Gemini API','gemini-api');self.backend_combo.addItem('개인 구독 AI (파일)','terminal')
        self.backend_combo.setMinimumWidth(160);self.backend_combo.currentIndexChanged.connect(self.update_sampling_info);backend_row.addWidget(self.backend_combo)
        backend_row.addStretch();cl.addLayout(backend_row)
        self.model_catalog=terminal_catalog()
        self.terminal_options=QWidget();model_row=QHBoxLayout(self.terminal_options);model_row.setContentsMargins(0,0,0,0)
        self.terminal_provider=QComboBox();self.terminal_provider.addItems(['Codex','Claude']);model_row.addWidget(self.terminal_provider)
        self.terminal_model=QComboBox();self.terminal_model.setMinimumWidth(200);model_row.addWidget(self.terminal_model,1)
        self.terminal_thinking=QComboBox();self.terminal_thinking.setMinimumWidth(140);model_row.addWidget(self.terminal_thinking)
        cl.addWidget(self.terminal_options)
        self.terminal_model.setToolTip('사용할 모델을 요청문에 담습니다. 실제 실행 모델은 AI 응답에 별도로 기록됩니다.')
        self.terminal_provider.currentTextChanged.connect(self.populate_terminal_models)
        self.terminal_model.currentIndexChanged.connect(self.populate_terminal_efforts)
        self.populate_terminal_models()
        self.select_terminal_model(str(self.settings.value('terminal_model','codex:auto')),None,allow_legacy=False)
        analysis_row=QHBoxLayout(); self.ai_button=self.button('API 분석 시작 / 이어서',self.start_api_analysis,primary=True); analysis_row.addWidget(self.ai_button,1)
        self.personal_ai_button=self.button('개인 구독 AI로 처리',self.start_personal_analysis,primary=True);analysis_row.addWidget(self.personal_ai_button,1);cl.addLayout(analysis_row)
        self.personal_ai_button.setToolTip('선택한 FPS의 프레임과 프롬프트를 내보내 각자 구독 중인 AI 터미널에서 처리합니다.')
        personal_help=QLabel('개인 구독 AI: 요청 파일 내보내기 → AI 터미널에서 처리 → 응답 가져오기');personal_help.setObjectName('muted');personal_help.setWordWrap(True);cl.addWidget(personal_help)
        result_row=QHBoxLayout();self.terminal_import_button=self.button('AI 응답 가져오기',self.start_terminal_import);result_row.addWidget(self.terminal_import_button)
        self.apply_ai_button=self.button('AI 초안 적용',self.apply_ai_draft);result_row.addWidget(self.apply_ai_button)
        self.cancel_button=self.button('중단',self.cancel_analysis); self.cancel_button.setEnabled(False); result_row.addWidget(self.cancel_button)
        cl.addLayout(result_row);self.ai_status=QLabel('AI 초안을 만든 뒤 경계를 검수하세요'); self.ai_status.setObjectName('muted');self.ai_status.setWordWrap(True);cl.addWidget(self.ai_status)
        self.progress=QProgressBar(); self.progress.setRange(0,100); cl.addWidget(self.progress); splitter.addWidget(center)
        right=QWidget();right.setObjectName('sidepanel');rl=QVBoxLayout(right); rl.setContentsMargins(16,18,16,18)
        heading=QLabel('미세 조정'); heading.setObjectName('section'); rl.addWidget(heading)
        self.author=QLineEdit(); self.author.setMaxLength(100); self.author.setPlaceholderText('작성자 이름'); self.author.setText(self.settings.value('author',''))
        author_row=QHBoxLayout(); author_row.addWidget(QLabel('작성자')); author_row.addWidget(self.author); rl.addLayout(author_row); self.author.editingFinished.connect(self.author_changed)
        self.segment_name=QLabel('구간을 선택하세요'); rl.addWidget(self.segment_name)
        self.start_spin=QDoubleSpinBox(); self.end_spin=QDoubleSpinBox()
        boundary_row=QHBoxLayout()
        for title, spin in [('시작 (초)',self.start_spin),('끝 (초)',self.end_spin)]:
            spin.setDecimals(3); spin.setRange(0,100000)
            column=QVBoxLayout(); column.addWidget(QLabel(title)); column.addWidget(spin); boundary_row.addLayout(column)
        rl.addLayout(boundary_row)
        self.label=QLineEdit(); self.label.setMaxLength(2000); self.label.setPlaceholderText('예: Adding oil, Stir-frying'); rl.addWidget(QLabel('동작 라벨 (영어)')); rl.addWidget(self.label)
        rl.addWidget(self.button('경계 / 라벨 적용',self.apply_editor))
        self.loop_end=None
        rl.addWidget(QLabel('AI 자유 서술'))
        self.description=QTextEdit(); self.description.setReadOnly(True); self.description.setMinimumHeight(120)
        self.description.setPlaceholderText('선택한 구간의 프레임별 관찰이 여기에 표시됩니다.'); rl.addWidget(self.description,1)
        right_scroll=QScrollArea();right_scroll.setWidget(right);right_scroll.setWidgetResizable(True)
        right_container=QWidget();right_layout=QVBoxLayout(right_container);right_layout.setContentsMargins(0,0,0,0);right_layout.addWidget(right_scroll,1)
        right_layout.addWidget(self.button('선택 구간 검수 완료',self.review,primary=True));right_container.setMinimumWidth(270)
        splitter.addWidget(right_container); splitter.setSizes([250,870,280])
        tr=QHBoxLayout(); title=QLabel('TIMELINE'); title.setObjectName('section'); tr.addWidget(title);tr.addWidget(self.button('구간 나누기 B',self.split));tr.addWidget(self.button('합치기',self.merge));tr.addWidget(self.button('구간 반복',self.loop));tr.addStretch(); tr.addWidget(self.button('실행 취소',self.undo)); tr.addWidget(self.button('다시 실행',self.redo)); tr.addWidget(QLabel('확대'))
        self.zoom=QSlider(Qt.Orientation.Horizontal); self.zoom.setRange(1,40); self.zoom.setValue(1); self.zoom.setMaximumWidth(150); self.zoom.valueChanged.connect(self.fit_timeline); tr.addWidget(self.zoom); layout.addLayout(tr)
        self.timeline=Timeline(); self.scroll=QScrollArea(); self.scroll.setWidget(self.timeline); self.scroll.setWidgetResizable(False); self.scroll.setFixedHeight(260); layout.addWidget(self.scroll)
        self.timeline.seek.connect(self.seek); self.timeline.selected.connect(self.select); self.timeline.editStarted.connect(self.drag_started)
        self.timeline.boundaryMoved.connect(self.move_boundary); self.timeline.editFinished.connect(self.save)
        for key, fn in [('Space',self.toggle),('Left',lambda:self.step(-1)),('Right',lambda:self.step(1)),('Ctrl+Z',self.undo),('Ctrl+Shift+Z',self.redo),('Ctrl+S',self.save),('B',self.split)]:
            shortcut=QShortcut(QKeySequence(key),self); shortcut.setContext(Qt.ShortcutContext.WindowShortcut); shortcut.activated.connect(fn)
        self.statusBar().showMessage('영상 열기 / 드래그 앤 드롭  ·  Space 재생  ·  ← → 한 프레임  ·  B 구간 나누기')
        self.autosave=QTimer(self); self.autosave.timeout.connect(self.save); self.autosave.start(15000)
        self.setStyleSheet(STYLE)
        self.terminal_model.currentIndexChanged.connect(self.update_sampling_info);self.terminal_thinking.currentIndexChanged.connect(self.update_sampling_info)
        self.update_sampling_info()

    def button(self,text,fn,primary=False):
        b=QPushButton(text); b.clicked.connect(fn)
        if primary:b.setObjectName('primary')
        return b
    def message(self,text): QMessageBox.warning(self,'Labeling Studio',text)
    def choose_video(self):
        file,_=QFileDialog.getOpenFileName(self,'영상 열기',str(REPO/'video'),'Video (*.mp4 *.mov *.mkv *.webm)')
        if file:self.open_video(Path(file))
    def open_video(self,file):
        if self.analysis and self.analysis.isRunning(): self.message('AI 분석을 중단한 뒤 다른 영상을 여세요.'); return
        if self.probe and self.probe.isRunning(): return
        self.save(); self.player.stop(); self.loop_end=None; self.file=file; self.doc=None; self.list.clear(); self.title.setText('영상 메타데이터와 SHA256 확인 중…')
        self.probe=Probe(file); self.probe.loaded.connect(self.opened); self.probe.failed.connect(self.message); self.probe.start()
    def opened(self,meta,thumbs):
        self.meta=meta; self.doc=Document(meta['duration_s'],meta['nominal_fps'],meta['sha256'],meta.get('frame_count')); self.doc.author=self.author.text()
        try:
            self.project,audit_file=prepare_storage(self.file,meta['sha256'],APPDIR)
            self.journal=Journal(audit_file.parent,meta['sha256'],filename=audit_file.name)
        except (OSError, ValueError, KeyError) as error:
            self.message('영상 옆 작업 파일을 준비하지 못했습니다: '+str(error));self.doc=None;return
        try:self.journal.write('media_opened',dict(metadata=meta,decoder='OpenCV '+cv2.__version__))
        except OSError as error:self.message('처리 이력 저장 실패: '+str(error));self.doc=None;return
        if self.project.is_file():
            try:self.doc.restore(json.loads(self.project.read_text(encoding='utf8'))); self.author.setText(self.doc.author)
            except Exception as error:self.message('저장 프로젝트를 복원하지 못했습니다: '+str(error)); self.doc=None; return
        if self.doc.analysis_history and not self.doc.samples:
            self.ai_status.setText('이전 분석·검수는 보존됨 · 새 자유 서술은 AI 분석 버튼으로 수집하세요')
        self.player.setSource(QUrl.fromLocalFile(str(self.file))); self.scrub.setRange(0,round(self.doc.duration*1000))
        self.start_spin.setSingleStep(1/self.doc.fps); self.end_spin.setSingleStep(1/self.doc.fps)
        self.timeline.set_document(self.doc,thumbs); self.title.setText(f"{meta.get('display_title',meta['filename'])}   /   {meta['width']} × {meta['height']}   /   {self.doc.fps:.2f} fps   /   {timecode(self.doc.duration)}")
        self.poster.pixmap=QPixmap()
        if thumbs:self.poster.pixmap.loadFromData(thumbs[0])
        self.poster.update();self.preview_stack.setCurrentIndex(1)
        self.refresh(); self.fit_timeline(); self.save()
    def refresh(self):
        if not self.doc:return
        if self.controls_doc is not self.doc:self.reset_analysis_controls()
        self.list.blockSignals(True); self.list.clear()
        for i,s in enumerate(self.doc.segments):
            status='검수 완료' if s.get('reviewed') else '검수 대기'
            item=QListWidgetItem(f"{i+1:02d}   {s['label'] or '미입력'}\n{timecode(s['start_s'])} → {timecode(s['end_s'])}\n{status}");item.setSizeHint(QSize(200,88));self.list.addItem(item)
        if self.doc.segments:self.selected=min(max(self.selected,0),len(self.doc.segments)-1); self.list.setCurrentRow(self.selected)
        else:self.selected=-1
        self.list.blockSignals(False); self.timeline.active=self.selected; self.timeline.update()
        reviewed=sum(s.get('reviewed',False) for s in self.doc.segments); self.summary.setText(f'{len(self.doc.segments)}개 구간  ·  {reviewed}개 검수 완료')
        self.update_editor()
        self.filter_segments(self.search.text())
        self.update_sampling_info()
    def filter_segments(self,text):
        for i in range(self.list.count()):self.list.item(i).setHidden(text.lower() not in self.list.item(i).text().lower())
    def select(self,index):
        if not self.doc or not 0<=index<len(self.doc.segments):return
        changed=self.selected!=index; self.selected=index; self.timeline.active=index; self.list.blockSignals(True); self.list.setCurrentRow(index); self.list.blockSignals(False); self.update_editor(); self.timeline.update()
        if changed:self.loop_end=None;self.seek(self.doc.segments[index]['start_s'])
    def update_editor(self):
        if self.selected<0 or not self.doc:return
        s=self.doc.segments[self.selected]; self.segment_name.setText(f'{self.selected+1:02d} / {len(self.doc.segments)}   ·   '+('검수 완료' if s.get('reviewed') else '검수 대기'))
        self.start_spin.setValue(s['start_s']); self.end_spin.setValue(s['end_s']); self.label.setText(s['label'])
        observations = collect_observations(self.doc.to_dict(), include_legacy=True)
        text = []
        for row in observations:
            if not s['start_s'] <= row['time_s'] < s['end_s']: continue
            origin = '이전 분석의 짧은 관찰' if row['description_kind']=='legacy_reason' else '자유 서술'
            text.append(f"{timecode(row['time_s'])} · {row['label']} · {origin}\n{row['description']}")
        self.description.setPlainText('\n\n'.join(text) or '이 구간 시각 안에 저장된 AI 관찰이 없습니다.')
    def position(self,msec):
        if not self.doc:return
        seconds=msec/1000; self.timeline.cursor=seconds; self.timeline.update(); self.clock.setText(f'{timecode(seconds)} / {timecode(self.doc.duration)}')
        if not self.scrub.isSliderDown():self.scrub.setValue(msec)
        if self.loop_end is not None and seconds>=self.loop_end:self.seek(self.doc.segments[self.selected]['start_s'])
    def seek(self,seconds):
        if self.doc:
            self.player.setPosition(round(min(max(seconds,0),self.doc.duration)*1000))
            if self.player.playbackState()==QMediaPlayer.PlaybackState.StoppedState:
                self.player.play();self.player.pause();self.preview_stack.setCurrentIndex(0)
    def step(self,n):
        if self.doc:self.player.pause(); self.seek(self.player.position()/1000+n/self.doc.fps)
    def toggle(self):
        if not self.doc:return
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
        else:self.player.play()
    def drag_started(self):
        if self.doc:self.player.pause(); self.doc.checkpoint()
    def move_boundary(self,index,edge,value):
        try:self.doc.boundary(index,edge,value); self.refresh()
        except ValueError as error:self.statusBar().showMessage(str(error))
    def apply_editor(self):
        if not self.doc or self.selected<0:return False
        self.doc.checkpoint()
        try:
            i=self.selected; a=self.start_spin.value(); b=self.end_spin.value()
            # The inspector displays milliseconds; opening/reviewing must not
            # round a frame-aligned boundary that the user did not change.
            current=self.doc.segments[i]
            if math.isclose(a,round(current['start_s'],self.start_spin.decimals()),rel_tol=0,abs_tol=1e-9):a=current['start_s']
            if math.isclose(b,round(current['end_s'],self.end_spin.decimals()),rel_tol=0,abs_tol=1e-9):b=current['end_s']
            if not 0<=a<b<=self.doc.duration+.001:raise ValueError('시작 < 끝이어야 합니다.')
            # Move outward first to avoid clipping a shifted interval at its old edge.
            if b>self.doc.segments[i]['end_s']:self.doc.boundary(i,'end',b); self.doc.boundary(i,'start',a)
            else:self.doc.boundary(i,'start',a); self.doc.boundary(i,'end',b)
            # Legacy notes/flags remain in the project, but do not affect edits.
            s=self.doc.segments[i]; s.update(label=self.label.text().strip(),reviewed=False)
            validate(self.doc.segments,self.doc.duration)
            self.refresh(); self.save(); return True
        except ValueError as error:self.doc.undo(); self.message(str(error)); return False
    def review(self):
        if not self.doc or self.selected<0:return
        if not self.apply_editor():return
        s=self.doc.segments[self.selected]
        if s['label'].strip() in EMPTY_LABELS:self.message('영어 동작 라벨을 입력하세요. 분석 대기는 제출 라벨이 아닙니다.');return
        s['reviewed']=True; self.doc.completed=all(r.get('reviewed') for r in self.doc.segments); self.refresh(); self.save()
        if self.selected+1<len(self.doc.segments):self.select(self.selected+1);self.seek(self.doc.segments[self.selected]['start_s'])
    def split(self):
        if not self.doc:return
        if not self.doc.segments:self.doc.checkpoint();self.doc.segments=[segment(0,self.doc.duration,UNLABELED)];self.refresh()
        try:self.doc.split(self.selected,self.player.position()/1000);self.selected+=1;self.refresh();self.save()
        except ValueError as error:self.message(str(error))
    def merge(self):
        if not self.doc or self.selected<0 or self.selected+1>=len(self.doc.segments):return
        self.doc.checkpoint();s=self.doc.segments[self.selected];other=self.doc.segments.pop(self.selected+1);s.update(end_s=other['end_s'],reviewed=False);self.refresh();self.save()
    def loop(self):
        if self.doc and self.selected>=0:self.loop_end=self.doc.segments[self.selected]['end_s'];self.seek(self.doc.segments[self.selected]['start_s']);self.player.play()
    def undo(self):
        if self.doc:self.doc.undo();self.refresh();self.save()
    def redo(self):
        if self.doc:self.doc.redo();self.refresh();self.save()
    def author_changed(self):
        self.settings.setValue('author',self.author.text())
        if self.doc:self.doc.author=self.author.text();self.save()
    def save(self):
        if self.doc and self.project:
            self.doc.author=self.author.text()
            try:save_project(self.project,self.doc.to_dict());self.statusBar().showMessage('영상 옆 프로젝트 저장됨 · '+str(self.project),5000)
            except OSError as error:self.message('프로젝트 저장 실패: '+str(error))
    def import_csv(self):
        if not self.doc:self.message('먼저 영상을 여세요.');return
        file,_=QFileDialog.getOpenFileName(self,'기존 라벨 CSV / JSON 불러오기',str(self.file.parent),'Labels (*.csv *.json)')
        if file:
            try:
                if Path(file).suffix.lower()=='.csv':self.doc.import_csv(file)
                else:
                    data=json.loads(Path(file).read_text(encoding='utf-8-sig'))
                    if data.get('format_version')==1 and data.get('sha256')==self.doc.sha:
                        self.doc.checkpoint();self.doc.restore(data);self.author.setText(self.doc.author)
                    else:
                        matches=[v for v in data.get('videos',[]) if v.get('sha256')==self.doc.sha]
                        if len(matches)!=1:raise ValueError('현재 영상 SHA256과 일치하는 라벨이 없습니다.')
                        ann=matches[0]['annotation'];rows=[{**s,'reviewed':False} for s in ann['segments']]
                        from core import validate
                        validate(rows,self.doc.duration);self.doc.checkpoint();self.doc.segments=rows;self.doc.author=ann['author'];self.author.setText(self.doc.author)
                        provenance=data.get('provenance',{})
                        self.doc.annotation_source={k:provenance.get(k) for k in ('annotator_type','model','thinking_level','prompt_version','output_language','translation_id','annotation_policy')}
                        self.doc.annotation_source.update(backend=provenance.get('backend','gemini-api'),sampling_fps=provenance.get('sampling_fps',1))
                        self.doc.annotation_source['annotator_type']=provenance.get('annotator_type','human')
                        self.doc.translation_history=copy.deepcopy(provenance.get('translation_history',[]))
                        if provenance.get('ai_evidence'):
                            self.doc.analysis_history.append(dict(self.doc.annotation_source,samples=copy.deepcopy(provenance['ai_evidence'])))
                self.refresh();self.save()
            except Exception as error:self.message(str(error))
    def export(self):
        if not self.doc:return
        self.author_changed()
        try:data=self.doc.submission(self.meta)
        except ValueError as error:self.message(str(error));return
        author=re.sub(r'[<>:"/\\|?*\s]','_',self.doc.author)
        file,_=QFileDialog.getSaveFileName(self,'검수 결과 CSV 제출',str(self.file.parent/f'labels_{author}.csv'),'Labels (*.csv)')
        if file:
            try:
                csv_file=Path(file).with_suffix('.csv')
                self.doc.export_csv(csv_file);atomic_json(csv_file.with_suffix('.json'),data);self.save()
                self.journal.write('review_exported',dict(author=self.doc.author,segments=len(self.doc.segments),
                    csv_sha256=hash_file(csv_file),human_reviewed=True))
                self.journal.export(Path(file).with_suffix('.audit.jsonl'))
                self.statusBar().showMessage('검수 결과 CSV / JSON 및 처리 이력 저장 완료 · '+file,15000)
            except Exception as error:self.message(str(error))
    def export_audit(self):
        if not self.doc:return
        file,_=QFileDialog.getSaveFileName(self,'전처리·API 처리 이력 내보내기',str(self.file.parent/f'processing_{self.doc.sha[:12]}.audit.jsonl'),'Audit (*.jsonl)')
        if file:
            try:self.journal.export(file);self.statusBar().showMessage('처리 이력 저장 완료 · '+file,15000)
            except OSError as error:self.message('처리 이력 저장 실패: '+str(error))
    def group_similar_stages(self):
        if not self.doc or not self.doc.segments:self.message('먼저 검수할 구간을 여세요.');return
        if self.processing or (self.analysis and self.analysis.isRunning()):self.message('현재 처리가 끝난 뒤 단계 묶기를 여세요.');return
        if not propose_groups(self.doc.segments):self.message('자동으로 묶을 수 있는 인접 반복 단계가 없습니다. 투입·조건 변화·다른 대상·미판별 행동은 유지합니다.');return
        self.player.pause();StageGrouping(self).exec()

    def show_policy(self):
        dlg=QDialog(self);dlg.setWindowTitle('라벨링 기준 · '+POLICY_VERSION);dlg.resize(720,640);layout=QVBoxLayout(dlg)
        current=(self.doc.annotation_source or {}).get('annotation_policy') if self.doc else None
        layout.addWidget(QLabel('현재 라벨에 기록된 기준: '+(current or '미기록 (자동 적용하지 않음)')))
        text=QTextEdit();text.setReadOnly(True);text.setPlainText(POLICY_TEXT);layout.addWidget(text)
        if self.doc and self.doc.segments:
            adopt=QPushButton('현재 구간을 유지하고 이 기준으로 재검수 시작');adopt.setEnabled(not(self.analysis and self.analysis.isRunning()))
            def apply():
                if QMessageBox.question(dlg,'새 기준으로 재검수','구간·상세 관찰은 유지하며 모든 구간을 검수 대기로 바꿉니다.\n다시 확인한 구간만 검수 완료하세요. 진행할까요?')!=QMessageBox.StandardButton.Yes:return
                self.doc.adopt_policy();self.refresh();self.save();dlg.accept()
            adopt.clicked.connect(apply);layout.addWidget(adopt)
        close=QPushButton('닫기');close.clicked.connect(dlg.accept);layout.addWidget(close);dlg.exec()

    def compare_labels(self):
        if not self.doc or not self.doc.segments:return
        file,_=QFileDialog.getOpenFileName(self,'같은 영상의 다른 라벨 비교',str(self.file.parent),'Labels (*.csv *.json)')
        if not file:return
        try:
            if Path(file).suffix.lower()=='.csv' and QMessageBox.question(self,'영상 확인',
                'CSV에는 영상 해시가 없습니다. 현재 영상에 대한 다른 작업자의 라벨인지 확인했나요?')!=QMessageBox.StandardButton.Yes:return
            rows,policy,identity=load_reference(file,self.doc.sha,self.doc.duration)
            BoundaryComparison(self,file,rows,policy,identity).exec()
        except Exception as error:self.message(str(error))

    def preferences(self):
        dlg=QDialog(self);dlg.setWindowTitle('AI 설정');form=QFormLayout(dlg)
        form.addRow(QLabel(f'API: {MODEL} · thinking {THINKING}\n영상 아래에서 분석 FPS와 API / 개인 구독 AI 처리 버튼을 선택합니다.'))
        field=QLineEdit();field.setEchoMode(QLineEdit.EchoMode.Password);form.addRow('Gemini API 키',field)
        env=QLineEdit(str(self.settings.value('env_file','')));form.addRow('기존 .env 경로',env)
        browse=QPushButton('.env 선택');browse.clicked.connect(lambda:env.setText(QFileDialog.getOpenFileName(dlg,'비공개 .env 선택',str(REPO),'Env files (*)')[0] or env.text()));form.addRow(browse)
        form.addRow(QLabel('키는 이 PC의 비공개 .env에 보관합니다.\n영상 프레임은 AI 분석 시작 시 Gemini로 전송됩니다.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);form.addRow(buttons)
        if dlg.exec():
            if field.text().strip():
                private=APPDIR/'.env';private.write_text('GEMINI_API_KEY='+field.text().strip()+'\n',encoding='utf8');self.settings.setValue('env_file',str(private))
            else:self.settings.setValue('env_file',env.text().strip())
    def populate_terminal_models(self):
        provider=self.terminal_provider.currentText()
        self.terminal_model.blockSignals(True);self.terminal_model.clear()
        for item in self.model_catalog:
            if item['provider']==provider:self.terminal_model.addItem(item['label'],item['id'])
        self.terminal_model.blockSignals(False);self.populate_terminal_efforts()
        if hasattr(self,'apply_ai_button'):self.update_sampling_info()

    def populate_terminal_efforts(self):
        previous=self.terminal_thinking.currentData()
        item=next((r for r in self.model_catalog if r['id']==self.terminal_model.currentData()),{})
        self.terminal_thinking.blockSignals(True);self.terminal_thinking.clear();self.terminal_thinking.addItem('추론: 자동',None)
        for effort in item.get('efforts',()):self.terminal_thinking.addItem(effort,effort)
        index=self.terminal_thinking.findData(previous)
        self.terminal_thinking.setCurrentIndex(max(0,index));self.terminal_thinking.blockSignals(False)

    def select_terminal_model(self,model,thinking,allow_legacy=True):
        item=next((r for r in self.model_catalog if r['id']==model),None)
        provider=item['provider'] if item else ('Claude' if model.startswith('claude') else 'Codex')
        self.terminal_provider.blockSignals(True);self.terminal_provider.setCurrentText(provider);self.terminal_provider.blockSignals(False)
        self.populate_terminal_models()
        index=self.terminal_model.findData(model)
        if index<0 and model and allow_legacy:
            self.terminal_model.addItem('기존 모델 · '+model,model);index=self.terminal_model.count()-1
        self.terminal_model.setCurrentIndex(max(0,index));self.populate_terminal_efforts()
        index=self.terminal_thinking.findData(thinking)
        if index<0 and thinking:
            self.terminal_thinking.addItem('기존 설정 · '+thinking,thinking);index=self.terminal_thinking.count()-1
        self.terminal_thinking.setCurrentIndex(max(0,index))

    def reset_analysis_controls(self):
        self.controls_doc=self.doc
        self.fps_options=sorted(set(sampling_rates(self.doc.fps)+[self.doc.sampling_fps]))
        self.fps_slider.blockSignals(True);self.fps_slider.setRange(0,len(self.fps_options)-1)
        self.fps_slider.setValue(self.fps_options.index(self.doc.sampling_fps));self.fps_slider.blockSignals(False)
        self.backend_combo.blockSignals(True);self.backend_combo.setCurrentIndex(1 if self.doc.backend=='terminal' else 0);self.backend_combo.blockSignals(False)
        if self.doc.backend=='terminal':
            self.select_terminal_model(self.doc.analysis_model,self.doc.analysis_thinking)
        self.update_sampling_info()

    def selected_config(self):
        terminal=self.backend_combo.currentData()=='terminal'
        model=self.terminal_model.currentData() if terminal else MODEL
        if not model:raise ValueError('사용할 AI 모델을 목록에서 선택하세요.')
        return dict(rate=self.fps_options[self.fps_slider.value()],backend='terminal' if terminal else 'gemini-api',
                    model=model,thinking=self.terminal_thinking.currentData() if terminal else THINKING)

    def update_sampling_info(self):
        terminal=self.backend_combo.currentData()=='terminal'
        self.terminal_options.setVisible(terminal)
        self.terminal_import_button.setVisible(terminal)
        self.ai_button.setEnabled(bool(self.doc) and not self.processing)
        self.personal_ai_button.setEnabled(bool(self.doc) and not self.processing)
        self.terminal_import_button.setEnabled(bool(self.doc) and not self.processing)
        self.apply_ai_button.setEnabled(False)
        if not self.doc:self.fps_info.setText('영상을 여세요');return
        rate=self.fps_options[self.fps_slider.value()]
        total=sampling_count(self.doc.duration,rate,self.doc.fps,self.doc.frame_count)
        cached=0
        try:
            cfg=self.selected_config()
            cached=len(self.doc.cached_samples(dict(backend=cfg['backend'],model=cfg['model'],thinking_level=cfg['thinking'],prompt_version=PROMPT_VERSION,sampling_fps=rate)))
        except ValueError:pass
        self.apply_ai_button.setEnabled(cached==total and total>0 and not self.processing)
        self.fps_info.setText(f'{rate:g} fps / 원본 {self.doc.fps:.3f} · {cached:,}/{total:,}장 완료')

    def lock_analysis_controls(self,busy):
        self.processing=busy
        for widget in (self.fps_slider,self.backend_combo,self.terminal_provider,self.terminal_model,self.terminal_thinking,self.open_button):widget.setEnabled(not busy)
        self.cancel_button.setEnabled(busy);self.update_sampling_info()

    def activate_config(self,config):
        self.doc.configure_analysis(**config)
        if config['backend']=='terminal':self.settings.setValue('terminal_model',config['model'])
        self.timeline.update();self.update_sampling_info();self.save()

    def start_api_analysis(self):
        if not self.doc or self.processing or (self.analysis and self.analysis.isRunning()):return
        self.backend_combo.setCurrentIndex(0);self.start_analysis()

    def start_personal_analysis(self):
        if not self.doc or self.processing or (self.analysis and self.analysis.isRunning()):return
        choosing=self.backend_combo.currentData()!='terminal'
        self.backend_combo.setCurrentIndex(1)
        if choosing:
            self.ai_status.setText('Codex / Claude와 모델·추론 수준을 선택한 뒤 개인 구독 AI로 처리를 다시 누르세요. 자동도 선택할 수 있습니다.')
            self.terminal_model.setFocus();return
        self.start_analysis()

    def start_analysis(self):
        if not self.doc or self.processing or (self.analysis and self.analysis.isRunning()):return
        try:config=self.selected_config()
        except ValueError as error:self.message(str(error));return
        if config['backend']=='terminal':self.start_terminal_export(config);return
        target=dict(backend=config['backend'],model=config['model'],thinking_level=config['thinking'],prompt_version=PROMPT_VERSION,sampling_fps=config['rate'])
        total=sampling_count(self.doc.duration,config['rate'],self.doc.fps,self.doc.frame_count)
        remaining=total-len(self.doc.cached_samples(target))
        if remaining<=0:
            self.activate_config(config);self.message('이 설정의 모든 프레임 결과가 있습니다. AI 초안 적용 또는 기존 구간 검수를 진행하세요. API는 호출하지 않았습니다.');return
        key=read_key(self.settings.value('env_file',str(APPDIR/'.env')))
        if not key:self.message('설정에서 Gemini API 키 또는 비공개 .env를 지정하세요.');self.preferences();return
        if QMessageBox.question(self,'AI 구간 초안',f'{config["rate"]:g} fps · 전체 {total:,}장 중 미완료 {remaining:,}장을 Gemini로 전송합니다.\n설정이 다른 캐시는 이력으로 보존합니다. 완료 시 현재 구간을 새 초안으로 바꾸며 실행 취소할 수 있습니다. 시작할까요?')!=QMessageBox.StandardButton.Yes:return
        self.activate_config(config)
        self.player.pause();self.analysis=Analysis(self.file,self.doc.duration,self.doc.samples,key,self.journal,self.doc.sampling_fps,self.doc.fps,self.doc.frame_count)
        self.analysis.sample.connect(self.sample_received);self.analysis.progress.connect(self.analysis_progress);self.analysis.attempted.connect(self.count_call)
        self.analysis.failed.connect(self.message);self.analysis.complete.connect(self.analysis_complete)
        self.lock_analysis_controls(True);self.analysis.start()

    def start_terminal_export(self,config):
        target=dict(backend='terminal',model=config['model'],thinking_level=config['thinking'],prompt_version=PROMPT_VERSION,sampling_fps=config['rate'])
        remaining=sampling_count(self.doc.duration,config['rate'],self.doc.fps,self.doc.frame_count)-len(self.doc.cached_samples(target))
        if remaining<=0:self.activate_config(config);self.message('이 설정의 모든 프레임 결과가 있습니다. AI 초안을 적용해 검수하세요.');return
        if QMessageBox.question(self,'개인 구독 AI 요청 내보내기',f'{config["rate"]:g} fps · AI 응답이 없는 {remaining:,}장을 요청합니다.\n선호 모델: {preference_name(config["model"])}\n기존 요청·프레임을 재사용하고 없거나 손상된 프레임만 추출합니다.\n각자 구독 중인 AI 터미널에서 처리한 뒤 AI 응답 가져오기를 누르세요. 요청을 준비할까요?')!=QMessageBox.StandardButton.Yes:return
        self.activate_config(config);self.analysis=TerminalWork('export',self.file,self.doc.to_dict())
        self.analysis.progress.connect(self.terminal_export_progress);self.analysis.failed.connect(self.message)
        self.analysis.result.connect(self.terminal_export_ready);self.analysis.ended.connect(lambda:self.lock_analysis_controls(False))
        self.lock_analysis_controls(True);self.analysis.start()

    def terminal_export_progress(self,n,total):
        self.progress.setValue(round(n/max(1,total)*100));self.ai_status.setText(f'요청 준비 {n:,} / {total:,}장 · 기존 프레임 재사용 / 누락·손상만 추출')

    def terminal_export_ready(self,record):
        if not any(b['batch_id']==record['batch_id'] for b in self.doc.terminal_batches):self.doc.terminal_batches.append(record)
        self.journal.write('terminal_request_exported',record,record['batch_id']);self.save()
        folder=self.file.parent/Path(record['request_path']).parent
        summary=f'프레임 {record.get("reused_frames",0):,}장 재사용 / {record.get("extracted_frames",record["exported_samples"]):,}장 새 추출'
        layout_note='모델 선택은 요청문에 담기며, 실제 모델 이름이 달라도 응답을 가져올 수 있습니다.'
        self.ai_status.setText(('기존 요청 다시 열기 · ' if record.get('reused_request') else '요청 준비 완료 · ')+summary)
        dlg=QDialog(self);dlg.setWindowTitle('개인 구독 AI에 전달할 요청');dlg.resize(740,360);layout=QVBoxLayout(dlg)
        prompt=f'Open and follow the instructions in "{folder / "INSTRUCTIONS.md"}". Process the exact frame requests using the declared model and write responses.jsonl in that folder. If responses.jsonl already exists, preserve it, skip completed sample_index values, and append only missing responses. Keep progress in the response file; do not modify the original request or labeling project.'
        layout.addWidget(QLabel(summary))
        layout.addWidget(QLabel(layout_note))
        layout.addWidget(QLabel('아래 요청문을 각자 구독 중인 AI 터미널에 붙여넣으세요. 완료 후 AI 응답 가져오기를 누릅니다.'))
        text=QTextEdit();text.setReadOnly(True);text.setPlainText(prompt);layout.addWidget(text)
        buttons=QHBoxLayout();copy_button=QPushButton('터미널 요청문 복사');copy_button.clicked.connect(lambda:QApplication.clipboard().setText(prompt));buttons.addWidget(copy_button)
        close=QPushButton('닫기');close.clicked.connect(dlg.accept);buttons.addWidget(close);layout.addLayout(buttons)
        if record.get('export_error'):layout.addWidget(QLabel('일부 프레임만 내보냈습니다: '+record['export_error']))
        dlg.exec()

    def start_terminal_import(self):
        if not self.doc or self.processing or (self.analysis and self.analysis.isRunning()):return
        try:config=self.selected_config()
        except ValueError as error:self.message(str(error));return
        if config['backend']!='terminal':return
        file,_=QFileDialog.getOpenFileName(self,'터미널 응답 가져오기',str(self.file.parent),'Responses (*.jsonl *.json)')
        if not file:return
        try:
            scratch=Document(self.doc.duration,self.doc.fps,self.doc.sha,self.doc.frame_count)
            scratch.restore(self.doc.to_dict());scratch.configure_analysis(**config)
        except ValueError as error:self.message(str(error));return
        self.pending_import_config=config;self.analysis=TerminalWork('import',self.file,scratch.to_dict(),file)
        self.analysis.progress.connect(self.analysis_progress);self.analysis.failed.connect(self.message)
        self.analysis.result.connect(self.terminal_import_ready);self.analysis.ended.connect(lambda:self.lock_analysis_controls(False))
        self.lock_analysis_controls(True);self.analysis.start()

    def terminal_import_ready(self,result):
        self.activate_config(self.pending_import_config)
        record=next(b for b in self.doc.terminal_batches if b['batch_id']==result['batch_id'])
        imports=record.setdefault('imported_response_hashes',[])
        updates=result.pop('updates')
        if result['response_sha256'] in imports:
            self.ai_status.setText('이미 가져온 응답 파일입니다. 기존 결과를 유지했습니다.');return
        if result['response_sha256'] not in imports:
            event=self.journal.write('terminal_response_imported',dict(result,accepted_samples=len(updates)),result['batch_id'])
            for sample in updates.values():sample['response_event_id']=event['event_id']
            self.doc.samples.update(updates);imports.append(result['response_sha256'])
        self.doc.ai_segments=self.doc.merge_samples();self.refresh();self.save()
        models=', '.join(sorted({s['model'] for s in self.doc.samples.values() if s.get('model')})) or '미상'
        self.ai_status.setText(f'터미널 응답 {len(updates):,}장 추가 / {len(self.doc.samples):,} / {self.doc.sample_count():,}장 완료 · 보고된 실제 모델: {models} · AI 초안 적용 후 검수하세요')

    def apply_ai_draft(self):
        if not self.doc or self.processing:return
        try:cfg=self.selected_config()
        except ValueError as error:self.message(str(error));return
        target=dict(backend=cfg['backend'],model=cfg['model'],thinking_level=cfg['thinking'],prompt_version=PROMPT_VERSION,sampling_fps=cfg['rate'])
        total=sampling_count(self.doc.duration,cfg['rate'],self.doc.fps,self.doc.frame_count)
        if len(self.doc.cached_samples(target))!=total:self.message('아직 미완료 프레임이 있습니다. 분석 또는 응답 가져오기를 이어서 진행하세요.');return
        if QMessageBox.question(self,'AI 초안 적용',f'{cfg["rate"]:g} fps · {cfg["model"]} 결과로 현재 편집 구간을 바꾸고 모두 검수 대기로 표시합니다. 실행 취소할 수 있습니다. 적용할까요?')!=QMessageBox.StandardButton.Yes:return
        self.activate_config(cfg)
        self.doc.apply_ai();self.refresh();self.save()
    def count_call(self):self.doc.calls+=1
    def sample_received(self,second,data):
        self.doc.samples[str(second)]=data;self.doc.ai_segments=self.doc.merge_samples();self.timeline.update();self.update_sampling_info();self.save()
    def analysis_progress(self,n,total):self.progress.setValue(round(n/max(1,total)*100));self.ai_status.setText(f'{n:,} / {total:,} 프레임 처리')
    def analysis_complete(self,finished):
        self.lock_analysis_controls(False)
        if finished:self.doc.apply_ai();self.refresh();self.save();self.ai_status.setText('AI 초안 생성 완료 · 왼쪽 목록에서 검수하세요')
        else:self.ai_status.setText('분석 중단 · 완료한 프레임은 보관됨 · 같은 FPS·모델로 이어서 분석')
        self.save()
    def cancel_analysis(self):
        if self.analysis:self.analysis.cancel.set();self.ai_status.setText('현재 요청이 끝나면 중단합니다…')
    def fit_timeline(self):
        if not self.doc:return
        self.timeline.scale=max(1,(self.scroll.viewport().width()-110)/self.doc.duration)*self.zoom.value()
        self.timeline.resize(max(self.scroll.viewport().width()-2,math.ceil(self.doc.duration*self.timeline.scale)+125),235);self.timeline.update()
    def resizeEvent(self,event):super().resizeEvent(event);self.fit_timeline()
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls():event.acceptProposedAction()
    def dropEvent(self,event):
        paths=[Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:self.open_video(paths[0]);event.acceptProposedAction()
    def closeEvent(self,event):
        if (self.analysis and self.analysis.isRunning()) or (self.probe and self.probe.isRunning()):self.message('분석 / 영상 읽기가 끝난 뒤 앱을 닫으세요. AI 분석은 중단 버튼으로 멈출 수 있습니다.');event.ignore();return
        self.save();event.accept()


def main():
    if '--self-check' in sys.argv:
        os.environ['QT_QPA_PLATFORM']='offscreen'
        app=QApplication(sys.argv);index=sys.argv.index('--self-check');output=Path(sys.argv[index+1]);file=Path(sys.argv[index+2])
        result=dict(qt=qVersion(),native_executable=bool(getattr(sys,'frozen',False)),video_frame_decoded=False)
        try:
            import ssl
            ssl.create_default_context()
            result['https_ready']=True
        except (ImportError, OSError) as error:
            result.update(https_ready=False,https_error=str(error))
        player=QMediaPlayer();sink=QVideoSink();player.setVideoSink(sink);loop=QEventLoop()
        def frame_ready(frame):
            if frame.isValid():result.update(video_frame_decoded=True,width=frame.width(),height=frame.height());loop.quit()
        sink.videoFrameChanged.connect(frame_ready);player.errorOccurred.connect(lambda *a:loop.quit())
        player.setSource(QUrl.fromLocalFile(str(file)));player.play();QTimer.singleShot(15000,loop.quit);loop.exec();player.stop()
        doc=Document(10,30,'f'*64);doc.segments=[segment(0,5,'test'),segment(5,10,'test')];doc.checkpoint();doc.boundary(0,'end',6)
        result['rolling_boundary_ok']=doc.segments[1]['start_s']==6;doc.undo();result['undo_ok']=doc.segments[0]['end_s']==5
        result['decoder_error']=player.errorString();atomic_json(output,result)
        return 0 if result['video_frame_decoded'] and result['rolling_boundary_ok'] and result['undo_ok'] and result['https_ready'] else 1
    app=QApplication(sys.argv);app.setApplicationName('Labeling Studio')
    lock=QLockFile(str(APPDIR/'studio.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(100):QMessageBox.information(None,'Labeling Studio','이미 열려 있는 Labeling Studio 창을 사용하세요.');return 0
    window=Studio();window.show()
    if len(sys.argv)>1 and Path(sys.argv[1]).is_file():window.open_video(Path(sys.argv[1]).resolve())
    return app.exec()


if __name__=='__main__':sys.exit(main())
