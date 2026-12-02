"""Resolve recorded workstation and pre-migration paths without modifying receipts."""
import json
from pathlib import Path
from functools import lru_cache
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
@lru_cache(maxsize=1)
def mappings():
    return json.loads((ROOT / 'tools/dataset/legacy_paths.json').read_text(encoding='utf8'))
@lru_cache(maxsize=1)
def prefixes():
    index = ROOT / 'research/asset_index.json'
    metadata = json.loads(index.read_text(encoding='utf8')) if index.exists() else {}
    return [str(ROOT)] + [metadata[k] for k in ('original_repository', 'original_workspace') if k in metadata]
def resolve_path(value):
    normalized = str(value).replace(chr(92), '/')
    relative = normalized
    absolute = False
    for prefix in prefixes():
        prefix = prefix.replace(chr(92), '/').rstrip('/')
        if normalized == prefix or normalized.startswith(prefix + '/'):
            relative = normalized[len(prefix):].lstrip('/')
            absolute = True
            break
    if relative.startswith('S15P31E109/'):
        relative = relative[len('S15P31E109/'):]
    for old, new in sorted(mappings().items(), key=lambda pair: len(pair[0]), reverse=True):
        if relative == old or relative.startswith(old + '/'):
            return str(ROOT / (new + relative[len(old):]))
    return str(ROOT / relative) if absolute else value
def rebase(value):
    if isinstance(value, dict): return {key: rebase(item) for key, item in value.items()}
    if isinstance(value, list): return [rebase(item) for item in value]
    if isinstance(value, str): return resolve_path(value)
    return value
