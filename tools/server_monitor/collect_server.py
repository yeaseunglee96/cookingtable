#!/usr/bin/env python3
"""S15P31E109-847: 관리자 대시보드 서버 화면(#/server)용 수집기.

팀 운영 서버(k15e109)에서 돌며 live/server.json 하나를 쓴다. 화면(tools/admin_dashboard/server_view.js)은 이 파일만 읽는다.

모으는 것과 출처
1. 앱 서버 자원: /proc/stat(CPU·빼앗긴 CPU), /proc/meminfo(메모리), statvfs('/')(디스크), /proc/loadavg.
   30초마다 재고, 5분 평균을 24시간(288칸) 보관한다(history_path, 재시작해도 이어진다).
2. 판독 서버(Runpod Pod):
   - 응답 확인: 판독 주소(READER_BASE_URL)에 키 없이 GET {주소}/models를 보낸다. 401·200이면 Pod가 받고 있다는 뜻,
     404·502·연결 실패면 Pod가 없거나 꺼졌다는 뜻이다. 응답 본문은 읽지 않는다.
   - Runpod API(RUNPOD_API_KEY가 있을 때만): Pod 목록(60초)과 청구(10분). collect_overview.py와 같은 REST 호출이다.
   - 판독 Pod GPU(30초, S15P31E109-851): GraphQL latestTelemetry의 GPU 사용률·메모리 대역폭 사용률·온도·전력. 24시간 기록에 더한다.
     VRAM 점유량(GB)은 이 API에 필드가 없어 모으지 않는다(판독 서버 측 수집 필요).
     키는 이 프로세스에서만 쓰고 server.json에는 키도 오류 원문도 넣지 않는다(HTTP 코드만).
3. 판독 처리(앱 DB 두 곳, 읽기 전용 역할 robotable-monitor, grants.sql이 필요한 열만 연다):
   - 새 분석 경로(S15P31E109-783): robotable_service.request(result_kind='recipe-steps-v1')의 상태별 수와 실패 이유.
     성공하면 app_service.step_read 한 행이 생기고 analysis_result_binding으로 이어진다. 실패하면 step_read가 생기지 않아
     기존 통계(tools/stats_monitor)는 이 실패를 세지 못했다.
   - 이전 경로: analysis_result_binding에 없는 step_read(Claude·Sonnet 시험 판독 제외, 828 기준과 같음).
   - 처리 속도: 새 경로 성공 건의 영상 1분당 처리 시간(step_read.finished_at - read_at, seconds).
값을 못 읽으면 구역마다 state="error"와 화면에 그대로 보여도 되는 짧은 사유를 남긴다.

    python3 collect_server.py once --out /tmp/server.json
    python3 collect_server.py serve           # systemd: robotable-server.service
"""
import argparse, datetime as dt, json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

OUT = "/var/lib/robotable-monitor/live/server.json"
HISTORY = "/var/lib/robotable-monitor/server_history.json"
APP_DB = os.environ.get("SERVER_APP_DB", "robotable_app_prod")
SERVICE_DB = os.environ.get("SERVER_SERVICE_DB", "robotable_service_prod")
RUNPOD = "https://api.runpod.io"
KST = dt.timezone(dt.timedelta(hours=9))

EVERY_S = 30          # 자원·DB·응답 확인
BUCKET_S = 300        # 24시간 기록 한 칸 = 5분
KEEP = 288            # 24시간
EVERY_PODS_S = 60
EVERY_BILLING_S = 600


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


class ReadFailed(Exception):
    """화면에 그대로 보여도 안전한 짧은 사유만 담는다."""


# ---------- 1. 앱 서버 자원 ----------
def cpu_times(path="/proc/stat"):
    with open(path) as f:
        parts = f.readline().split()[1:]
    v = [int(x) for x in parts[:8]] + [0] * (8 - len(parts[:8]))
    user, nice, system, idle, iowait, irq, softirq, steal = v
    return {"busy": user + nice + system + irq + softirq, "idle": idle + iowait, "steal": steal}


