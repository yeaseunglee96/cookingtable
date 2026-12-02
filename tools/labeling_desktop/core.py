"""Timeline state and human review provenance, independent of Qt."""
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import uuid
from policy import POLICY_VERSION
from grouping import GROUPING_VERSION, propose as propose_groups
from sampling import count as sample_count, time_at, context as analysis_context, validate_rate

MODEL = 'gemini-3.8-flash'
THINKING = 'medium'
PROMPT_VERSION = 'cooking-recipe-stage-events-en-v4'
OUTPUT_LANGUAGE = 'en'
UNLABELED = 'Unlabeled'
ANALYSIS_PENDING = 'Analysis pending'
EMPTY_LABELS = ('', '미입력', '분석 대기', UNLABELED, ANALYSIS_PENDING)


def hash_file(file):
    with Path(file).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate(segments, duration):
    last = 0.0; ids = set()
    for s in segments:
        a, b = s['start_s'], s['end_s']
        if type(a) not in (int, float) or type(b) not in (int, float) or not math.isfinite(a + b) or not 0 <= a < b <= duration + .001 or a < last - .00001:
            raise ValueError('구간이 겹치거나 영상 범위를 벗어납니다.')
        if not isinstance(s['id'], str) or s['id'] in ids or not isinstance(s['label'], str):
            raise ValueError('구간 ID 또는 라벨이 올바르지 않습니다.')
        if len(s['label'])>2000:
            raise ValueError('라벨은 2000자 이내여야 합니다.')
        ids.add(s['id']); last = b


def segment(a, b, label='', reviewed=False, **extra):
    return dict(id=str(uuid.uuid4()), start_s=float(a), end_s=float(b), label=label,
                reviewed=reviewed, **extra)


def merge_samples(samples, duration, sampling_fps=1, source_fps=None, frame_count=None):
    """Merge adjacent equal labels; legacy uncertainty flags do not split actions."""
    result = []
    for index in range(sample_count(duration, sampling_fps, source_fps, frame_count)):
        item = samples.get(str(index))
        label = item['label'] if item else ANALYSIS_PENDING
        start = time_at(index, sampling_fps)
        end = min(time_at(index + 1, sampling_fps), duration)
        if result and result[-1]['label'] == label:
            result[-1]['end_s'] = end
        else:
            result.append(segment(start, end, label, ai_origin=True))
    return result


