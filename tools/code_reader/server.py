"""Local, read-only code walkthrough API. No model calls, shells or source execution.

The source root and walkthrough folders are CLI settings, so the same reader works for any local
repository. Issue-tracker keys are optional metadata; the walkthrough ID is a plain slug.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
TOOL_ROOT = HERE.parents[1]
ROOT = TOOL_ROOT  # --root; module globals so tests and the CLI share one setting.
LESSON_DIRS = [HERE / 'lessons']  # --lessons
PREFIX = '/api/code-reading/v1'
LESSON_ROOTS = {}  # Explicit local CLI registration only; never a request-supplied filesystem path.
SETTINGS = {'brand': 'CODE READING', 'git_snapshots': True}
ID = r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}'
COMMIT = r'[0-9a-f]{7,64}'
SUFFIXES = {'.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.py', '.json', '.md', '.svg', '.html', '.css', '.java', '.kt', '.kts',
            '.sql', '.xml', '.properties', '.yaml', '.yml', '.toml', '.ini', '.conf', '.gradle', '.go', '.rs', '.c', '.h', '.cpp',
            '.hpp', '.cs', '.rb', '.php', '.swift', '.vue', '.svelte', '.sh', '.txt'}
MAX_BLOB = 8 * 1024 * 1024
REF = re.compile(r'([a-z0-9-]+)(?::(\d+)(?:-(\d+))?)?')
TERM = re.compile(r'\[\[([^\[\]|\n]{1,160})\|([a-z0-9-]+(?::\d+(?:-\d+)?)?)(?:\|!([a-z0-9-]{1,60}))?\]\]')
# Check points: places a reader should verify in the code itself, because a mistake there causes an incident.
CHECK_KINDS = {'security', 'data-write', 'limit', 'failure'}
MAX_CHECKS_PER_CHAPTER = 3
BLOCKS = {'p', 'list', 'flow', 'callout', 'code', 'qa'}
FONTS = {'/fonts/LINESeedKR-Rg.woff2', '/fonts/LINESeedKR-Bd.woff2', '/fonts/JetBrainsMono-Regular.woff2'}

class ReaderError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message

def digest(data):
    return hashlib.sha256(data).hexdigest()

def source_path(root, relative):
    rel = Path(relative)
    if rel.is_absolute() or '..' in rel.parts or any(p.startswith('.') for p in rel.parts):
        raise ReaderError(400, 'invalid_source', 'Only declared public repository source paths are allowed.')
    file = (root / rel).resolve()
    if not file.is_relative_to(root.resolve()) or file.suffix not in SUFFIXES:
        raise ReaderError(400, 'invalid_source', 'Source must be a text file within the repository.')
    return file

def bad(message):
    return ReaderError(422, 'invalid_manifest', message)

def check_ref(lesson, ref):
    """`source_id` or `source_id:12` or `source_id:12-18`; lines are file line numbers inside the pinned range."""
    m = REF.fullmatch(ref) if isinstance(ref, str) else None
    if not m or m[1] not in lesson['sources']:
        raise bad('Story reference names an unknown source.')
    pinned = lesson['sources'][m[1]]
    start = int(m[2]) if m[2] else pinned['start_line']
    end = int(m[3]) if m[3] else (start if m[2] else pinned['end_line'])
    if not pinned['start_line'] <= start <= end <= pinned['end_line']:
        raise bad('Story reference lines are outside the pinned source range.')

def check_text(lesson, text, limit=4000):
    """Validates the text and returns the check-point IDs placed in it (`[[term|ref|!id]]`)."""
    if not isinstance(text, str) or not text.strip() or len(text) > limit:
        raise bad('Story text is empty or too long.')
    # Every [[ must be a complete term so a typo is reported instead of shown as raw markup.
    terms = TERM.findall(text)
    if text.count('[[') != len(terms):
        raise bad('Malformed [[term|source:lines|!check]] markup.')
    for _, ref, _ in terms:
        check_ref(lesson, ref)
    return [check for _, _, check in terms if check]

def validate_checks(story):
    checks = story.get('checks', [])
    if not isinstance(checks, list) or len(checks) > 120:
        raise bad('Story checks must be a list of at most 120 items.')
    declared = {}
    for check in checks:
        if not isinstance(check, dict) or not re.fullmatch(r'[a-z0-9-]{1,60}', str(check.get('id', ''))) or check['id'] in declared:
            raise bad('Check IDs must be unique lowercase slugs.')
        kinds = check.get('kinds')
        if not isinstance(kinds, list) or not kinds or len(set(kinds)) != len(kinds) or not set(kinds) <= CHECK_KINDS:
            raise bad('Check kinds must be one or more of security, data-write, limit, failure.')
        reason = check.get('reason')
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 200 or '\n' in reason:
            raise bad('Check reason must be one line of at most 200 characters.')
        declared[check['id']] = check
    return declared

def validate_story(lesson):
    story = lesson.get('story')
    if story is None:
        return
    chapters = story.get('chapters') if isinstance(story, dict) else None
    if not isinstance(chapters, list) or not 1 <= len(chapters) <= 40:
        raise bad('Story needs 1-40 chapters.')
    declared = validate_checks(story)
    if 'lede' in story and check_text(lesson, story['lede']):
        raise bad('Check points belong inside a chapter, not the lede.')
    seen, placed = set(), []
    for chapter in chapters:
        here = []
        if not re.fullmatch(r'[a-z0-9-]{1,60}', str(chapter.get('id', ''))) or chapter['id'] in seen:
            raise bad('Chapter IDs must be unique lowercase slugs.')
        seen.add(chapter['id'])
        here += check_text(lesson, chapter.get('title'), 200)
        if 'kicker' in chapter and check_text(lesson, chapter['kicker'], 80):
            raise bad('Check points cannot sit in a kicker.')
        blocks = chapter.get('blocks')
        if not isinstance(blocks, list) or not 1 <= len(blocks) <= 80:
            raise bad('Each chapter needs 1-80 blocks.')
        for block in blocks:
            kind = block.get('type') if isinstance(block, dict) else None
            if kind not in BLOCKS:
                raise bad('Unknown story block type.')
            if kind in ('p', 'callout'):
                here += check_text(lesson, block.get('text'))
                if kind == 'callout' and block.get('tone', 'note') not in ('note', 'warn'):
                    raise bad('Callout tone must be note or warn.')
            elif kind in ('list', 'flow'):
                items = block.get('items')
                if not isinstance(items, list) or not 1 <= len(items) <= 30:
                    raise bad('List blocks need 1-30 items.')
                for item in items:
                    here += check_text(lesson, item, 1000)
            elif kind == 'code':
                check_ref(lesson, block.get('ref'))
                if 'caption' in block:
                    here += check_text(lesson, block['caption'], 400)
                if 'check' in block:
                    here.append(block['check'])
            else:
                here += check_text(lesson, block.get('question'), 1000)
                here += check_text(lesson, block.get('answer'))
        # A marker on everything is a marker on nothing: at most three per chapter.
        if len(here) > MAX_CHECKS_PER_CHAPTER:
            raise bad('At most 3 check points per chapter.')
        placed += here
    # Each declared check sits at exactly one place, so the list at the top can jump to it.
    if sorted(placed, key=str) != sorted(declared) or len(set(map(str, placed))) != len(placed):
        raise bad('Every declared check must be placed exactly once, and only declared checks may be placed.')

def validate_lesson(lesson):
    if lesson.get('schema_version') not in ('1.0', '1.1') or not re.fullmatch(ID, lesson.get('id', '')):
        raise bad('Invalid walkthrough version or ID.')
    sources = lesson.get('sources', {})
    steps = lesson.get('steps', [])
    if not sources or not steps or not re.fullmatch(COMMIT, lesson.get('snapshot', {}).get('head', '')):
        raise bad('Snapshot, sources and steps are required.')
    ids = [s.get('id') for s in steps]
    if len(set(ids)) != len(ids):
        raise bad('Duplicate step IDs.')
    for key, ref in sources.items():
        if not re.fullmatch(r'[a-z0-9-]+', key) or not re.fullmatch(r'[a-f0-9]{64}', ref.get('sha256', '')):
            raise bad('Invalid source ID or SHA-256.')
        if type(ref.get('start_line')) is not int or type(ref.get('end_line')) is not int or not 1 <= ref['start_line'] <= ref['end_line']:
            raise bad('Invalid inclusive source range.')
        if 'commit' in ref and not re.fullmatch(COMMIT, str(ref['commit'])):
            raise bad('Invalid source commit.')
    for step in steps:
        if any(not step.get(k) for k in ('id', 'title', 'explanation', 'source_ids', 'question', 'answer')):
            raise bad('Step teaching fields are required.')
        if any(s not in sources for s in step['source_ids']) or any(c not in ids for c in step.get('next', [])):
            raise bad('Step references an unknown source or step.')
    for edge in lesson.get('edges', []):
        if edge.get('from') not in ids or edge.get('to') not in ids or edge.get('kind') not in {'calls','imports','embeds','http','data_flow','reading_order'} or any(s not in sources for s in edge.get('source_ids', [])):
            raise bad('Invalid evidence edge.')
    issues = lesson.get('issues', [])
    if not isinstance(issues, list) or any(not isinstance(i, dict) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._#/-]{0,79}', str(i.get('key', ''))) for i in issues):
        raise bad('Issue metadata needs a short key.')
    action = lesson.get('action', {})
    if action.get('type') != 'code_reading.open' or action.get('method') != 'GET' or action.get('href') != '/read/'+lesson['id'] or action.get('walkthrough_id') != lesson['id'] or action.get('snapshot_digest') != lesson['snapshot'].get('digest'):
        raise bad('Invalid navigation action.')
    validate_story(lesson)
    return lesson

def lesson_dirs(root, lessons):
    if lessons:
        return [lessons]
    # A registered separate worktree keeps the repository's conventional lesson folder.
    return LESSON_DIRS if root == ROOT else [root / 'tools' / 'code_reader' / 'lessons']

def load_lesson(key, root=None, lessons=None):
    root = ROOT if root is None else root
    if not re.fullmatch(ID, key):
        raise ReaderError(404, 'not_found', 'Unknown walkthrough.')
    file = next((d / (key + '.json') for d in lesson_dirs(root, lessons) if (d / (key + '.json')).is_file()), None)
    if file is None:
        raise ReaderError(404, 'not_found', 'Unknown walkthrough.')
    lesson = validate_lesson(json.loads(file.read_text(encoding='utf-8')))
    if lesson['id'] != key:
        raise bad('Manifest key differs from filename.')
    # Validate every declared path before returning a manifest to the browser.
    for ref in lesson['sources'].values():
        source_path(root, ref['path'])
    return lesson

def git_blob(root, commit, relative):
    """Pinned bytes from the lesson's commit. Fixed read-only `git cat-file`; no shell, hooks or caller arguments."""
    if not SETTINGS['git_snapshots'] or not commit or not re.fullmatch(COMMIT, commit):
        return None
    try:
        done = subprocess.run(['git', '-C', str(root), 'cat-file', 'blob', commit + ':./' + Path(relative).as_posix()],
                              capture_output=True, timeout=10, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 and len(done.stdout) <= MAX_BLOB else None

def read_source(lesson, source_id, root=None):
    root = ROOT if root is None else root
    ref = lesson['sources'].get(source_id)
    if ref is None:
        raise ReaderError(404, 'not_found', 'Unknown declared source ID.')
    file = source_path(root, ref['path'])
    raw, origin = (file.read_bytes() if file.is_file() else None), 'worktree'
    if raw is None or digest(raw) != ref['sha256']:
        # The checked-out file moved on; the same bytes may still exist in the pinned commit.
        commit = ref.get('commit') or lesson.get('snapshot', {}).get('head')
        raw, origin = git_blob(root, commit, ref['path']), 'commit'
        if raw is None or digest(raw) != ref['sha256']:
            raise ReaderError(409, 'source_changed', 'Neither the checked-out file nor the pinned commit has the pinned SHA-256. Re-author the walkthrough.')
    lines = raw.decode('utf-8').splitlines()
    if ref['end_line'] > len(lines):
        raise bad('Line range exceeds the pinned file.')
    # Build in order instead of dict(**ref, commit=...): a source may already declare its own `commit`,
    # and passing the key twice raised TypeError (422) exactly when that source was read from its commit.
    out = {'source_id': source_id, **ref, 'origin': origin}
    if origin == 'commit':
        out['commit'] = commit
    out['lines'] = [{'number': n, 'text': lines[n-1]} for n in range(ref['start_line'], ref['end_line']+1)]
    return out

def locate(key):
    root = LESSON_ROOTS.get(key, ROOT)
    return root, load_lesson(key, root)

def all_keys():
    keys = set(LESSON_ROOTS)
    for d in LESSON_DIRS:
        keys |= {f.stem for f in d.glob('*.json') if re.fullmatch(ID, f.stem)}
    return sorted(keys)

class Handler(BaseHTTPRequestHandler):
    server_version = 'CodeReader/1'
    def log_message(self, *args):
        pass  # Source/request contents are not logged.

    def send(self, status, payload, mime='application/json; charset=utf-8'):
        raw = json.dumps(payload, ensure_ascii=False).encode() if isinstance(payload, (dict, list)) else payload
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        try:
            expected = {'127.0.0.1', 'localhost'}
            if urlsplit('http://' + self.headers.get('Host', '')).hostname not in expected:
                raise ReaderError(403, 'invalid_host', 'Loopback host required.')
            origin = self.headers.get('Origin')
            if origin and origin != 'http://' + self.headers.get('Host'):
                raise ReaderError(403, 'invalid_origin', 'Cross-origin source access is not allowed.')
            path = urlsplit(self.path).path
            static = {'/app.js': 'application/javascript', '/syntax.js': 'application/javascript', '/markup.js': 'application/javascript', '/style.css': 'text/css'}
            if path == '/' or re.fullmatch(r'/read/' + ID, path):
                return self.send(200, (HERE / 'web/index.html').read_bytes(), 'text/html; charset=utf-8')
            if path in static:
                return self.send(200, (HERE / 'web' / path[1:]).read_bytes(), static[path] + '; charset=utf-8')
            if path == '/favicon.ico':  # Browsers ask for it; an empty answer keeps the console clean.
                return self.send(204, b'', 'image/x-icon')
            if path in FONTS:
                return self.send(200, (HERE / path[1:]).read_bytes(), 'font/woff2')
            if path in ('/fonts/OFL.txt', '/fonts/JetBrainsMono-OFL.txt'):
                return self.send(200, (HERE / path[1:]).read_bytes(), 'text/plain; charset=utf-8')
            if path == '/font.woff2':  # Earlier Pretendard pages; only present inside this repository.
                font = TOOL_ROOT / 'tools/reports/md_report/fonts/PretendardVariable.woff2'
                if font.is_file():
                    return self.send(200, font.read_bytes(), 'font/woff2')
            if path in ('/openapi.json', '/walkthrough.schema.json'):
                return self.send(200, (HERE / path[1:]).read_bytes())
            if path == PREFIX + '/health':
                capabilities = ['read_walkthrough', 'read_pinned_source', 'story']
                if SETTINGS['git_snapshots']:
                    capabilities.append('read_pinned_commit')
                return self.send(200, {'api_version': '1', 'status': 'ok', 'capabilities': capabilities, 'executes_code': False, 'site': {'brand': SETTINGS['brand']}})
            if path == PREFIX + '/walkthroughs':
                # One broken manifest is listed as an error instead of hiding every other walkthrough.
                items, errors = [], []
                for key in all_keys():
                    try:
                        items.append(locate(key)[1])
                    except ReaderError as e:
                        errors.append({'id': key, 'code': e.code, 'message': e.message})
                    except (ValueError, KeyError, TypeError, OSError):
                        errors.append({'id': key, 'code': 'invalid_manifest', 'message': 'Unable to load the declared resource.'})
                return self.send(200, {'items': [{k: l[k] for k in ('id', 'title', 'snapshot', 'issues') if k in l} for l in items], 'errors': errors})
            m = re.fullmatch(re.escape(PREFIX) + r'/walkthroughs/(' + ID + r')(?:/sources/([a-z0-9-]+))?', path)
            if m:
                root, lesson = locate(m[1])
                return self.send(200, read_source(lesson, m[2], root) if m[2] else lesson)
            raise ReaderError(404, 'not_found', 'Unknown API or resource.')
        except ReaderError as e:
            self.send(e.status, {'error': {'code': e.code, 'message': e.message}})
        except (ValueError, KeyError, TypeError, OSError):
            self.send(422, {'error': {'code': 'invalid_manifest', 'message': 'Unable to load the declared resource.'}})

def main(argv=None):
    global ROOT, LESSON_DIRS
    parser = argparse.ArgumentParser(description='Read-only, source-pinned code walkthrough server (loopback only).')
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--root', type=Path, default=TOOL_ROOT, help='Repository whose files the walkthroughs pin (default: this repository).')
    parser.add_argument('--lessons', type=Path, action='append', metavar='DIR', help='Walkthrough JSON folder; repeatable (default: tools/code_reader/lessons).')
    parser.add_argument('--brand', default=SETTINGS['brand'], help='Short label shown in the page header.')
    parser.add_argument('--no-git-snapshots', action='store_true', help='Serve only checked-out files; never read pinned bytes from Git.')
    parser.add_argument('--lesson-worktree', action='append', default=[], metavar='ID=PATH',
                        help='Read one explicitly registered lesson and its sources from a separate local worktree.')
    args = parser.parse_args(argv)
    ROOT = args.root.resolve()
    LESSON_DIRS = [d.resolve() for d in args.lessons] if args.lessons else [HERE / 'lessons']
    SETTINGS.update(brand=args.brand[:40], git_snapshots=not args.no_git_snapshots)
    for registration in args.lesson_worktree:
        key, separator, path = registration.partition('=')
        if not separator or not re.fullmatch(ID, key):
            parser.error('Expected ID=PATH for --lesson-worktree')
        root = Path(path).resolve()
        load_lesson(key, root)  # Validate declared paths before exposing this key.
        LESSON_ROOTS[key] = root
    print(f'Code reader: http://127.0.0.1:{args.port}/', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()

if __name__ == '__main__':
    main()
