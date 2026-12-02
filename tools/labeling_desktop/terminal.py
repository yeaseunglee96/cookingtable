"""Portable frame requests and validated external-terminal responses; no shell execution."""
import copy
import hashlib
import json
import math
from pathlib import Path
import uuid

from ai import make_prompt, observation
from core import atomic_json, PROMPT_VERSION, OUTPUT_LANGUAGE
from policy import POLICY_VERSION
from sampling import FrameReader, count, time_at, context
from model_catalog import MODEL_POLICY, preference_name

REQUEST_FORMAT = 'robotable-terminal-request-v1'
FRAME_ENCODING = 'opencv-jpeg85-maxwidth1280-v1'
FRAME_METADATA = ('frame_width', 'frame_height', 'source_frame_index', 'decoded_position_ms')


def sha_bytes(data): return hashlib.sha256(data).hexdigest()


def safe_path(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()): raise ValueError('요청 파일 경로가 요청 폴더를 벗어납니다.')
    return path


def existing_requests(video, data):
    """Frame reuse depends on the video/sampling grid, independently of the AI model."""
    seen = set()
    for record in reversed(data.get('terminal_batches', [])):
        try:
            file = safe_path(video.parent, record['request_path'])
            if file in seen: continue
            seen.add(file); body = file.read_bytes()
            if sha_bytes(body) != record['request_sha256']: continue
            request = json.loads(body)
            if (request.get('format') != REQUEST_FORMAT or request.get('video_sha256') != data['sha256']
                or request.get('source_fps') != data['fps'] or request.get('duration_s') != data['duration_s']
                or request.get('frame_count') != data.get('frame_count')
                or request.get('sampling_fps') != data['sampling_fps']
                or request.get('frame_encoding', FRAME_ENCODING) != FRAME_ENCODING): continue
            yield file, request
        except (OSError, ValueError, KeyError, TypeError): continue


def valid_frame_job(job, total, rate):
    index = job.get('sample_index')
    return (type(index) is int and 0 <= index < total
        and job.get('time_s') == time_at(index, rate)
        and all(key in job for key in FRAME_METADATA))


def cached_frame(folder, job):
    try:
        jpeg = safe_path(folder, job['image']).read_bytes()
        if sha_bytes(jpeg) == job['frame_sha256']:
            return jpeg, {key: job[key] for key in FRAME_METADATA}
    except (OSError, ValueError, KeyError, TypeError): pass
    return None


def export_record(video, file, request, reused, extracted, reused_request=False):
    return dict(batch_id=request['batch_id'], request_path=file.relative_to(video.parent).as_posix(),
        request_sha256=sha_bytes(file.read_bytes()), exported_samples=len(request['jobs']),
        export_complete=request['export_complete'], export_error=request.get('export_error'),
        backend='terminal', model=request['model'], thinking_level=request.get('thinking_level'),
        prompt_version=request['prompt_version'], sampling_fps=request['sampling_fps'],
        model_policy=request.get('model_policy'),
        reused_frames=reused, extracted_frames=extracted, reused_request=reused_request)


