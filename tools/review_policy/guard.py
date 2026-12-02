"""Trusted external research-review gate. Never executes merge-request code."""
import argparse
import contextlib
import ctypes
import datetime as dt
import email.utils
import json
import logging
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

LOG = logging.getLogger('research-review')
SHA = re.compile(r'^[a-f0-9]{40,64}$')


def instant(value):
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00'))


def requires_review(paths, prefixes, excluded_paths=()):
    excluded = set(excluded_paths)
    return any(path not in excluded and path.startswith(prefix)
               for path in paths for prefix in prefixes)


def choose_reviewer(team, author, assignments, rng=None):
    candidates = sorted(set(team) - {author})
    if not candidates:
        raise ValueError('No eligible teammate other than author')
    counts = {name: 0 for name in candidates}
    for record in assignments.values():
        if record.get('reviewer') in counts:
            counts[record['reviewer']] += 1
    minimum = min(counts.values())
    return (rng or random.SystemRandom()).choice([n for n in candidates if counts[n] == minimum])


def valid_note(note, reviewer_id, after, prefix, maximum):
    body = note.get('body', '').strip()
    return (not note.get('system', False)
            and note.get('author', {}).get('id') == reviewer_id
            and body.startswith(prefix)
            and bool(body[len(prefix):].strip())
            and len(body) <= maximum
            and instant(note['created_at']) >= instant(after))


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.pending')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def decrypt_token(path):
    if os.name != 'nt':
        raise RuntimeError('DPAPI token storage requires Windows')
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    raw = Path(path).read_bytes()
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise RuntimeError('Unable to decrypt the local bot token')
    try:
        return ctypes.string_at(target.data, target.size).decode('utf-8').strip()
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


