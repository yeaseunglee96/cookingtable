"""Explicit conversation continuity; raw provider receipts remain unmodified."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

AGY = Path(os.environ['LOCALAPPDATA']) / 'agy/bin/agy.exe'

def parsed(receipt):
    for key in ('structured_output', 'structuredOutput', 'result', 'response', 'output', 'text'):
        value = receipt.get(key)
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            value = value.strip()
            if value.startswith('```'):
                value = value.split('\n', 1)[1].rsplit('```', 1)[0].strip()
            try:
                obj = json.loads(value)
                if isinstance(obj, dict):
                    return obj
            except ValueError:
                pass
    if 'candidates' in receipt or 'context' in receipt:
        return receipt
    raise ValueError('No structured object in agy result; no fabricated result')

class Conversation:
    def __init__(self, root, name, cfg):
        self.root = Path(root) / name
        self.root.mkdir(parents=True, exist_ok=True)
        self.cfg = cfg
        state = self.root / 'state.json'
        self.state = json.loads(state.read_text('utf-8')) if state.exists() else {'conversation_id': None, 'turns': 0}

    def call(self, prompt, deadline):
        audits = list(Path(__file__).parent.glob('**/agy/**/audit.json')) + list(Path(__file__).parent.glob('preflight/**/audit.json'))
        used = sum((json.loads(p.read_text('utf-8')).get('usage') or {}).get('total_tokens', 0) for p in audits)
        own_audits=list(self.root.glob('turn*/audit.json'))
        last_usage=(json.loads(sorted(own_audits)[-1].read_text('utf-8')).get('usage') or {}) if own_audits else {}
        # Continuation retains history, but does not imply token-cache savings.
        reserve=max(24000,last_usage.get('total_tokens',0)+20000)
        if len(audits)>=self.cfg['max_agy_calls']:
            raise RuntimeError('Global agy call limit reached')
        if used + reserve > self.cfg.get('max_agy_reported_tokens', 160000):
            raise RuntimeError('Cumulative reported token budget reserve reached; keep local finite search, no more agy')
        if time.time() + 35 > deadline:
            raise TimeoutError('Deadline too close for another agy call')
        n = self.state['turns'] + 1
        folder = self.root / f'turn{n:03d}'
        folder.mkdir(exist_ok=False)
        (folder / 'prompt.txt').write_text(prompt, encoding='utf-8')
        cmd = [str(AGY), '--model', self.cfg['agy_model'], '--mode', 'plan',
               '--output-format', 'json', '--print-timeout', f"{min(self.cfg['agy_timeout_seconds'], int(deadline-time.time()-10))}s"]
        old_id = self.state['conversation_id']
        if old_id:
            cmd += ['--conversation', old_id]
        cmd += ['--print', prompt]
        env = dict(os.environ)
        # Authenticated CLI only. Never hand API credentials to this subprocess.
        for k in ('GEMINI_API_KEY', 'GOOGLE_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'RUNPOD_API_KEY'):
            env.pop(k, None)
        started = time.time()
        with (folder / 'raw.partial.json').open('wb') as out, (folder / 'stderr.log').open('wb') as err:
            proc = subprocess.Popen(cmd, cwd=str(self.root), env=env, stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                code = proc.wait(timeout=min(self.cfg['agy_timeout_seconds']+15, deadline-time.time()))
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
                raise RuntimeError('agy timeout; partial receipt kept, no retry or API fallback')
        raw = folder / 'raw.json'
        (folder / 'raw.partial.json').rename(raw)
        receipt = json.loads(raw.read_text('utf-8-sig'))
        if code or receipt.get('status') not in ('SUCCESS', 'success'):
            raise RuntimeError(f"agy failed exit={code} status={receipt.get('status')}; no fallback")
        conversation_id = receipt.get('conversation_id') or receipt.get('session_id')
        if not conversation_id:
            raise RuntimeError('Missing conversation ID; continuity cannot be verified')
        if old_id and old_id != conversation_id:
            raise RuntimeError('Conversation ID changed; stop rather than silently reset context')
        obj = parsed(receipt)
        self.state = {'conversation_id': conversation_id, 'turns': n,
                      'context': obj.get('context', self.state.get('context'))}
        (self.root / 'state.json').write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding='utf-8')
        audit = {'conversation_id': conversation_id, 'previous_conversation_id': old_id,
                 'continuation_requested': bool(old_id), 'turn': n,
                 'requested_model': self.cfg['agy_model'],
                 'actual_model': receipt.get('model') or receipt.get('model_id') or 'unknown',
                 'thinking_preference': self.cfg['thinking'],
                 'actual_thinking': receipt.get('thinking_level', 'unknown'),
                 'usage': receipt.get('usage'), 'usage_status': 'reported' if receipt.get('usage') is not None else 'unmeasured',
                 'wall_s': time.time()-started,
                 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
                 'direct_api_calls': 0}
        (folder / 'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
        (folder / 'parsed.json').write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        return obj, audit