def cpu_percent(prev, cur):
    """두 번 잰 /proc/stat 차이로 CPU 사용률과 빼앗긴 CPU(steal) 비율을 낸다."""
    d = {k: cur[k] - prev[k] for k in cur}
    total = d["busy"] + d["idle"] + d["steal"]
    if total <= 0:
        return None, None
    return round(100 * d["busy"] / total, 1), round(100 * d["steal"] / total, 1)


def meminfo(path="/proc/meminfo"):
    vals = {}
    with open(path) as f:
        for line in f:
            k, _, rest = line.partition(":")
            vals[k] = int(rest.split()[0]) * 1024
    total, avail = vals["MemTotal"], vals.get("MemAvailable", vals.get("MemFree", 0))
    return {"mem_total_gb": round(total / 2**30, 2), "mem_used_gb": round((total - avail) / 2**30, 2),
            "mem_pct": round(100 * (total - avail) / total, 1),
            "swap_used_gb": round((vals.get("SwapTotal", 0) - vals.get("SwapFree", 0)) / 2**30, 2)}


def disk(path="/"):
    s = os.statvfs(path)
    total, free = s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize
    used = total - s.f_bfree * s.f_frsize
    return {"disk_total_gb": round(total / 2**30, 1), "disk_used_gb": round(used / 2**30, 1),
            "disk_free_gb": round(free / 2**30, 1), "disk_pct": round(100 * used / (used + free), 1) if used + free else None}


def loadavg(path="/proc/loadavg"):
    with open(path) as f:
        return float(f.read().split()[0])


def uptime_s(path="/proc/uptime"):
    with open(path) as f:
        return int(float(f.read().split()[0]))


class History:
    """5분 칸마다 평균을 낸다. 칸이 끝나면 points에 붙이고 24시간이 넘은 칸은 버린다."""

    def __init__(self, path):
        self.path, self.points, self.acc = path, [], {}
        try:
            with open(path, encoding="utf-8") as f:
                self.points = [p for p in json.load(f).get("points", []) if isinstance(p, dict) and "t" in p][-KEEP:]
        except (OSError, ValueError):
            pass

    def add(self, t, sample):
        start = int(t.timestamp()) // BUCKET_S * BUCKET_S
        if self.acc and self.acc["start"] != start:
            self._close()
        if not self.acc:
            self.acc = {"start": start, "n": {}, "sum": {}, "max": {}}
        for k, v in sample.items():  # 값마다 따로 센다(자원과 GPU는 서로 다른 때에 들어올 수 있다)
            if v is None:
                continue
            self.acc["n"][k] = self.acc["n"].get(k, 0) + 1
            self.acc["sum"][k] = self.acc["sum"].get(k, 0) + v
            self.acc["max"][k] = max(self.acc["max"].get(k, v), v)

    def _close(self):
        a = self.acc
        if a["n"]:
            p = {"t": iso(dt.datetime.fromtimestamp(a["start"], dt.timezone.utc))}
            p.update({k: round(v / a["n"][k], 1) for k, v in a["sum"].items()})
            if "cpu" in a["max"]:
                p["cpu_max"] = round(a["max"]["cpu"], 1)
            if "gpu" in a["max"]:
                p["gpu_max"] = round(a["max"]["gpu"], 1)
            self.points = (self.points + [p])[-KEEP:]
            self.save()
        self.acc = {}

    def save(self):
        try:
            write_atomic(self.path, {"points": self.points}, mode=0o640)
        except OSError:
            pass

    def recent(self, now):
        start = now - dt.timedelta(hours=24)
        return [p for p in self.points if parse_time(p["t"]) >= start]


# ---------- 2. 판독 서버 ----------
POD_ID = re.compile(r"^https?://([a-z0-9]+)-\d+\.proxy\.runpod\.net", re.I)


def reader_pod_id(base_url):
    m = POD_ID.match(base_url or "")
    return m.group(1) if m else None


def probe_reader(base_url, timeout=8):
    """키 없이 판독 주소에 GET. 본문은 읽지 않는다. 401/403/200 = Pod가 받고 있음."""
    if not base_url:
        return {"state": "error", "error": "판독 주소 설정 없음(READER_BASE_URL)"}
    url = base_url.rstrip("/") + "/models"
    t0 = time.monotonic()
    code = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "robotable-admin-server"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except (urllib.error.URLError, TimeoutError, OSError):
        code = 0
    ms = int((time.monotonic() - t0) * 1000)
    up = code in (200, 401, 403)
    reason = None if up else ("연결 실패" if code == 0 else f"응답 {code}(Pod가 없거나 꺼짐)")
    return {"state": "ok", "up": up, "code": code, "ms": ms, "reason": reason}


