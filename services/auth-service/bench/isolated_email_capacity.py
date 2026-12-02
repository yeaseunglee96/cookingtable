"""Synthetic load against LocalEmailDevRun only; writes aggregate results, never addresses or tokens."""
import argparse
import collections
import concurrent.futures
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

parser = argparse.ArgumentParser()
parser.add_argument('--auth-port', type=int, required=True)
parser.add_argument('--inbox-port', type=int, required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args()
if not (1 <= args.auth_port <= 65535 and 1 <= args.inbox_port <= 65535):
    raise SystemExit('invalid loopback port')
auth = f'http://127.0.0.1:{args.auth_port}/api/auth/email'
inbox = f'http://127.0.0.1:{args.inbox_port}/take?email='
password = 'synthetic-password-12345'

def post(path, payload):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(auth + path, body, {'Content-Type': 'application/json'}, method='POST')
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            response.read()
            return response.status, time.monotonic() - start
    except urllib.error.HTTPError as error:
        error.read()
        return error.code, time.monotonic() - start
    except (OSError, TimeoutError):
        return 0, time.monotonic() - start

def client(index):
    address = f'capacity-{uuid.uuid4().hex}@example.invalid'
    values = {}
    code, seconds = post('/signup', {'email': address, 'password': password})
    values['signup'] = (code, seconds)
    if code != 202:
        return values
    start = time.monotonic()
    while time.monotonic() - start < 120:
        try:
            with urllib.request.urlopen(inbox + urllib.parse.quote(address), timeout=10) as response:
                link = response.read().decode() if response.status == 200 else ''
            if link:
                break
        except (OSError, TimeoutError):
            return values | {'mail': (0, time.monotonic() - start)}
        time.sleep(.1)
    else:
        return values | {'mail': (0, time.monotonic() - start)}
    values['mail'] = (200, time.monotonic() - start)
    token = urllib.parse.parse_qs(urllib.parse.urlparse(link).fragment).get('token', [''])[0]
    code, seconds = post('/verify', {'token': token, 'password': password})
    values['verify'] = (code, seconds)
    if code == 204:
        values['login'] = post('/login', {'email': address, 'password': password})
    return values

started = time.monotonic()
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
    results = list(executor.map(client, range(100)))
elapsed = time.monotonic() - started
stages = {}
for stage, expected in [('signup', 202), ('mail', 200), ('verify', 204), ('login', 200)]:
    samples = [result[stage] for result in results if stage in result]
    codes = collections.Counter(str(code) for code, _ in samples)
    durations = [duration for _, duration in samples]
    stages[stage] = {'attempted': len(samples), 'success': sum(code == expected for code, _ in samples),
                     'failed': sum(code != expected for code, _ in samples), 'not_attempted': 100 - len(samples),
                     'http_status_counts': dict(sorted(codes.items())),
                     'mean_seconds': round(statistics.mean(durations), 3) if durations else None,
                     'max_seconds': round(max(durations), 3) if durations else None}
summary = {'scope': 'isolated localhost HTTP + disposable PostgreSQL + loopback SMTP sink; synthetic accounts',
           'accounts': 100, 'workers': 5, 'ip_action_limit_per_minute': 1000,
           'email_action_limit_per_minute': 5, 'outbox_delay_ms': 50,
           'elapsed_wall_seconds': round(elapsed, 3), 'completed_login': stages['login']['success'], 'stages': stages}
with open(args.output, 'w', encoding='utf-8') as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)
    f.write('\n')
print(json.dumps(summary, ensure_ascii=False))