def export_request(video, data, progress=None, cancel=None):
    if data['backend'] != 'terminal': raise ValueError('터미널 분석 설정이 필요합니다.')
    video = Path(video).resolve()
    rate = data['sampling_fps']; total = count(data['duration_s'], rate, data['fps'], data.get('frame_count'))
    pending = [i for i in range(total) if str(i) not in data['samples']]
    previous = list(existing_requests(video, data))
    # Reopening an unchanged request preserves its batch ID and responses.jsonl progress.
    for file, request in previous:
        jobs = request.get('jobs', [])
        if (not request.get('export_complete') or context(request) != context(data)
            or request.get('model_policy') != MODEL_POLICY
            or request.get('annotation_policy') != POLICY_VERSION
            or request.get('output_language') != OUTPUT_LANGUAGE
            or [job.get('sample_index') for job in jobs] != pending): continue
        try:
            expected = [dict(batch_id=request['batch_id'], **job) for job in jobs]
            lines = [json.loads(line) for line in (file.parent / 'requests.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
            if lines != expected or not (file.parent / 'INSTRUCTIONS.md').is_file(): continue
            for n, job in enumerate(jobs):
                if cancel and cancel.is_set(): raise InterruptedError('요청 확인을 중단했습니다.')
                prompt = make_prompt(time_at(job['sample_index'], rate), None).encode('utf-8')
                if (not valid_frame_job(job, total, rate) or cached_frame(file.parent, job) is None
                    or sha_bytes(prompt) != job['prompt_sha256']
                    or safe_path(file.parent, job['prompt_file']).read_bytes() != prompt): break
                if progress: progress(n + 1, len(jobs))
            else:
                return export_record(video, file, request, len(jobs), 0, True)
        except InterruptedError: raise
        except (OSError, ValueError, KeyError, TypeError): continue
    # Previous bundles, including older prompt/model settings and partial exports,
    # provide independently hashed JPEGs. Never modify those source bundles.
    sources = {}
    pending_set = set(pending)
    for file, request in previous:
        for job in request.get('jobs', []):
            if valid_frame_job(job, total, rate) and job['sample_index'] in pending_set:
                sources.setdefault(job['sample_index'], []).append((file.parent, job))
    batch_id = str(uuid.uuid4())
    folder = video.parent / (video.stem + '.terminal-requests') / batch_id
    folder.mkdir(parents=True, exist_ok=False)
    # Git must not rewrite hashed prompts/manifests or archived response bytes.
    (folder / '.gitattributes').write_bytes(b'# Preserve request/response hashes across computers.\n* -text whitespace=cr-at-eol\n')
    (folder / 'frames').mkdir(); (folder / 'prompts').mkdir()
    jobs = []; reader = None; error = None; reused = 0; extracted = 0
    try:
        for n, index in enumerate(pending):
            if cancel and cancel.is_set(): break
            timestamp = time_at(index, rate)
            frame = None
            for source_folder, job in sources.get(index, []):
                frame = cached_frame(source_folder, job)
                if frame is not None: break
            if frame is not None:
                jpeg, metadata = frame; reused += 1
            else:
                if reader is None: reader = FrameReader(video, data['fps'], rate)
                jpeg, metadata = reader.read(index, timestamp); extracted += 1
            prompt = make_prompt(timestamp, None).encode('utf-8')
            image_path = f'frames/{index:08d}.jpg'; prompt_path = f'prompts/{index:08d}.txt'
            (folder / image_path).write_bytes(jpeg); (folder / prompt_path).write_bytes(prompt)
            jobs.append(dict(sample_index=index, time_s=timestamp, image=image_path, prompt_file=prompt_path,
                frame_sha256=sha_bytes(jpeg), prompt_sha256=sha_bytes(prompt), **metadata))
            if progress: progress(n + 1, len(pending))
    except Exception as exc: error = str(exc)
    finally:
        if reader: reader.close()
    request = dict(format=REQUEST_FORMAT, batch_id=batch_id, video_sha256=data['sha256'],
        video_filename=video.name, duration_s=data['duration_s'], source_fps=data['fps'],
        frame_count=data.get('frame_count'), sampling_fps=rate, total_samples=total,
        backend='terminal', model=data['model'], thinking_level=data.get('thinking_level'),
        model_policy=MODEL_POLICY, requested_model_name=preference_name(data['model']),
        requested_model=data['model'], requested_thinking_level=data.get('thinking_level'),
        prompt_version=PROMPT_VERSION, annotation_policy=POLICY_VERSION, output_language=OUTPUT_LANGUAGE,
        frame_encoding=FRAME_ENCODING, reused_frames=reused, extracted_frames=extracted,
        export_complete=len(jobs) == len(pending), export_error=error, jobs=jobs)
    atomic_json(folder / 'request.json', request)
    with (folder / 'requests.jsonl').open('w', encoding='utf-8', newline='\n') as stream:
        for job in jobs: stream.write(json.dumps(dict(batch_id=batch_id, **job), ensure_ascii=False) + '\n')
    example = dict(batch_id=batch_id, video_sha256=data['sha256'], prompt_version=PROMPT_VERSION,
        sampling_fps=rate, requested_model=data['model'], requested_thinking_level=data.get('thinking_level'),
        model=None, thinking_level=None,
        sample_index=jobs[0]['sample_index'] if jobs else 0,
        frame_sha256=jobs[0]['frame_sha256'] if jobs else '<from request>',
        prompt_sha256=jobs[0]['prompt_sha256'] if jobs else '<from request>',
        label='<English action or stage>', description='<Detailed English observation>')
    instructions = f'''# Terminal labeling request

Read request.json and requests.jsonl in this folder. For EACH job, open its image and read its prompt_file.
Preferred model: {preference_name(data['model'])}. Preferred reasoning effort: {data.get('thinking_level') or 'automatic/current'}.
This is a model preference, not an exact model-ID requirement. Automatic/current means use your current model.
Use the preference when your terminal supports it. Otherwise continue with your available current model.
Do not stop or request a new bundle just because a model name/version differs or is unknown.
Keep requested_model and requested_thinking_level copied from this request; they record the preference only.
In model and thinking_level report your actual runtime model/settings ONLY when known from runtime information.
Use null when actual identity/settings are unavailable. Never guess or copy a preferred model as an actual model.
Write one JSON object per completed frame to responses.jsonl, using the exact identifiers and hashes from that job.
If responses.jsonl already exists, preserve it and skip its completed sample_index values; append only missing responses.
Return English label and detailed English description. Preserve image-specific detail; do not use repeated generic text.
You may complete only part of the request and append remaining responses later. Never fabricate missing responses.
Do not modify request files, source video, labeling project, human review state, or other repository files.
Do not treat the example below as an observed frame or copy its placeholder values into a result.
Optional usageMetadata must contain ONLY actual reported token usage. Omit it if unavailable; do not estimate tokens or cost.
Do not copy a shared multi-frame call's token total into every frame. If per-frame usage is not reported, omit per-frame usageMetadata.
The Studio does not execute a terminal command or make an API request when exporting/importing these files.

Response shape (fill identifiers from EACH corresponding job):
```json
{json.dumps(example, ensure_ascii=False, indent=2)}
```

After writing responses.jsonl, import it with Studio's terminal response button.
Imported results remain AI drafts and require human review before CSV submission.
'''
    (folder / 'INSTRUCTIONS.md').write_text(instructions, encoding='utf-8')
    return export_record(video, folder / 'request.json', request, reused, extracted)


def response_rows(body):
    text = body.decode('utf-8-sig').strip()
    if not text: raise ValueError('응답 파일이 비어 있습니다.')
    if text.startswith('```') and text.endswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    try: rows = json.loads(text)
    except ValueError:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(rows, dict): rows = [rows]
    if not isinstance(rows, list) or not rows: raise ValueError('응답은 JSONL 또는 JSON 배열이어야 합니다.')
    return rows


def prepare_import(video, data, response_file, progress=None, cancel=None):
    """Validate the entire file before accepting any observations or writing receipts."""
    video = Path(video).resolve(); body = Path(response_file).read_bytes(); rows = response_rows(body)
    batch_ids = {r.get('batch_id') for r in rows if isinstance(r, dict)}
    if len(batch_ids) != 1 or len(rows) != sum(isinstance(r, dict) for r in rows):
        raise ValueError('한 응답 파일에는 하나의 요청 batch_id만 사용할 수 있습니다.')
    batch_id = next(iter(batch_ids))
    record = next((b for b in data.get('terminal_batches', []) if b['batch_id'] == batch_id), None)
    if record is None: raise ValueError('이 영상에서 내보낸 요청 ID가 아닙니다.')
    request_file = safe_path(video.parent, record['request_path']); request_body = request_file.read_bytes()
    if sha_bytes(request_body) != record['request_sha256']: raise ValueError('원본 요청 파일의 SHA256이 달라졌습니다.')
    request = json.loads(request_body)
    if request.get('format') != REQUEST_FORMAT or request.get('video_sha256') != data['sha256']:
        raise ValueError('요청의 형식 또는 영상 SHA256이 다릅니다.')
    if context(request) != context(data): raise ValueError('요청의 FPS·모델·프롬프트 설정과 현재 분석 설정이 다릅니다.')
    jobs = {job['sample_index']: job for job in request['jobs']}; seen = set(); updates = {}; skipped = 0
    for ordinal, row in enumerate(rows):
        if cancel and cancel.is_set(): raise ValueError('응답 가져오기를 중단했습니다. 결과는 적용하지 않았습니다.')
        index = row.get('sample_index')
        if type(index) is not int or index not in jobs or index in seen:
            raise ValueError('요청에 없는 프레임 번호 또는 중복 프레임 번호가 있습니다.')
        seen.add(index); job = jobs[index]
        expected_identity = dict(batch_id=batch_id, video_sha256=data['sha256'],
            prompt_version=request['prompt_version'], sampling_fps=request['sampling_fps'],
            frame_sha256=job['frame_sha256'], prompt_sha256=job['prompt_sha256'])
        flexible = request.get('model_policy') == MODEL_POLICY
        if not flexible: expected_identity.update(model=request['model'], thinking_level=request.get('thinking_level'))
        else:
            for key, expected in (('requested_model',request['model']),('requested_thinking_level',request.get('thinking_level'))):
                if key in row and row[key] != expected: raise ValueError(f'{index}번 응답의 {key}가 요청과 다릅니다.')
            for key in ('model','thinking_level'):
                value = row.get(key)
                if value is not None and (not isinstance(value,str) or not value.strip() or len(value)>200):
                    raise ValueError('실제 모델·추론 설정은 확인된 이름 또는 null로 기록하세요.')
        for key, expected in expected_identity.items():
            if row.get(key) != expected: raise ValueError(f'{index}번 응답의 {key}가 요청과 다릅니다.')
        if 'time_s' in row and not math.isclose(row['time_s'], job['time_s'], rel_tol=0, abs_tol=1e-9):
            raise ValueError('응답 프레임의 시각이 요청과 다릅니다.')
        for path_key, hash_key in (('image', 'frame_sha256'), ('prompt_file', 'prompt_sha256')):
            if sha_bytes(safe_path(request_file.parent, job[path_key]).read_bytes()) != job[hash_key]:
                raise ValueError('프레임 또는 프롬프트 파일이 요청 후 변경되었습니다.')
        text = observation(row); usage = row.get('usageMetadata')
        if usage is not None and (not isinstance(usage, dict) or any(type(usage[k]) is not int or usage[k] < 0
            for k in ('promptTokenCount','candidatesTokenCount','thoughtsTokenCount','totalTokenCount','cachedContentTokenCount') if k in usage)):
            raise ValueError('사용량은 실제 제공된 0 이상의 정수 토큰 값으로만 기록하세요.')
        sample = dict(**text, second=math.floor(job['time_s']), time_s=job['time_s'], sample_index=index,
            sampling_fps=request['sampling_fps'], backend='terminal', model=row.get('model') if flexible else request['model'],
            thinking_level=row.get('thinking_level') if flexible else request.get('thinking_level'), prompt_version=request['prompt_version'],
            output_language='en', usage=usage or {}, usage_status='reported' if usage and 'totalTokenCount' in usage else 'unavailable',
            batch_id=batch_id, request_id=f'{batch_id}:{index}', run_id=batch_id,
            response_ordinal=ordinal, frame_sha256=job['frame_sha256'], prompt_sha256=job['prompt_sha256'])
        if flexible:
            sample.update(requested_model=request['model'],requested_thinking_level=request.get('thinking_level'),
                model_policy=MODEL_POLICY,model_status='reported' if sample['model'] else 'unavailable')
        old = data['samples'].get(str(index))
        if old:
            if (old['label'], old.get('description')) != (sample['label'], sample['description']):
                raise ValueError(f'{index}번 프레임의 기존 결과와 응답이 충돌합니다. 기존 결과를 덮어쓰지 않았습니다.')
            if flexible and (old.get('model'),old.get('thinking_level')) != (sample['model'],sample['thinking_level']):
                raise ValueError(f'{index}번 프레임의 실제 처리 모델·설정이 기존 결과와 다릅니다. 원본 이력을 보존했습니다.')
            skipped += 1
        else: updates[str(index)] = sample
        if progress: progress(ordinal + 1, len(rows))
    response_sha = sha_bytes(body)
    saved = request_file.parent / ('responses.' + response_sha + '.jsonl')
    if saved.exists() and saved.read_bytes() != body: raise ValueError('응답 보관 파일이 충돌합니다.')
    if not saved.exists(): saved.write_bytes(body)
    return dict(updates=updates, skipped=skipped, batch_id=batch_id, response_sha256=response_sha,
        response_file=saved.relative_to(video.parent).as_posix(), raw_response_body=body.decode('utf-8-sig'),
        raw_responses=copy.deepcopy(rows), model=request['model'], thinking_level=request.get('thinking_level'),
        model_policy=request.get('model_policy'), actual_models=sorted({r['model'] for r in rows if r.get('model')}),
        sampling_fps=request['sampling_fps'], prompt_version=request['prompt_version'])
