#!/usr/bin/env python3
"""S15P31E109-826: 서비스 운영 통계 실시간 수집기.

앱 DB(robotable_app_prod)에서 AI 판독·단계 초안·모델 판·참여 신청·첫 검토 결과를 집계해 live/stats.json에 쓴다.
관리자 화면 /admin/stats.html이 이 파일을 3초마다 다시 읽는다. 판독 서버(Runpod 포드)가 영상 하나를 끝내면
app-service가 app_service.step_read를 완료로 바꾸므로, 다음 수집(최대 5초 뒤)에 숫자가 오른다.

- DB에는 OS 계정과 같은 이름의 읽기 전용 역할(robotable-monitor)로 peer 인증해 붙는다. grants.sql이 필요한 열만 연다.
- 닉네임·로그인 계정·연락처·user_id는 읽지 않는다.
- 표준 라이브러리와 psql만 쓴다(업로드 수집기 tools/upload_monitor와 같은 방식).

    python3 collect_stats.py once --out /tmp/stats.json
    python3 collect_stats.py serve --every 5          # systemd: robotable-stats.service
"""
import argparse, datetime, json, os, subprocess, sys, time

APP_DB = os.environ.get("STATS_APP_DB", "robotable_app_prod")
OUT = "/var/lib/robotable-monitor/live/stats.json"

