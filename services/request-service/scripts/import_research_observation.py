"""Owner-operated loopback metadata importer. Never starts media/model work or serves source files."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message", type=Path, help="Explicit approved coordination message; only body.observation is imported")
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    origin = urllib.parse.urlsplit(args.origin)
    if origin.scheme != "http" or origin.hostname != "127.0.0.1" or origin.port != 8000 or origin.username or origin.password or origin.path not in ("", "/") or origin.query or origin.fragment:
        parser.error("Only the exact local service origin http://127.0.0.1:8000 is supported")
    if args.message.stat().st_size > 4 * 1024 * 1024:
        parser.error("Coordination source exceeds 4MiB")
    message = json.loads(args.message.read_text(encoding="utf-8-sig"))
    observation = message["body"]["observation"]
    payload = json.dumps({"campaign_key": args.campaign, "observation": observation}, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(payload) > 262144:
        parser.error("Observation exceeds 256KiB")
    user, password = os.environ.get("ROBOTABLE_RESEARCH_USER"), os.environ.get("ROBOTABLE_RESEARCH_PASSWORD")
    if not user or not password:
        parser.error("Set owner-operated ROBOTABLE_RESEARCH_USER and ROBOTABLE_RESEARCH_PASSWORD")
    key = "observation-" + hashlib.sha256(payload).hexdigest()
    token = base64.b64encode((user + ":" + password).encode()).decode()
    request = urllib.request.Request("http://127.0.0.1:8000/api/v1/research/observations", data=payload,
        headers={"Authorization": "Basic " + token, "Content-Type": "application/json", "Idempotency-Key": key}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=15) as response:
            result = json.loads(response.read(16384))
            print(json.dumps({"http_status": response.status, "idempotency_key": key, "result": result}, ensure_ascii=False))
    except urllib.error.HTTPError as error:
        # Server errors are closed public codes; never echo arbitrary source text, credentials or paths.
        try:
            body = json.loads(error.read(4096))
            code = body.get("error", {}).get("code", "request_rejected")
        except (ValueError, AttributeError):
            code = "request_rejected"
        print(json.dumps({"http_status": error.code, "error_code": code}))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
