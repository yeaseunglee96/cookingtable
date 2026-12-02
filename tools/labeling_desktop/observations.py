"""Derive a reusable description corpus without changing provider receipts."""


def collect(data, include_legacy=False):
    """Return successful frame observations, retaining their original run/version.

    Cache reuse does not create observations. Legacy short reasons are displayed
    on request, but never silently counted as v2 descriptions in the corpus.
    """
    rows, seen = [], set()
    analyses = list(data.get('analysis_history', [])) + [data]
    for analysis in analyses:
        for second, sample in analysis.get('samples', {}).items():
            description = sample.get('description')
            kind = 'description'
            if not isinstance(description, str) or not description.strip():
                if not include_legacy: continue
                description, kind = sample.get('reason'), 'legacy_reason'
            if not isinstance(description, str) or not description.strip(): continue
            rate = sample.get('sampling_fps', analysis.get('sampling_fps', 1))
            time_s = sample.get('time_s', int(second) / rate)
            row = dict(video_sha256=data['sha256'], second=int(time_s), time_s=time_s,
                sample_index=sample.get('sample_index', int(second)), sampling_fps=rate,
                backend=sample.get('backend', analysis.get('backend', 'gemini-api')), label=sample['label'],
                description=description, description_kind=kind,
                model=sample.get('model', analysis.get('model')),
                thinking_level=sample.get('thinking_level', analysis.get('thinking_level')),
                prompt_version=sample.get('prompt_version', analysis.get('prompt_version')),
                run_id=sample.get('run_id'), call_id=sample.get('call_id'),
                response_event_id=sample.get('response_event_id'),
                output_language=sample.get('output_language', analysis.get('output_language')),
                translation_id=sample.get('translation_id'), translation_model=sample.get('translation_model'))
            if sample.get('model_policy'):
                row.update(requested_model=sample.get('requested_model'),
                    requested_thinking_level=sample.get('requested_thinking_level'),
                    model_policy=sample['model_policy'],model_status=sample.get('model_status'))
            # Context-only language metadata must not duplicate a cached response.
            identity = tuple(value for key, value in row.items() if key not in ('output_language', 'translation_model'))
            if identity not in seen:
                seen.add(identity); rows.append(row)
    return sorted(rows, key=lambda r: (r['time_s'], r['sampling_fps'], r['prompt_version'] or '', r['run_id'] or ''))
