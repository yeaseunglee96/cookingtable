"""Task209 owner-only fixture worker helper, outside the B2C product bundle.

Usage: python scripts/synthetic_worker.py fail|publish <request-uuid>
Fixed loopback origin, synthetic bytes, existing worker-only HTTP operations only.
No DB writes, model/media/experiment calls, credentials in output, or automatic retries.
The customer must create/retry the request separately. This helper never does either.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPHandler, ProxyHandler, HTTPRedirectHandler

ORIGIN = 'http://127.0.0.1:8000'
PAYLOAD = b'Robotable Task209 synthetic fixture artifact v1.\n'

class RefuseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError('redirect_refused')

def run(operation, request_id):
    if operation not in ('fail', 'publish'): raise ValueError('unsupported_operation')
    request_id = str(uuid.UUID(request_id))
    opener = build_opener(ProxyHandler({}), HTTPHandler(), RefuseRedirects())
    password = os.environ.get('SERVICE_FIXTURE_WORKER_PASSWORD', 'fixture-worker')
    auth = 'Basic ' + base64.b64encode(('worker:' + password).encode()).decode()
    def call(method, path, body=None, binary=False, authenticated=True):
        data = body if binary else (json.dumps(body).encode() if body is not None else None)
        headers = {'Content-Type': 'application/octet-stream' if binary else 'application/json'}
        if authenticated: headers['Authorization'] = auth
        if binary: headers['X-Content-SHA256'] = hashlib.sha256(data).hexdigest()
        with opener.open(Request(ORIGIN + path, data, headers, method=method), timeout=10) as response:
            return json.load(response)
    health = call('GET', '/api/healthz', authenticated=False)
    if health.get('adapter_mode') != 'fixture-only' or health.get('live_worker_connected') is not False:
        raise RuntimeError('fixture_only_health_required')
    # Claim uses the worker's own principal. Caller cannot choose worker, epoch or input.
    claim = call('POST', '/internal/v1/requests/' + request_id + '/claim')
    if claim.get('adapter_mode') != 'fixture-only' or claim.get('input_ref') not in ('fixture:sample-v1', 'fixture:sample-v2'):
        raise RuntimeError('unsupported_fixture_claim')
    attempt = str(uuid.UUID(claim['attempt_id']))
    epoch = claim['lease_epoch']
    if type(epoch) is not int or epoch <= 0: raise RuntimeError('invalid_lease_epoch')
    stem = '/internal/v1/attempts/' + attempt + '/'
    query = '?lease_epoch=' + str(epoch)
    result = {'origin': ORIGIN, 'request_id': request_id, 'attempt_id': attempt,
              'lease_epoch': epoch, 'input_ref': claim['input_ref'], 'operation': operation,
              'classification': 'synthetic-fixture-only-no-model-no-video-not-recipe'}
    if operation == 'fail':
        call('POST', stem + 'fail' + query)
        result['state'] = 'failed'
    elif operation == 'publish':
        artifact = call('POST', stem + 'artifacts' + query, PAYLOAD, binary=True)
        artifact_id = str(uuid.UUID(artifact['artifact_id']))
        complete = call('POST', stem + 'complete' + query, {'artifact_id': artifact_id})
        result.update(state=complete['state'], revision=complete['revision'], artifact_id=artifact_id,
                      expected_size_bytes=len(PAYLOAD), expected_sha256=hashlib.sha256(PAYLOAD).hexdigest(),
                      expected_bytes_base64=base64.b64encode(PAYLOAD).decode(),
                      metadata_path='/api/v1/requests/' + request_id + '/result',
                      download_path='/api/v1/requests/' + request_id + '/artifacts/' + artifact_id)
    else: raise ValueError('unsupported_operation')
    result['verified_at'] = datetime.now(timezone.utc).isoformat()
    result['lifetime'] = 'This running disposable service/DB instance only; restart may invalidate IDs. No expiry or persistence SLA.'
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['fail', 'publish'])
    parser.add_argument('request_id', type=uuid.UUID)
    args = parser.parse_args()
    try:
        result = run(args.operation, str(args.request_id))
    except HTTPError as error:
        # Never echo provider/DB/response bodies, authentication headers, or environment values.
        result = {'error': 'fixture_worker_http_error', 'http_status': error.code,
                  'operation': args.operation, 'request_id': str(args.request_id),
                  'retry': 'No automatic retry; inspect current customer status first.'}
        print(json.dumps(result)); return 1
    except (URLError, RuntimeError, ValueError, KeyError, TypeError, TimeoutError):
        print(json.dumps({'error': 'fixture_worker_failed', 'operation': args.operation,
                          'request_id': str(args.request_id), 'retry': 'No automatic retry.'}))
        return 1
    print(json.dumps(result, ensure_ascii=True)); return 0

if __name__ == '__main__':
    sys.exit(main())
