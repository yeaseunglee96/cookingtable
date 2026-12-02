"""Terminal model preferences; public catalog only, no credentials or model calls."""
import json
from pathlib import Path

CATALOG_DATE = '2026-10-15'
SOURCES = ('https://learn.chatgpt.com/docs/models',
           'https://code.claude.com/docs/en/model-config',
           'https://platform.claude.com/docs/en/models/overview')
CODEX_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max', 'ultra')
CLAUDE_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
MODEL_POLICY = 'terminal-model-preference-v1'


def entry(provider, key, label, efforts=()):
    return dict(provider=provider, id=key, label=label, efforts=tuple(efforts))


def catalog(cache_file=None):
    rows = [entry('Codex', 'codex:auto', '자동 · 현재 Codex 모델')]
    # These are the visible models in Codex's public local catalog on CATALOG_DATE.
    for key, label in (('gpt-6.1-sol', 'GPT-6.1 Sol'), ('gpt-6-luna', 'GPT-6 Luna'),
                       ('gpt-6-sol', 'GPT-6 Sol'), ('gpt-6-astra', 'GPT-6 Astra'),
                       ('gpt-5.6-sol', 'GPT-5.6 Sol'), ('gpt-5.6-terra', 'GPT-5.6 Terra'),
                       ('gpt-5.6-luna', 'GPT-5.6 Luna')):
        rows.append(entry('Codex', key, label, CODEX_EFFORTS[:-1] if 'luna' in key else CODEX_EFFORTS))
    # Read only the public model cache. Never read auth.json or user configuration.
    file = Path(cache_file) if cache_file else Path.home() / '.codex/models_cache.json'
    try:
        for model in json.loads(file.read_text(encoding='utf-8'))['models']:
            if model.get('visibility') != 'list': continue
            key = model['slug']; efforts = tuple(e['effort'] for e in model.get('supported_reasoning_levels', []))
            item = entry('Codex', key, model.get('display_name') or key, efforts)
            index = next((i for i, r in enumerate(rows) if r['id'] == key), None)
            if index is None: rows.append(item)
            else: rows[index]['efforts'] = efforts
    except (OSError, ValueError, KeyError, TypeError): pass
    for key, label in (('auto', '자동 · 현재 Claude 모델'), ('default', 'Default · 계정 기본값'),
                       ('best', 'Best'), ('fable', 'Fable · 최신'), ('opus', 'Opus · 최신'),
                       ('sonnet', 'Sonnet · 최신'), ('haiku', 'Haiku · 최신'),
                       ('opus[1m]', 'Opus · 1M 문맥'), ('sonnet[1m]', 'Sonnet · 1M 문맥'),
                       ('opusplan', 'Opus Plan · 계획 Opus / 실행 Sonnet'),
                       ('opusplan[1m]', 'Opus Plan · 1M 문맥')):
        rows.append(entry('Claude', 'claude:' + key, label, () if key == 'auto' else CLAUDE_EFFORTS))
    for key, label in (('fable-5-1', 'Fable 5.1'), ('opus-5-5', 'Opus 5.5'),
                       ('sonnet-5-5', 'Sonnet 5.5'), ('haiku-5-5', 'Haiku 5.5'),
                       ('fable-5', 'Fable 5'), ('opus-5', 'Opus 5'), ('sonnet-5', 'Sonnet 5'),
                       ('opus-4-8', 'Opus 4.8'), ('opus-4-7', 'Opus 4.7'),
                       ('opus-4-6', 'Opus 4.6'), ('sonnet-4-6', 'Sonnet 4.6'),
                       ('sonnet-4-5', 'Sonnet 4.5'), ('haiku-4-5', 'Haiku 4.5')):
        efforts = CLAUDE_EFFORTS
        if key.endswith('4-6'): efforts = ('low', 'medium', 'high', 'max')
        if key.endswith('4-5'): efforts = ()
        rows.append(entry('Claude', 'claude-' + key, label, efforts))
    return rows


def preference_name(key):
    return next((f"{r['provider']} · {r['label']}" for r in catalog() if r['id'] == key), key)