# 판독 한 건 = app_service.step_read 한 행. state: running(진행 중) / ok(단계 있음) / empty(단계 없음) / unread(실패)
# 처리 시간 = finished_at - read_at(서버가 판독을 예약한 뒤 끝날 때까지, 사진 업로드 시간 제외), 영상 길이 = seconds
# S15P31E109-828: 운영 모델(자체 서빙) 판독만 집계한다. Claude Sonnet API로 시험한 판독과 그 단계·검토는 모든 숫자에서 뺀다.
STATS_SQL = r"""
WITH r AS (SELECT id, state, model, build_id, adapter, seconds, read_at, finished_at, record_client_id FROM app_service.step_read
            WHERE coalesce(model, requested_model, '') !~* '(claude|sonnet)'),
ok AS (SELECT * FROM r WHERE state = 'ok'),
per AS (SELECT id, record_client_id, finished_at, seconds, model,
               extract(epoch FROM finished_at - read_at) AS wall_s,
               extract(epoch FROM finished_at - read_at) / (seconds / 60.0) AS s_per_min
          FROM ok WHERE seconds > 0),
drafts AS (SELECT steps FROM app_service.step_read_draft WHERE read_id IN (SELECT id FROM r)),
-- 첫 검토(previous_review_id IS NULL)마다 끝난 방식과, 고쳐서 끝냈으면 고친 내용(review_revision.changes: [{kind, ...}])
first_review AS (
  SELECT e.kind, rv.changes
    FROM app_service.review_session s
    LEFT JOIN app_service.review_event e ON e.session_id = s.id AND e.kind IN ('accepted_unchanged', 'corrected')
    LEFT JOIN app_service.review_revision rv ON rv.id = e.linked_revision_id
   WHERE s.previous_review_id IS NULL AND s.read_id IN (SELECT id FROM r)),
fixes AS (SELECT c->>'kind' AS kind FROM first_review, jsonb_array_elements(CASE WHEN jsonb_typeof(changes) = 'array' THEN changes ELSE '[]' END) c
           WHERE first_review.kind = 'corrected')
SELECT json_build_object(
  'videos', json_build_object(
     'ok', (SELECT count(*) FROM ok),
     'empty', (SELECT count(*) FROM r WHERE state = 'empty'),
     'unread', (SELECT count(*) FROM r WHERE state = 'unread'),
     'running', (SELECT count(*) FROM r WHERE state = 'running'),
     'minutes', (SELECT round(coalesce(sum(seconds), 0) / 60.0, 1) FROM ok),
     'by_model', (SELECT coalesce(json_agg(json_build_object('model', m, 'n', n) ORDER BY n DESC), '[]')
                    FROM (SELECT coalesce(model, 'unknown') AS m, count(*) AS n FROM ok GROUP BY 1) x),
     'last_finished_at', (SELECT max(finished_at) FROM ok)),
  'segments', json_build_object(
     'drafts', (SELECT count(*) FROM drafts),
     'steps', (SELECT coalesce(sum(jsonb_array_length(steps)), 0) FROM drafts)),
  'builds', (SELECT coalesce(json_agg(json_build_object('build_id', build_id, 'model', model, 'adapter', adapter, 'first_at', first_at,
                                                        'last_at', last_at, 'n', n) ORDER BY first_at), '[]')
               FROM (SELECT build_id, min(model) AS model, min(adapter) AS adapter, min(read_at) AS first_at, max(coalesce(finished_at, read_at)) AS last_at,
                            count(*) AS n
                       FROM r WHERE build_id IS NOT NULL GROUP BY build_id) x),
  'builds_unrecorded', (SELECT count(*) FROM r WHERE build_id IS NULL),
  'participants', json_build_object(
     'registered', (SELECT count(*) FROM app_service.participation_registration),
     'planned_videos', (SELECT coalesce(sum(planned_video_count), 0) FROM app_service.participation_registration),
     'capacity', (SELECT coalesce(sum(capacity), 0) FROM app_service.participation_capacity)),
  'speed', json_build_object(
     'median_s_per_min', (SELECT round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s_per_min))::numeric, 1) FROM per),
     -- 모델마다 속도가 크게 다르다(예: 27B 약 110초/분, Sonnet 수 초/분). 화면은 지금 쓰는 모델 값을 크게 보여 준다
     'by_model', (SELECT coalesce(json_agg(json_build_object('model', m, 'n', n, 'median_s_per_min', med) ORDER BY last_at DESC), '[]')
                    FROM (SELECT coalesce(model, 'unknown') AS m, count(*) AS n, max(finished_at) AS last_at,
                                 round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s_per_min))::numeric, 1) AS med
                            FROM per GROUP BY 1) x),
     -- S15P31E109-938: 한 줄 = 영상 한 편의 판독 한 번. 1초마다 장면 읽기와 단계 묶기는 27B 호출 안에서 함께 일어나고(read·read_chunk),
     -- 그 뒤 레시피 정리(recipe)와 한국어 다듬기(ko)가 따로 돈다. 그 둘의 시간(read_usage.ms)을 나눠 보이고, 요리 이름을 붙여
     -- 같은 영상을 다시 올린 줄을 알아볼 수 있게 한다(장효준 지적 11/17: 같은 영상 두 줄이 라벨링·묶기처럼 보였다)
     'recent', (SELECT coalesce(json_agg(json_build_object('finished_at', finished_at, 'seconds', seconds,
                                    'wall_s', round(wall_s::numeric, 1), 's_per_min', round(s_per_min::numeric, 1),
                                    'model', model, 'dish', dish, 'chunks', chunks,
                                    'post_s', round(post_ms / 1000.0, 1)) ORDER BY finished_at DESC), '[]')
                  FROM (SELECT p.*, (SELECT min(rec.dish) FROM app_service.record rec WHERE rec.client_id = p.record_client_id) AS dish,
                               (SELECT count(*) FROM app_service.read_usage u WHERE u.read_id = p.id AND u.stage IN ('read', 'read_chunk')) AS chunks,
                               (SELECT coalesce(sum(u.ms), 0) FROM app_service.read_usage u WHERE u.read_id = p.id AND u.stage IN ('recipe', 'ko')) AS post_ms
                          FROM per p ORDER BY finished_at DESC LIMIT 10) x),
     -- S15P31E109-900: 2시간이 넘도록 끝나지 않은 행은 판독 중이 아니라 멈춘 판독이다(재시작으로 끊긴 판독이 8시간 넘게 "판독 중"으로 보였다)
     'running', (SELECT coalesce(json_agg(json_build_object('started_at', read_at, 'seconds', seconds) ORDER BY read_at), '[]')
                   FROM r WHERE state = 'running' AND read_at > clock_timestamp() - interval '2 hours'),
     'stalled', (SELECT count(*) FROM r WHERE state = 'running' AND read_at <= clock_timestamp() - interval '2 hours')),
  'review', (SELECT json_build_object('first_sessions', count(*),
                                      'checked', count(*) FILTER (WHERE kind IN ('accepted_unchanged', 'corrected')),
                                      'accepted', count(*) FILTER (WHERE kind = 'accepted_unchanged'),
                                      'corrected', count(*) FILTER (WHERE kind = 'corrected'),
                                      'fixes', (SELECT count(*) FROM fixes),
                                      'fixes_by_kind', (SELECT coalesce(json_object_agg(k, n), '{}')
                                                          FROM (SELECT coalesce(kind, 'other') AS k, count(*) AS n FROM fixes GROUP BY 1) x))
               FROM first_review),
  'db_now', clock_timestamp()
);
"""


def psql(db, sql):
    cmd = ["psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-d", db]
    run = subprocess.run(cmd, input="SET default_transaction_read_only = on;\n" + sql, capture_output=True, text=True, timeout=20)
    if run.returncode != 0:
        raise RuntimeError(f"{db}: {run.stderr.strip()[:300]}")
    lines = [l for l in run.stdout.splitlines() if l.strip()]
    if not lines:
        raise RuntimeError(f"{db}: 빈 응답")
    return json.loads(lines[-1])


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
        data = {"ok": True, **psql(APP_DB, STATS_SQL)}
    except Exception as e:  # 화면이 "수집 실패"를 보여 줄 수 있게 오류를 남긴다
        data = {"ok": False, "error": str(e)[:300]}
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
        print(json.dumps({"ok": d["ok"], "videos": (d.get("videos") or {}).get("ok"), "error": d.get("error")}, ensure_ascii=False))
        return 0 if d["ok"] else 1
    while True:
        started = time.monotonic()
        once(a.out)
        time.sleep(max(1.0, a.every - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())