RUNPOD_HTTP = {401: "Runpod 읽기 키 인증 거부(401)", 403: "Runpod 읽기 키 권한 부족(403)", 429: "Runpod 호출 한도 초과(429)"}


def runpod_get(path, key, query=None):
    url = f"{RUNPOD}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "robotable-admin-server"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ReadFailed(RUNPOD_HTTP.get(e.code, f"Runpod 응답 {e.code}")) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ReadFailed("Runpod 연결 실패") from None
    except ValueError:
        raise ReadFailed("Runpod 응답 해석 실패") from None


def summarize_pods(raw, now, reader_id):
    """비용이 나가는 Pod만. collect_overview.summarize_pods와 같은 기준에 판독 Pod 표시를 더했다."""
    pods = []
    for p in raw:
        if p.get("status") not in ("PROVISIONING", "STARTING", "RUNNING"):
            continue
        started = p.get("startedAt")
        elapsed = max(0, int((now - parse_time(started)).total_seconds())) if started else None
        cost, gpu = p.get("cost"), p.get("gpu") or {}
        pods.append({"id": p.get("id"), "name": p.get("name"), "status": p["status"], "gpu": gpu.get("id"),
                     "gpu_count": gpu.get("count"), "usd_per_hour": cost, "started_at": started, "elapsed_s": elapsed,
                     "usd_so_far": round(elapsed / 3600 * cost, 2) if elapsed is not None and cost is not None else None,
                     "reader": bool(reader_id) and p.get("id") == reader_id})
        # S15P31E109-871: 판독 Pod가 어떤 가중치를 올렸는지(VLLM_MODEL_PATH)만 꺼낸다. 다른 환경 변수(키)는 옮기지 않는다
        if pods[-1]["reader"]:
            pods[-1]["model_path"] = (p.get("env") or {}).get("VLLM_MODEL_PATH")
    pods.sort(key=lambda p: (not p["reader"], p["started_at"] or ""))
    known = [p["usd_per_hour"] for p in pods if p["usd_per_hour"] is not None]
    return {"pods": pods, "usd_per_hour": round(sum(known), 3), "cost_unknown": len(known) != len(pods)}


def read_pods(key, now, reader_id):
    raw, cursor = [], None
    while True:
        body = runpod_get("/v2/pods", key, {"cursor": cursor} if cursor else None)
        raw += body.get("pods", [])
        page = body.get("pagination") or {}
        if not page.get("hasNextPage"):
            return summarize_pods(raw, now, reader_id)
        cursor = page.get("nextCursor")


def billing_sums(records, now):
    """시간 단위 청구 기록을 한국 시간 기준 오늘(0시부터)과 이번 주(월요일 0시부터)로 더한다."""
    local = now.astimezone(KST)
    day0 = local.replace(hour=0, minute=0, second=0, microsecond=0)
    week0 = day0 - dt.timedelta(days=day0.weekday())
    today = week = 0.0
    through = None
    for r in records:
        start = parse_time(r["startTime"])
        amount = float(r.get("totalAmount") or 0)
        if start >= week0:
            week += amount
        if start >= day0:
            today += amount
        end = r.get("endTime")
        if amount and end and (through is None or end > through):
            through = end
    return {"usd_today": round(today, 2), "usd_week": round(week, 2), "through": through,
            "day_start": iso(day0), "week_start": iso(week0)}


def read_billing(key, now):
    body = runpod_get("/v2/billing", key, {"bucketSize": "hour", "lastN": 192})
    return billing_sums(body.get("records") or [], now)


GPU_QUERY = """query($id: String!) { pod(input: {podId: $id}) { latestTelemetry { time averageGpuMetrics {
  percentUtilization memoryUtilization temperatureCelcius powerWatts } } } }"""


