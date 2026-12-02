"""Local stand-in for the production nginx: /app/ -> web export (SPA fallback like try_files), /participate/ -> staged page.
/api/: unauthenticated answers like production (401), except when the cookie testlogin=1 is set, which fakes a signed-up
participant so the participate receipt (where the APK / web buttons live) can be rendered. Test-only."""
import base64, json, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP, PART, PORT = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
DOC = {"version": "v-test", "sha256": "t", "capacity": 300, "remaining_count": 120, "closed": False,
       "items": [{"key": "consent", "title": "테스트 동의", "body": "테스트", "required": True}]}
def jwt():
    enc = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    return enc({"alg": "none"}) + "." + enc({"iss": "test", "sub": "u1"}) + ".x"

class H(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def api(self):
        login = "testlogin=1" in (self.headers.get("Cookie") or "")
        p = self.path.split("?")[0]
        if p == "/api/app/v1/participation/document": return self.send_json(200, DOC)
        if p in ("/api/auth/local/capabilities", "/api/auth/email/capabilities"): return self.send_json(200, {"enabled": True})  # same as production
        if not login: return self.send_json(401, {"error": "unauthorized"})
        if p == "/api/auth/token/refresh": return self.send_json(200, {"access_token": jwt()})
        if p == "/api/app/v1/participation/me":
            return self.send_json(200, {"pledges": [{"document_version": "v-test", "document_sha256": "t"}], "planned_video_count": 2,
                                        "registration": {"privacy_erased": False}, "linked_records": [], "submissions": []})
        return self.send_json(404, {"error": "not_found"})
    def do_POST(self):
        if self.path.startswith("/api/"): return self.api()
        self.send_error(405)
    def translate_path(self, path):
        path = path.split("?")[0].split("#")[0]
        if path.startswith("/app/"):
            f = APP / path[len("/app/"):]
            return str(f if f.is_file() else APP / "index.html")
        if path.startswith("/participate/"):
            rel = path[len("/participate/"):] or "index.html"
            return str(PART / rel)
        return str(APP / "__none__")
    def do_GET(self):
        if self.path.startswith("/api/"): return self.api()
        if self.path in ("/app", "/participate"):
            self.send_response(301); self.send_header("Location", self.path + "/"); self.end_headers(); return
        return super().do_GET()

SimpleHTTPRequestHandler.extensions_map.update({".js": "application/javascript", ".mjs": "application/javascript"})
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
