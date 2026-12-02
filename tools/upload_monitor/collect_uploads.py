#!/usr/bin/env python3
"""S15P31E109-572: 영상 업로드 실시간 확인 수집기.

영상 서버 DB(robotable_service_prod)의 최근 업로드 세션·조각·확정 영상과, 앱 DB(robotable_app_prod)의 기록 연결·학습 동의를
읽어 하나로 묶고 live/uploads.json에 쓴다. 관리자 화면 /admin/uploads.html이 이 파일을 3초마다 다시 읽는다.

- DB에는 OS 계정과 같은 이름의 읽기 전용 역할(robotable-monitor, grants.sql)로 peer 인증해 붙는다. postgres 관리자 권한은 쓰지 않는다.
- 닉네임·로그인 계정(owner_id)은 읽지 않는다(grants.sql이 열 단위로만 허용한다).
- 표준 라이브러리와 psql만 쓴다.

    python3 collect_uploads.py once --out /tmp/uploads.json
    python3 collect_uploads.py serve --every 5          # systemd: robotable-uploads.service
"""
import argparse, datetime, json, os, subprocess, sys, time

APP_DB = os.environ.get("UPLOADS_APP_DB", "robotable_app_prod")
SVC_DB = os.environ.get("UPLOADS_SERVICE_DB", "robotable_service_prod")
OUT = "/var/lib/robotable-monitor/live/uploads.json"
LIMIT = 12

SERVICE_SQL = """
SELECT coalesce(json_agg(row_to_json(x) ORDER BY x.created_at DESC), '[]') FROM (
  SELECT s.id AS upload_id, s.size_bytes, s.sha256, s.chunk_bytes, s.part_count, s.state, s.created_at, s.finalized_at, s.purged_at,
         (SELECT json_build_object('received', count(*), 'bytes', coalesce(sum(p.size_bytes), 0), 'last_at', max(p.received_at))
            FROM robotable_service.upload_part p WHERE p.upload_id = s.id) AS parts,
         (SELECT json_build_object('state', m.state, 'size_bytes', m.size_bytes, 'sha256', m.sha256, 'finalized_at', m.finalized_at,
                                   'purged_at', m.purged_at, 'info', m.media_json::json)
            FROM robotable_service.media_input m WHERE m.id = coalesce(s.input_id, s.id)) AS media
    FROM robotable_service.upload_session s
   ORDER BY s.created_at DESC LIMIT %d) x;
""" % LIMIT

APP_SQL = """
SELECT json_build_object(
  'videos', (SELECT coalesce(json_agg(json_build_object(
                'upload_id', v.upload_id, 'size_bytes', v.size_bytes, 'sha256', v.sha256, 'registered_at', v.registered_at,
                'finalized_at', v.finalized_at, 'superseded_at', v.superseded_at, 'purged_at', v.purged_at, 'purge_reason', v.purge_reason,
                'record', json_build_object('client_id', r.client_id, 'dish', r.dish, 'duration_s', r.duration_s),
                'consent_now', (SELECT c.train FROM app_service.consent_event c WHERE c.record_id = v.record_id ORDER BY c.seq DESC LIMIT 1),
                'consent_at', (SELECT c.changed_at FROM app_service.consent_event c WHERE c.record_id = v.record_id ORDER BY c.seq DESC LIMIT 1),
                'trainable', EXISTS (SELECT 1 FROM app_service.trainable_record t WHERE t.record_id = v.record_id))
              ORDER BY v.registered_at DESC), '[]')
               FROM app_service.record_video v LEFT JOIN app_service.record r ON r.id = v.record_id
              WHERE v.upload_id = ANY (string_to_array(:'ids', ',')::uuid[])
                 OR v.upload_id IN (SELECT upload_id FROM app_service.record_video ORDER BY registered_at DESC LIMIT %d)),
  'totals', json_build_object(
     'videos_kept', (SELECT count(*) FROM app_service.record_video WHERE purged_at IS NULL AND superseded_at IS NULL),
     'videos_all', (SELECT count(*) FROM app_service.record_video))
);
""" % LIMIT

NO_IDS = "00000000-0000-0000-0000-000000000000"


def psql(db, sql, **variables):
    cmd = ["psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-d", db]
    for k, v in variables.items():
        cmd += ["-v", f"{k}={v}"]
    run = subprocess.run(cmd, input="SET default_transaction_read_only = on;\n" + sql, capture_output=True, text=True, timeout=20)
    if run.returncode != 0:
        raise RuntimeError(f"{db}: {run.stderr.strip()[:300]}")
    lines = [l for l in run.stdout.splitlines() if l.strip()]
    if not lines:
        raise RuntimeError(f"{db}: 빈 응답")
    return json.loads(lines[-1])


def merge(sessions, app):
    """영상 서버의 업로드 세션마다 앱 DB의 연결을 붙인다. 앱 DB에만 있는 것(오래된 세션)도 뒤에 남긴다."""
    by_id = {v["upload_id"]: v for v in app.get("videos") or []}
    out = []
    for s in sessions or []:
        out.append({**s, "app": by_id.pop(s["upload_id"], None)})
    for v in by_id.values():
        # Legacy flag means absent from this limited query, not absent from the service database.
        out.append({"upload_id": v["upload_id"], "app": v, "missing_in_service": True,
                    "service_lookup": "recent_window_unmatched"})
    return out


def collect():
    sessions = psql(SVC_DB, SERVICE_SQL)
    ids = ",".join(s["upload_id"] for s in sessions) or NO_IDS
    app = psql(APP_DB, APP_SQL, ids=ids)
    return {"ok": True, "uploads": merge(sessions, app), "totals": app.get("totals"), "sessions_shown": len(sessions)}


def write_atomic(path, obj):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass


def once(out):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    try:
        data = collect()
    except Exception as e:  # 화면이 "수집 실패"를 보여 줄 수 있게 남긴다. 이전 값을 지우지는 않는다(uploads 없이 오류만)
        data = {"ok": False, "error": str(e)[:300], "uploads": None}
    data["generated_at"] = now
    write_atomic(out, data)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["once", "serve"])
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--every", type=float, default=5)
    a = ap.parse_args()
    if a.mode == "once":
        d = once(a.out)
        print(json.dumps({"ok": d["ok"], "uploads": len(d["uploads"] or []), "error": d.get("error")}, ensure_ascii=False))
        return 0 if d["ok"] else 1
    while True:
        started = time.monotonic()
        once(a.out)
        time.sleep(max(1.0, a.every - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())