def runpod_graphql(key, query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(f"{RUNPOD}/graphql", data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "robotable-admin-server"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            out = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ReadFailed(RUNPOD_HTTP.get(e.code, f"Runpod GraphQL 응답 {e.code}")) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ReadFailed("Runpod 연결 실패") from None
    except ValueError:
        raise ReadFailed("Runpod 응답 해석 실패") from None
    if out.get("errors"):
        raise ReadFailed("Runpod GraphQL 오류(키에 GraphQL 읽기 권한이 없거나 질의가 거부됨)")
    return out.get("data") or {}


def summarize_gpu(data, now):
    """판독 Pod GPU 지표. memoryUtilization은 VRAM 점유율이 아니라 메모리 대역폭 사용률(nvidia-smi utilization.memory)이다.
    27B 모델이 VRAM 대부분을 차지한 유휴 시점에도 0으로 나온다(2026-11-16 확인). VRAM 점유량 필드는 API에 없다."""
    tele = ((data.get("pod") or {}).get("latestTelemetry")) or {}
    g = tele.get("averageGpuMetrics") or {}
    if not tele or g.get("percentUtilization") is None:
        raise ReadFailed("Runpod가 판독 Pod GPU 지표를 아직 주지 않음(Pod가 꺼졌거나 막 켜짐)")
    at = tele.get("time")
    age = int((now - parse_time(at)).total_seconds()) if at else None
    return {"util_pct": g.get("percentUtilization"), "mem_bw_pct": g.get("memoryUtilization"),
            "temp_c": g.get("temperatureCelcius"), "power_w": g.get("powerWatts"), "measured_at": at, "age_s": age}


POD_GPU_FILE = os.environ.get("POD_GPU_FILE", "/var/lib/robotable-monitor/pod_gpu.json")
POD_GPU_FRESH_S = 90  # Pod는 15초마다 보낸다. 이보다 오래되면 VRAM을 "미수집"으로 둔다


def read_pod_gpu(path, now):
    """S15P31E109-933: 판독 Pod가 nvidia-smi로 재서 직접 보낸 값(gpu_ingest.py가 쓴 파일). 없거나 오래되면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    got = d.get("received_at")
    if not isinstance(got, (int, float)):
        return None
    age = int(now.timestamp() - got)
    return {**d, "age_s": age} if 0 <= age <= POD_GPU_FRESH_S else None


def merge_pod_gpu(gpu, pod):
    """Runpod 측정값에 Pod가 보낸 VRAM을 더한다. Runpod 값을 못 읽었으면 Pod 값만으로 채운다."""
    if not pod:
        return gpu
    vram = {"vram_used_gib": pod["vram_used_gib"], "vram_total_gib": pod["vram_total_gib"], "vram_age_s": pod["age_s"], "vram_source": "pod"}
    if gpu.get("state") == "ok":
        return {**gpu, **vram}
    return {"state": "ok", "util_pct": pod.get("util_pct"), "mem_bw_pct": None, "temp_c": pod.get("temp_c"),
            "power_w": pod.get("power_w"), "measured_at": iso(dt.datetime.fromtimestamp(pod["received_at"], dt.timezone.utc)),
            "age_s": pod["age_s"], "source": "pod", **vram}


def read_gpu(key, pod_id, now):
    if not pod_id:
        raise ReadFailed("판독 Pod를 가릴 주소 설정이 없음")
    return summarize_gpu(runpod_graphql(key, GPU_QUERY, {"id": pod_id}), now)


# ---------- 3. 판독 처리 ----------
SERVICE_SQL = r"""
WITH q AS (SELECT state, error_code, accepted_at, updated_at, published_at, stage_code, completed_units, total_units
             FROM robotable_service.request WHERE result_kind = 'recipe-steps-v1'),
day0 AS (SELECT (date_trunc('day', now() AT TIME ZONE 'Asia/Seoul') AT TIME ZONE 'Asia/Seoul') AS t)
SELECT json_build_object(
  'by_state', (SELECT coalesce(json_object_agg(state, n), '{}') FROM (SELECT state, count(*) AS n FROM q GROUP BY 1) x),
  'failed_by_code', (SELECT coalesce(json_object_agg(c, n), '{}')
                       FROM (SELECT coalesce(error_code, 'unknown') AS c, count(*) AS n FROM q WHERE state = 'failed' GROUP BY 1) x),
  'today', (SELECT json_build_object('succeeded', count(*) FILTER (WHERE state = 'succeeded'),
                                     'failed', count(*) FILTER (WHERE state = 'failed'))
              FROM q, day0 WHERE q.updated_at >= day0.t),
  'running', (SELECT coalesce(json_agg(json_build_object('state', state, 'stage', stage_code, 'done', completed_units,
                                       'total', total_units, 'accepted_at', accepted_at) ORDER BY accepted_at), '[]')
                FROM q WHERE state IN ('queued', 'running', 'publishing')),
  'recent', (SELECT coalesce(json_agg(json_build_object('state', state, 'error', error_code, 'accepted_at', accepted_at,
                                      'finished_at', updated_at,
                                      'wall_s', round(extract(epoch FROM updated_at - accepted_at)::numeric, 0))
                                      ORDER BY updated_at DESC), '[]')
               FROM (SELECT * FROM q WHERE state IN ('succeeded', 'failed') ORDER BY updated_at DESC LIMIT 8) x),
  'db_now', clock_timestamp());
"""

APP_SQL = r"""
WITH r AS (SELECT s.id, s.state, s.seconds, s.read_at, s.finished_at, (b.read_id IS NOT NULL) AS bound
             FROM app_service.step_read s LEFT JOIN app_service.analysis_result_binding b ON b.read_id = s.id
            WHERE coalesce(s.model, s.requested_model, '') !~* '(claude|sonnet)'),
per AS (SELECT finished_at, seconds, extract(epoch FROM finished_at - read_at) / (seconds / 60.0) AS s_per_min
          FROM r WHERE bound AND state = 'ok' AND seconds > 0 AND finished_at IS NOT NULL)
SELECT json_build_object(
  'legacy', (SELECT json_build_object('ok', count(*) FILTER (WHERE state = 'ok'), 'empty', count(*) FILTER (WHERE state = 'empty'),
                                      'unread', count(*) FILTER (WHERE state = 'unread'), 'running', count(*) FILTER (WHERE state = 'running'))
               FROM r WHERE NOT bound),
  'speed', json_build_object(
     'n', (SELECT count(*) FROM per),
     'median_s_per_min', (SELECT round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s_per_min))::numeric, 1) FROM per),
     'recent', (SELECT coalesce(json_agg(json_build_object('finished_at', finished_at, 'seconds', seconds,
                                         's_per_min', round(s_per_min::numeric, 1)) ORDER BY finished_at DESC), '[]')
                  FROM (SELECT * FROM per ORDER BY finished_at DESC LIMIT 10) x)));