class Document:
    def __init__(self, duration, fps, sha, frame_count=None):
        self.duration = float(duration); self.fps = float(fps); self.sha = sha
        self.segments = []; self.ai_segments = []; self.samples = {}
        self.analysis_history = []; self.annotation_source = None; self.translation_history = []
        self.author = ''; self.completed = False; self.calls = 0
        self.frame_count = int(frame_count or round(self.duration * self.fps))
        self.sampling_fps = min(1, self.fps); self.backend = 'gemini-api'
        self.analysis_model = MODEL; self.analysis_thinking = THINKING; self.terminal_batches = []
        self.undo_stack = []; self.redo_stack = []

    def snapshot(self):
        return copy.deepcopy(self.segments), self.completed, copy.deepcopy(self.annotation_source)

    def checkpoint(self):
        self.undo_stack.append(self.snapshot()); self.undo_stack = self.undo_stack[-100:]
        self.redo_stack.clear(); self.completed = False

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.snapshot()); self.segments, self.completed, self.annotation_source = self.undo_stack.pop()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.snapshot()); self.segments, self.completed, self.annotation_source = self.redo_stack.pop()

    def boundary(self, index, edge, value):
        if not math.isfinite(value): raise ValueError('올바른 시간을 입력하세요.')
        rows = self.segments; s = rows[index]; step = min(1 / self.fps, (s['end_s'] - s['start_s']) / 2)
        if edge == 'end':
            connected = index + 1 < len(rows) and abs(rows[index + 1]['start_s'] - s['end_s']) < .001
            limit = rows[index + 1]['end_s'] - step if connected else (rows[index + 1]['start_s'] if index + 1 < len(rows) else self.duration)
            new_value = min(max(value, s['start_s'] + step), limit)
            if math.isclose(new_value, s['end_s'], rel_tol=0, abs_tol=1e-9): return
            s['end_s'] = new_value
            if connected: rows[index + 1]['start_s'] = s['end_s']; rows[index + 1]['reviewed'] = False
        else:
            connected = index > 0 and abs(rows[index - 1]['end_s'] - s['start_s']) < .001
            limit = rows[index - 1]['start_s'] + step if connected else (rows[index - 1]['end_s'] if index > 0 else 0)
            new_value = max(min(value, s['end_s'] - step), limit)
            if math.isclose(new_value, s['start_s'], rel_tol=0, abs_tol=1e-9): return
            s['start_s'] = new_value
            if connected: rows[index - 1]['end_s'] = s['start_s']; rows[index - 1]['reviewed'] = False
        s['reviewed'] = False; self.completed = False
        validate(rows, self.duration)

    def split(self, index, time):
        s = self.segments[index]
        if not s['start_s'] < time < s['end_s']: raise ValueError('구간 안에서 나누세요.')
        self.checkpoint(); right = copy.deepcopy(s); right.update(id=str(uuid.uuid4()), start_s=time, reviewed=False)
        s.update(end_s=time, reviewed=False); self.segments.insert(index + 1, right)

    def apply_ai(self):
        self.checkpoint(); self.ai_segments = self.merge_samples()
        self.segments = copy.deepcopy(self.ai_segments)
        self.annotation_source = dict(self.analysis_config(), annotator_type='human_reviewed_ai',
                                     output_language=OUTPUT_LANGUAGE, annotation_policy=POLICY_VERSION)

    def analysis_config(self):
        return dict(backend=self.backend, model=self.analysis_model, thinking_level=self.analysis_thinking,
                    prompt_version=PROMPT_VERSION, sampling_fps=self.sampling_fps)

    def sample_count(self):
        return sample_count(self.duration, self.sampling_fps, self.fps, self.frame_count)

    def cached_samples(self, config):
        if analysis_context(config) == analysis_context(self.analysis_config()): return self.samples
        cached = next((r for r in reversed(self.analysis_history) if analysis_context(r) == analysis_context(config)), None)
        return (cached.get('samples') or {}) if cached else {}

    def merge_samples(self):
        return merge_samples(self.samples, self.duration, self.sampling_fps, self.fps, self.frame_count)

    def archive_analysis(self, data=None):
        data = data or self.to_dict()
        if data.get('samples') or data.get('ai_segments'):
            self.analysis_history.append(copy.deepcopy({key: data.get(key) for key in (
                'backend', 'model', 'thinking_level', 'prompt_version', 'model_calls', 'sampling_fps',
                'samples', 'ai_segments', 'segments', 'author', 'completed', 'annotation_source',
                'output_language', 'analysis_policy')}))
            # Missing fields in old projects retain their original API/1fps meaning.
            self.analysis_history[-1]['backend'] = data.get('backend', 'gemini-api')
            self.analysis_history[-1]['sampling_fps'] = data.get('sampling_fps', 1)

    def configure_analysis(self, rate, backend='gemini-api', model=MODEL, thinking=THINKING):
        rate = validate_rate(rate, self.fps)
        if backend not in ('gemini-api', 'terminal') or not isinstance(model, str) or not model.strip():
            raise ValueError('분석 방식과 실제 사용할 모델명을 지정하세요.')
        if backend == 'gemini-api' and (model != MODEL or thinking != THINKING):
            raise ValueError('API 분석 모델·thinking 설정이 다릅니다.')
        target = dict(backend=backend, model=model.strip(), thinking_level=thinking,
                      prompt_version=PROMPT_VERSION, sampling_fps=rate)
        if analysis_context(target) == analysis_context(self.analysis_config()): return
        self.archive_analysis()
        self.sampling_fps = rate; self.backend = backend; self.analysis_model = model.strip(); self.analysis_thinking = thinking
        cached = next((r for r in reversed(self.analysis_history) if analysis_context(r) == analysis_context(target)), None)
        self.samples = copy.deepcopy(cached.get('samples') or {}) if cached else {}
        self.ai_segments = self.merge_samples() if self.samples else []

    def adopt_policy(self):
        """Explicit human action: retain intervals but require review under the new convention."""
        self.checkpoint()
        self.annotation_source = dict(self.annotation_source or dict(annotator_type='human'), annotation_policy=POLICY_VERSION)
        for row in self.segments: row['reviewed'] = False

    def group_stages(self, selections):
        """Apply selected, still-current suggestions; preserve originals in each new segment."""
        if not selections: return 0
        available={tuple(p['source_ids']):p for p in propose_groups(self.segments)}
        chosen={};used=set()
        for selection in selections:
            ids=tuple(selection['source_ids']);current=available.get(ids)
            if not current or selection['source_segments']!=current['source_segments']:
                raise ValueError('구간이 변경되었습니다. 묶기 미리보기를 다시 여세요.')
            label=selection['label'].strip()
            if not label or len(label)>2000: raise ValueError('묶은 단계명을 1~2000자로 입력하세요.')
            if used.intersection(ids): raise ValueError('중복 선택한 묶음이 있습니다.')
            used.update(ids);chosen[ids[0]]=dict(current,label=label)
        rows=[];count=0;i=0
        while i<len(self.segments):
            original=self.segments[i];choice=chosen.get(original['id'])
            if choice:
                rows.append(segment(choice['start_s'],choice['end_s'],choice['label'],False,
                    ai_origin=all(s.get('ai_origin') for s in choice['source_segments']),
                    grouping_provenance=dict(version=GROUPING_VERSION,annotation_policy=POLICY_VERSION,
                        reason=choice['reason'],source_segments=copy.deepcopy(choice['source_segments']))))
                i+=len(choice['source_ids']);count+=1
            else: rows.append(copy.deepcopy(original));i+=1
        validate(rows,self.duration)
        self.checkpoint();self.segments=rows
        return count

    def to_dict(self):
        return dict(format_version=1, sha256=self.sha, duration_s=self.duration, fps=self.fps,
                    author=self.author, completed=self.completed, segments=self.segments,
                    ai_segments=self.ai_segments, samples=self.samples, model=self.analysis_model, thinking_level=self.analysis_thinking,
                    prompt_version=PROMPT_VERSION, model_calls=self.calls,
                    analysis_history=self.analysis_history, annotation_source=self.annotation_source,
                    output_language=OUTPUT_LANGUAGE, translation_history=self.translation_history,
                    analysis_policy=POLICY_VERSION, sampling_fps=self.sampling_fps, backend=self.backend,
                    frame_count=self.frame_count, terminal_batches=self.terminal_batches)

    def restore(self, data):
        if data['sha256'] != self.sha: raise ValueError('영상 SHA256이 다릅니다.')
        validate(data['segments'], self.duration)
        self.segments = copy.deepcopy(data['segments']); self.ai_segments = copy.deepcopy(data.get('ai_segments', []))
        self.analysis_history = copy.deepcopy(data.get('analysis_history', []))
        self.annotation_source = copy.deepcopy(data.get('annotation_source'))
        self.translation_history = copy.deepcopy(data.get('translation_history', []))
        self.terminal_batches = copy.deepcopy(data.get('terminal_batches', []))
        self.sampling_fps = validate_rate(data.get('sampling_fps', 1), self.fps)
        self.backend = data.get('backend', 'gemini-api')
        if self.backend not in ('gemini-api', 'terminal'): raise ValueError('알 수 없는 분석 방식입니다.')
        self.analysis_model = data.get('model') if self.backend == 'terminal' else MODEL
        self.analysis_thinking = data.get('thinking_level') if self.backend == 'terminal' else THINKING
        if self.annotation_source is None and (data.get('samples') or data.get('ai_segments')):
            self.annotation_source = dict(annotator_type='human_reviewed_ai', model=data.get('model'),
                thinking_level=data.get('thinking_level'), prompt_version=data.get('prompt_version'))
        # Reuse only results generated by the same model and prompt.
        self.samples = {}
        if analysis_context(data) == analysis_context(self.analysis_config()):
            self.samples = copy.deepcopy(data.get('samples', {}))
        elif data.get('samples') or data.get('ai_segments'):
            self.archive_analysis(data)
        self.author = data.get('author', ''); self.completed = data.get('completed', False); self.calls = data.get('model_calls', 0)

    def import_csv(self, file):
        with Path(file).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != ['start_s', 'end_s', 'label']: raise ValueError('CSV 헤더는 start_s,end_s,label이어야 합니다.')
            rows = [segment(float(r['start_s']), float(r['end_s']), r['label']) for r in reader]
        validate(rows, self.duration); self.checkpoint(); self.segments = rows
        self.annotation_source = dict(annotator_type='human')

    def export_csv(self, file):
        validate(self.segments, self.duration)
        if not self.author.strip(): raise ValueError('작성자 이름을 입력하세요.')
        if not self.segments or any(s.get('reviewed') is not True for s in self.segments): raise ValueError('모든 구간을 사람이 검수한 뒤 제출하세요.')
        with Path(file).open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n'); writer.writerow(['start_s', 'end_s', 'label'])
            for s in self.segments: writer.writerow([f"{s['start_s']:.3f}", f"{s['end_s']:.3f}", s['label']])

    def submission(self, meta):
        validate(self.segments,self.duration)
        if not self.segments or any(s.get('reviewed') is not True for s in self.segments): raise ValueError('미검수 구간이 있습니다. 왼쪽 목록에서 하나씩 검수하세요.')
        if not self.author.strip(): raise ValueError('작성자 이름을 입력하세요.')
        if any(s['label'].strip() in EMPTY_LABELS for s in self.segments):raise ValueError('미입력 또는 분석 대기 라벨이 남아 있습니다.')
        # Cached/imported observations alone do not change the source of human edits.
        # apply_ai() explicitly sets AI provenance; restore() handles old AI projects.
        source = self.annotation_source or dict(annotator_type='human')
        evidence = self.samples if source.get('annotator_type') == 'human_reviewed_ai' else {}
        if source.get('annotator_type') == 'human_reviewed_ai' and analysis_context(source) != analysis_context(self.analysis_config()):
            evidence = next((r.get('samples', {}) for r in reversed(self.analysis_history)
                             if analysis_context(r) == analysis_context(source)), {})
        return dict(tool='robotable-labeling-desktop', schema_version=1,
            provenance=dict(annotator_type=source['annotator_type'], model_calls=self.calls,
                            model=source.get('model'), thinking_level=source.get('thinking_level'),
                            human_reviewed=True, boundary_convention='[start_s,end_s)',
                            sample_interval_s=1 / source.get('sampling_fps', 1), prompt_version=source.get('prompt_version'),
                            sampling_fps=source.get('sampling_fps', 1), backend=source.get('backend', 'gemini-api'),
                            annotation_policy=source.get('annotation_policy'),
                            ai_evidence=copy.deepcopy(evidence), analysis_history=copy.deepcopy(self.analysis_history),
                            requested_model=source.get('model') if source.get('backend')=='terminal' else None,
                            reported_models=sorted({s['model'] for s in evidence.values() if s.get('model')}),
                            output_language=source.get('output_language'), translation_id=source.get('translation_id'),
                            translation_history=copy.deepcopy(self.translation_history)),
            videos=[{**meta, 'sha256': self.sha, 'nominal_fps': self.fps,
                'annotation': dict(author=self.author.strip(), completed=self.completed, segments=self.segments)}])


def atomic_json(file, data):
    file = Path(file); file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix('.tmp'); temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8'); temporary.replace(file)