class API:
    def __init__(self, base, token):
        if base != 'https://lab.ssafy.com/api/v4':
            raise ValueError('Unexpected GitLab destination')
        self.base, self.token = base, token
        self.server_time = None

    def call(self, path, method='GET', body=None):
        headers = {'PRIVATE-TOKEN': self.token, 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(self.base + path, method=method, headers=headers,
                                        data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                self.server_time = email.utils.parsedate_to_datetime(response.headers['Date']).isoformat()
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise RuntimeError(f'GitLab API {method} {path.split("?")[0]} returned HTTP {error.code}') from None

    def pages(self, path):
        result = []
        for page in range(1, 1001):
            chunk = self.call(path + ('&' if '?' in path else '?') + f'per_page=100&page={page}')
            if not isinstance(chunk, list):
                raise RuntimeError('Unexpected paginated API response')
            result.extend(chunk)
            if len(chunk) < 100:
                return result
        raise RuntimeError('Pagination limit reached; refusing incomplete review data')


class Gate:
    def __init__(self, config, api, state_dir):
        self.config, self.api = config, api
        self.directory = Path(state_dir)
        self.state_path = self.directory / 'assignments.json'
        self.state = json.loads(self.state_path.read_text(encoding='utf-8')) if self.state_path.exists() else {}
        self.project = f'/projects/{config["project_id"]}'
        self.cache = self.directory / 'metadata.git'

    def git(self, *args):
        env = os.environ.copy()
        env.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never', GIT_LFS_SKIP_SMUDGE='1')
        # Subprocesses never need the API credential.
        env.pop('ROBOTABLE_REVIEW_TOKEN', None)
        result = subprocess.run(['git', *map(str, args)], env=env, capture_output=True, timeout=180)
        if result.returncode:
            raise RuntimeError('Git metadata operation failed; review remains blocked')
        return result.stdout

    def changed_paths(self, mr):
        refs = mr.get('diff_refs') or {}
        base, head = refs.get('base_sha', ''), refs.get('head_sha', '')
        if not SHA.fullmatch(base) or not SHA.fullmatch(head) or head != mr['sha']:
            raise RuntimeError('Merge request diff references are not ready')
        if not self.cache.exists():
            self.git('init', '--bare', self.cache)
            self.git('-C', self.cache, 'remote', 'add', 'origin', self.config['repository_url'])
        # Fetch trees only. No checkout, LFS download, hooks or source scripts.
        self.git('-C', self.cache, '-c', 'core.hooksPath=NUL', 'fetch', '--no-tags',
                 '--depth=1', '--filter=blob:none', 'origin', base, head)
        raw = self.git('-C', self.cache, 'diff', '--no-ext-diff', '--no-renames', '--name-only', '-z', base, head)
        return [p.decode('utf-8') for p in raw.split(b'\0') if p]

    def status(self, mr, state, description):
        name = f'research-review/MR-{mr["iid"]}'
        actor_id = getattr(self.api, 'actor_id', None)
        if actor_id is None:
            actor_id = self.api.call('/user')['id']
            self.api.actor_id = actor_id
        observed = self.api.pages(self.project + f'/repository/commits/{mr["sha"]}/statuses')
        latest = next((s for s in observed if s.get('name') == name and s.get('ref') == mr['source_branch']), None)
        if (latest and latest.get('author', {}).get('id') == actor_id
                and latest.get('status') == state
                and latest.get('allow_failure') is False):
            # GitLab rejects enqueueing an already pending job. Repeating terminal
            # states also creates unnecessary retries; only publish real transitions.
            return
        self.api.call(self.project + f'/statuses/{mr["sha"]}', 'POST', {
            'state': state, 'name': name,
            'ref': mr['source_branch'], 'description': description[:255],
            'target_url': mr['web_url'],
        })

    def process(self, mr):
        key = str(mr['iid'])
        entry = self.state.setdefault(key, {})
        # Reclassify cached MRs when the trusted scope policy changes as well.
        signature = [mr['sha'], mr.get('diff_refs', {}).get('base_sha'),
                     self.config['review_paths'], self.config.get('review_excluded_paths', [])]
        if entry.get('scope_signature') != list(signature):
            # Start blocked before fetching or classifying a new revision.
            self.status(mr, 'pending', 'Checking changed paths and required knowledge-sharing review')
            paths = self.changed_paths(mr)
            entry.update(scope_signature=signature, required=requires_review(
                paths, self.config['review_paths'], self.config.get('review_excluded_paths', [])))
        if not entry['required']:
            current = self.api.call(self.project + f'/merge_requests/{mr["iid"]}')
            if current['sha'] != mr['sha'] or current.get('diff_refs', {}).get('base_sha') != mr['diff_refs']['base_sha']:
                raise RuntimeError('Revision changed while checking; next poll will re-evaluate')
            if (entry.get('reviewer_id') is not None
                    and [u['id'] for u in current.get('reviewers', [])] == [entry['reviewer_id']]):
                self.api.call(self.project + f'/merge_requests/{mr["iid"]}', 'PUT', {'reviewer_ids': []})
            for field in ('reviewer', 'reviewer_id', 'review_revision', 'review_after', 'accepted_note_id'):
                entry.pop(field, None)
            self.status(mr, 'success', 'No paper or methodology files changed')
            atomic_json(self.state_path, self.state)
            return
        if mr['author']['username'] not in self.config['team'] or mr['source_project_id'] != self.config['project_id']:
            raise RuntimeError('Research review supports the six-member team and same-project branches only')
        if not entry.get('reviewer'):
            entry['reviewer'] = choose_reviewer(self.config['team'], mr['author']['username'], self.state)
            atomic_json(self.state_path, self.state)
        username = entry['reviewer']
        members = self.api.pages(self.project + '/members/all')
        reviewer = next((m for m in members if m['username'] == username and m['access_level'] >= 30 and m.get('state', 'active') == 'active'), None)
        if reviewer is None or username == mr['author']['username']:
            raise RuntimeError('Assigned reviewer is unavailable; maintainer must resolve explicitly')
        if [u['id'] for u in mr.get('reviewers', [])] != [reviewer['id']]:
            self.api.call(self.project + f'/merge_requests/{mr["iid"]}', 'PUT', {'reviewer_ids': [reviewer['id']]})
        revision = [mr['sha'], mr['diff_refs']['base_sha']]
        if entry.get('review_revision') != revision:
            # Server time makes previous-revision comments ineligible, even after a restart.
            cutoff = (instant(self.api.server_time) + dt.timedelta(seconds=1)).isoformat()
            entry.update(review_revision=revision, review_after=cutoff, reviewer_id=reviewer['id'])
            atomic_json(self.state_path, self.state)
        notes = self.api.pages(self.project + f'/merge_requests/{mr["iid"]}/notes')
        note = next((n for n in notes if valid_note(n, reviewer['id'], entry['review_after'],
                    self.config['comment_prefix'], self.config['max_comment_chars'])), None)
        # Re-read the MR so an overlapping push cannot receive a success status for its new SHA.
        current = self.api.call(self.project + f'/merge_requests/{mr["iid"]}')
        if current['sha'] != mr['sha'] or current.get('diff_refs', {}).get('base_sha') != mr['diff_refs']['base_sha']:
            raise RuntimeError('Revision changed while checking; next poll will re-evaluate')
        if note:
            entry['accepted_note_id'] = note['id']
            self.status(mr, 'success', f'@{username} posted a current-revision knowledge-sharing comment (1–60 chars)')
        else:
            entry.pop('accepted_note_id', None)
            self.status(mr, 'pending', f'@{username}: post {self.config["comment_prefix"]} plus your summary/question, total 60 chars max')
        atomic_json(self.state_path, self.state)

    def run(self):
        mrs = self.api.pages(self.project + '/merge_requests?state=opened&target_branch=' + urllib.parse.quote(self.config['target_branch']))
        failures = 0
        for summary in mrs:
            mr = self.api.call(self.project + f'/merge_requests/{summary["iid"]}')
            try:
                self.process(mr)
                LOG.info('Checked MR !%s', mr['iid'])
            except Exception as error:
                failures += 1
                LOG.error('MR !%s: %s', mr['iid'], error)
                with contextlib.suppress(Exception):
                    self.status(mr, 'failed', 'Review check failed; maintainer should inspect the trusted service log')
        return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--state-dir', required=True)
    parser.add_argument('--token-file')
    parser.add_argument('--log-file')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, filename=args.log_file, encoding='utf-8',
                        format='%(asctime)s %(levelname)s %(message)s')
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    if config.get('enabled', True) is False:
        LOG.info('Research MR review policy is disabled; no GitLab changes will be made')
        return False
    token = decrypt_token(args.token_file) if args.token_file else os.environ.get('ROBOTABLE_REVIEW_TOKEN')
    if not token:
        raise RuntimeError('A dedicated project bot token is required')
    return bool(Gate(config, API(config['api_url'], token), args.state_dir).run())


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        LOG.error('%s', error)
        sys.exit(1)