"""


def psql(db, sql):
    cmd = ["psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-d", db]
    try:
        run = subprocess.run(cmd, input="SET default_transaction_read_only = on;\n" + sql, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        raise ReadFailed(f"{db} 접속 실패") from None
    if run.returncode != 0:
        err = run.stderr.strip().splitlines()
        msg = err[0][:160] if err else f"종료 코드 {run.returncode}"
        raise ReadFailed(f"{db}: {msg}")
    lines = [l for l in run.stdout.splitlines() if l.strip()]
    if not lines:
        raise ReadFailed(f"{db}: 빈 응답")
    return json.loads(lines[-1])


def combine_processing(svc, app):
    """새 경로와 이전 경로를 더해 화면의 진행 중·성공·실패 세 숫자를 만든다. 원래 값도 함께 남긴다."""
    s, l = svc["by_state"], app["legacy"]
    return {
        "running": s.get("queued", 0) + s.get("running", 0) + s.get("publishing", 0) + l["running"],
        "succeeded": s.get("succeeded", 0) + l["ok"] + l["empty"],
        "failed": s.get("failed", 0) + l["unread"],
        "new_path": svc, "legacy": l, "speed": app["speed"],
    }


# ---------- 쓰기와 반복 ----------
def write_atomic(path, obj, mode=0o644):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def section(fn):
    """구역 하나를 읽는다. 실패하면 화면에 보여도 되는 사유만 남긴다."""
    try:
        return {"state": "ok", **fn()}
    except ReadFailed as e:
        return {"state": "error", "error": str(e)}
    except Exception as e:  # 예상 못 한 오류도 화면에는 종류만
        return {"state": "error", "error": f"수집기 오류({type(e).__name__})"}


class Collector:
    def __init__(self, out, history_path):
        self.out, self.hist = out, History(history_path)
        self.prev_cpu = None
        self.key = os.environ.get("RUNPOD_API_KEY") or None
        self.base = os.environ.get("READER_BASE_URL") or None
        self.reader_id = reader_pod_id(self.base)
        self.pods = self.billing = None
        self.pods_at = self.billing_at = 0.0

    def host(self, now):
        cur = cpu_times()
        cpu = steal = None
        if self.prev_cpu:
            cpu, steal = cpu_percent(self.prev_cpu, cur)
        self.prev_cpu = cur
        h = {"cpu_pct": cpu, "steal_pct": steal, "ncpu": os.cpu_count(), "load1": loadavg(), "uptime_s": uptime_s(), **meminfo(), **disk("/")}
        if cpu is not None:
            self.hist.add(now, {"cpu": cpu, "steal": steal, "mem": h["mem_pct"], "disk": h["disk_pct"]})
        h["history"] = self.hist.recent(now)
        h["bucket_s"] = BUCKET_S
        return h

    def runpod(self, now):
        mono = time.monotonic()
        if not self.key:
            return {"state": "error", "error": "서버에 Runpod 읽기 키가 없음"}, {"state": "error", "error": "서버에 Runpod 읽기 키가 없음"}
        if self.pods is None or mono - self.pods_at >= EVERY_PODS_S:
            prev = self.pods
            self.pods = section(lambda: read_pods(self.key, now, self.reader_id))
            if self.pods["state"] == "ok":
                self.pods["data_at"] = iso(now)
            elif prev and prev.get("data_at"):  # 직전 값을 남겨 화면이 오래된 값임을 밝힐 수 있게
                self.pods.update({k: v for k, v in prev.items() if k not in ("state", "error")})
            self.pods_at = mono
        if self.billing is None or mono - self.billing_at >= EVERY_BILLING_S:
            prev = self.billing
            self.billing = section(lambda: read_billing(self.key, now))
            if self.billing["state"] == "ok":
                self.billing["data_at"] = iso(now)
            elif prev and prev.get("data_at"):
                self.billing.update({k: v for k, v in prev.items() if k not in ("state", "error")})
            self.billing_at = mono
        return self.pods, self.billing

    def once(self):
        now = now_utc()
        pods, billing = self.runpod(now)
        gpu = section(lambda: read_gpu(self.key, self.reader_id, now)) if self.key else {"state": "error", "error": "서버에 Runpod 읽기 키가 없음"}
        gpu = merge_pod_gpu(gpu, read_pod_gpu(POD_GPU_FILE, now))
        if gpu["state"] == "ok":
            self.hist.add(now, {"gpu": gpu["util_pct"], "gpu_mem_bw": gpu["mem_bw_pct"], "vram_gib": gpu.get("vram_used_gib")})
        data = {
            "generated_at": iso(now),
            "host": section(lambda: self.host(now)),
            "reader": {"probe": section(lambda: probe_reader(self.base)), "pod_id": self.reader_id, "pods": pods, "billing": billing, "gpu": gpu},
            "processing": section(lambda: combine_processing(psql(SERVICE_DB, SERVICE_SQL), psql(APP_DB, APP_SQL))),
        }
        write_atomic(self.out, data)
        return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["once", "serve"])
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--history", default=HISTORY)
    ap.add_argument("--every", type=float, default=EVERY_S)
    a = ap.parse_args()
    c = Collector(a.out, a.history)
    if a.mode == "once":
        c.prev_cpu = cpu_times()
        time.sleep(1)  # CPU 사용률은 두 번 재야 나온다
        d = c.once()
        print(json.dumps({k: d[k]["state"] for k in ("host", "processing")} | {k: d["reader"][k]["state"] for k in ("probe", "pods", "billing", "gpu")},
                         ensure_ascii=False))
        return 0
    c.prev_cpu = cpu_times()
    time.sleep(2)
    while True:
        started = time.monotonic()
        c.once()
        time.sleep(max(1.0, a.every - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())
