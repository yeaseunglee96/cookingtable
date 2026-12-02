package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.HandlerExceptionResolver;
import org.springframework.web.servlet.ModelAndView;

/**
 * 오류 리포트 (S15P31E109-537): 생성이 실패하면 무엇이(기능·단계·기록), 언제, 왜(메시지·코드 위치) 실패했는지 app_service.error_report 에 한 줄 남기고,
 * 관리자 대시보드가 모아 보고 처리 상태(new 새 오류 / seen 확인함 / fixed 고침)를 적을 수 있게 한다.
 * <ul>
 * <li>서버 쪽: 요청을 처리하다 난 예외를 여기서 먼저 본다(응답은 바꾸지 않고 기록만 한다). 500 대는 모든 경로에서, 400 대는 생성 경로(/publish, /read)에서만
 *     남긴다. 로그인 문제(401·403)와 없는 주소(404)는 남기지 않는다.</li>
 * <li>앱 쪽: {@link ClientErrors} 가 받은 보고를 {@link #fromApp} 으로 넘긴다.</li>
 * <li>바깥 서비스(S15P31E109-769): Anthropic 의 크레딧·키·429·529, YouTube 하루 올리기 한도, Google 음성의 결제·한도 문제는 {@link #fromProvider} 로
 *     "provider:서비스:종류" 단계 하나로 묶여 남는다(같은 종류는 {@link #PROVIDER_QUIET_MINUTES}분에 한 줄).</li>
 * <li>관리자 API: GET /api/app/v1/admin/error-reports, PATCH /api/app/v1/admin/error-groups/{fingerprint}. X-Admin-Key 머리말이 app.admin-key
 *     (환경 변수 APP_ADMIN_KEY)와 같아야 한다. 키를 주지 않은 서버에서는 두 주소가 없는 것처럼 404 로 답한다.</li>
 * </ul>
 * 사용자 id·닉네임·토큰은 저장하지 않는다. 기록이 넘치지 않게 1분에 120줄까지만 남긴다. 기록이 실패해도 원래 요청의 응답은 그대로다.
 */
@RestController
@RequestMapping("/api/app/v1/admin")
class ErrorReports implements HandlerExceptionResolver, Ordered {
    private static final Logger log = LoggerFactory.getLogger(ErrorReports.class);
    static final int PER_MINUTE = 120, MAX_MESSAGE = 500;
    static final Set<String> FEATURES = Set.of("short", "card", "post", "read", "publish", "other"), STATUSES = Set.of("new", "seen", "fixed");

    private final JdbcTemplate db;
    private final AtomicLong minute = new AtomicLong();
    private final AtomicInteger count = new AtomicInteger();

    @Value("${app.admin-key:}")
    String adminKey;

    ErrorReports(JdbcTemplate db) { this.db = db; }

    // ---------- 서버가 잡은 오류 ----------
    @Override public int getOrder() { return Ordered.HIGHEST_PRECEDENCE; }

    /** 기록만 하고 null 을 돌려준다: 응답은 뒤의 처리기가 지금까지와 똑같이 만든다. */
    @Override
    public ModelAndView resolveException(HttpServletRequest req, HttpServletResponse res, Object handler, Exception ex) {
        try {
            if (ex instanceof ProviderIssue.Refusal) return null;   // S15P31E109-769: 바깥 서비스의 거절은 이미 서비스·종류와 함께 남겼다(fromProvider)
            String path = req.getRequestURI();
            int status = statusOf(ex);
            if (!worthKeeping(path, status)) return null;
            String stage = req.getMethod() + " " + shape(path);
            String cls = ex.getClass().getSimpleName().isEmpty() ? ex.getClass().getName() : ex.getClass().getSimpleName();
            String why = ex instanceof ResponseStatusException r ? (r.getReason() == null ? r.getStatusCode().toString() : r.getReason()) : ex.getMessage() == null || ex.getMessage().isBlank() ? cls : ex.getMessage();   // 메시지 없는 예외(NullPointerException 등)는 종류 이름으로
            String at = location(ex);
            save("server", featureOf(path), stage, null, status, cls, why, at, null, null, String.join("|", "server", stage, String.valueOf(status), cls, at));
        } catch (Exception e) {
            log.warn("error report not saved: {}", e.getClass().getSimpleName());
        }
        return null;
    }

    static int statusOf(Exception ex) {
        if (ex instanceof ErrorResponse e) return e.getStatusCode().value();   // ResponseStatusException 과 Spring 의 요청 오류(400·405·413·415 …)
        // S15P31E109-690: 코드로 답하는 거절({"error": code})도 그 상태 그대로 본다. 전에는 500 으로 보아 리워드 거절·지운 기록 410·판독 한도 429가
        // 서버 오류로 쌓였다
        if (ex instanceof Reward.Refusal r) return r.status.value();
        if (ex instanceof StepReader.Limit) return 429;
        // 읽을 수 없는 본문·형이 안 맞는 값: Spring 이 400 으로 답하지만 ErrorResponse 는 아니다
        if (ex instanceof org.springframework.http.converter.HttpMessageNotReadableException || ex instanceof org.springframework.beans.TypeMismatchException
            || ex instanceof org.springframework.validation.BindException) return 400;
        return 500;
    }

    static boolean worthKeeping(String path, int status) {
        if (path == null || path.startsWith("/api/app/v1/admin") || path.endsWith("/client-errors")) return false;
        if (status >= 500) return true;
        if (status == 401 || status == 403 || status == 404) return false;
        return status >= 400 && (path.startsWith("/api/app/v1/publish") || path.startsWith("/api/app/v1/read"));
    }

    static String featureOf(String path) {
        if (path.startsWith("/api/app/v1/publish/short")) return "short";
        if (path.startsWith("/api/app/v1/read")) return "read";
        if (path.startsWith("/api/app/v1/publish")) return "publish";
        return "other";
    }

    /** 주소 속의 id(숫자, 긴 16진수, 기록 id)를 {id} 로 바꿔 같은 주소끼리 묶이게 한다. */
    static String shape(String path) {
        var out = new StringBuilder();
        String[] parts = path.split("/");
        for (int i = 1; i < parts.length; i++) {
            String p = parts[i];
            boolean id = p.matches("\\d+") || p.matches("[0-9a-fA-F-]{16,}") || (i > 1 && Set.of("records", "media", "friends").contains(parts[i - 1]));
            out.append('/').append(id ? "{id}" : p);
        }
        return out.length() > 120 ? out.substring(0, 120) : out.toString();
    }

    /** 우리 코드(com.robotable)에서 예외가 난 첫 자리: "ShortRender.cards:173". 없으면 맨 위 자리. */
    static String location(Throwable ex) {
        StackTraceElement[] st = ex.getStackTrace();
        if (st == null || st.length == 0) return "";
        StackTraceElement pick = st[0];
        for (StackTraceElement e : st) if (e.getClassName().startsWith("com.robotable.")) { pick = e; break; }
        String cls = pick.getClassName();
        return cls.substring(cls.lastIndexOf('.') + 1) + "." + pick.getMethodName() + ":" + pick.getLineNumber();
    }

    // ---------- 앱이 보낸 오류 ----------
    /** {@link ClientErrors} 가 부른다. feature 가 비면 where 의 앞말로 정한다. 숫자만 다른 메시지는 한 묶음이 된다. */
    void fromApp(String where, String message, String feature, String recordId, Integer status, String appVersion, String platform) {
        try {
            String f = feature != null && FEATURES.contains(feature) ? feature : featureOfWhere(where);
            save("app", f, where, recordId, status, null, message, null, appVersion, platform,
                String.join("|", "app", f, where, String.valueOf(status), message.replaceAll("\\d+", "#")));
        } catch (Exception e) {
            log.warn("error report not saved: {}", e.getClass().getSimpleName());
        }
    }

    static String featureOfWhere(String where) {
        String w = where == null ? "" : where.toLowerCase();
        if (w.startsWith("short")) return "short";
        if (w.startsWith("card") || w.startsWith("sns")) return "card";
        if (w.startsWith("blog") || w.startsWith("cafe") || w.startsWith("post")) return "post";
        if (w.startsWith("analyze") || w.startsWith("read")) return "read";
        if (w.startsWith("publish")) return "publish";
        return "other";
    }

    // ---------- 바깥 서비스가 막혔을 때 (S15P31E109-769) ----------
    /** 같은 서비스·종류의 실패는 이 시간(분) 안에 한 줄만 남긴다: 서비스가 멈추면 사용자 수만큼 같은 줄이 쌓이기 때문 */
    static final int PROVIDER_QUIET_MINUTES = 10;

    /**
     * Anthropic·YouTube·Google 음성 같은 바깥 서비스가 거절하거나 멈췄다({@link ProviderIssue}). 관리자 오류 리포트에 서비스·종류와 함께 한 줄 남는다:
     * 단계(stage)가 "provider:서비스:종류"이고 같은 서비스·종류는 한 묶음이다(응답 코드가 달라도). 묶음마다 {@link #PROVIDER_QUIET_MINUTES}분에
     * 한 줄만 남기므로 묶음의 "몇 번"은 그 시간 칸의 수이고, 처음·마지막으로 난 때가 멈춘 기간이다. 사용자·요청 내용은 남기지 않는다.
     * 1분 120줄 한도에는 세지 않는다(다른 오류가 넘쳐도 서비스가 막힌 사실은 남아야 한다). 남기지 못해도 원래 요청의 응답은 그대로다.
     */
    void fromProvider(ProviderIssue.Issue issue, String feature, String where) {
        try {
            String fp = fingerprint(String.join("|", "provider", issue.provider(), issue.kind()));
            Integer recent = db.queryForObject("SELECT count(*) FROM app_service.error_report WHERE fingerprint = ? AND occurred_at > now() - make_interval(mins => ?)",
                Integer.class, fp, PROVIDER_QUIET_MINUTES);
            if (recent != null && recent > 0) return;
            insert("server", FEATURES.contains(feature) ? feature : "other", issue.stage(), null, issue.http() > 0 ? issue.http() : null, "ProviderFailure",
                issue.admin(), where, null, null, fp);
        } catch (Exception e) {
            log.warn("provider error report not saved: {}", e.getClass().getSimpleName());
        }
    }

    private void save(String source, String feature, String stage, String recordId, Integer status, String cls, String message, String location,
                      String appVersion, String platform, String key) throws Exception {
        long now = System.currentTimeMillis() / 60000;
        if (minute.getAndSet(now) != now) count.set(0);
        if (count.incrementAndGet() > PER_MINUTE) return;
        insert(source, feature, stage, recordId, status, cls, message, location, appVersion, platform, fingerprint(key));
    }

    private static String fingerprint(String key) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(key.getBytes(StandardCharsets.UTF_8))).substring(0, 16);
    }

    private void insert(String source, String feature, String stage, String recordId, Integer status, String cls, String message, String location,
                        String appVersion, String platform, String fp) {
        db.update("""
            INSERT INTO app_service.error_report(source, feature, stage, record_id, http_status, error_class, message, location, app_version, platform, fingerprint)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            source, feature, cut(stage, 120), cut(recordId, 80), status, cut(cls, 80), cut(message, MAX_MESSAGE), cut(location, 120), cut(appVersion, 20), cut(platform, 10), fp);
    }

    static String cut(String s, int max) {
        if (s == null) return null;
        String t = s.replaceAll("\\p{Cntrl}", " ").strip();
        return t.length() > max ? t.substring(0, max) : t;
    }

    // ---------- 관리자 API ----------
    private void admin(String key) {
        if (adminKey == null || adminKey.isBlank()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if (key == null || !MessageDigest.isEqual(key.getBytes(StandardCharsets.UTF_8), adminKey.getBytes(StandardCharsets.UTF_8)))
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
    }

    /**
     * 최근 days 일(1~90, 기본 14) 동안의 오류를 묶음별로: 몇 번, 처음·마지막 시각, 가장 최근 메시지, 처리 상태, 최근 5건.
     * state 는 new / seen / fixed / reopened(고침으로 표시한 뒤 또 난 것). 많이 난 순서가 아니라 최근에 난 순서다.
     */
    @GetMapping("/error-reports")
    Map<String, Object> list(@RequestHeader(name = "X-Admin-Key", required = false) String key, @RequestParam(defaultValue = "14") int days) {
        admin(key);
        int d = Math.max(1, Math.min(90, days));
        List<Map<String, Object>> groups = new ArrayList<>();
        db.query("""
            WITH recent AS (SELECT * FROM app_service.error_report WHERE occurred_at > now() - make_interval(days => ?)),
                 latest AS (SELECT DISTINCT ON (fingerprint) * FROM recent ORDER BY fingerprint, occurred_at DESC, id DESC),
                 agg AS (SELECT fingerprint, count(*) AS n, min(occurred_at) AS first_at, max(occurred_at) AS last_at,
                                count(DISTINCT record_id) AS records FROM recent GROUP BY fingerprint)
            SELECT l.fingerprint, l.source, l.feature, l.stage, l.http_status, l.error_class, l.message, l.location, a.n, a.records,
                   to_char(a.first_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), to_char(a.last_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
                   coalesce(g.status, 'new'), coalesce(g.note, ''), (g.status = 'fixed' AND a.last_at > g.status_at) AS reopened
            FROM latest l JOIN agg a USING (fingerprint) LEFT JOIN app_service.error_group g USING (fingerprint)
            ORDER BY a.last_at DESC LIMIT 200""",
            (x) -> {
                var g = new LinkedHashMap<String, Object>();
                g.put("fingerprint", x.getString(1)); g.put("source", x.getString(2)); g.put("feature", x.getString(3)); g.put("stage", x.getString(4));
                g.put("http_status", x.getObject(5)); g.put("error_class", x.getString(6)); g.put("message", x.getString(7)); g.put("location", x.getString(8));
                g.put("count", x.getLong(9)); g.put("records", x.getLong(10)); g.put("first_at", x.getString(11)); g.put("last_at", x.getString(12));
                g.put("state", x.getBoolean(15) ? "reopened" : x.getString(13)); g.put("note", x.getString(14));
                groups.add(g);
            }, d);
        for (Map<String, Object> g : groups) {
            g.put("recent", db.query("""
                SELECT to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), message, record_id, http_status, platform, app_version
                FROM app_service.error_report WHERE fingerprint = ? ORDER BY occurred_at DESC, id DESC LIMIT 5""",
                (x, i) -> {
                    var r = new LinkedHashMap<String, Object>();
                    r.put("at", x.getString(1)); r.put("message", x.getString(2)); r.put("record_id", x.getString(3)); r.put("http_status", x.getObject(4));
                    r.put("platform", x.getString(5)); r.put("app_version", x.getString(6));
                    return r;
                }, g.get("fingerprint")));
        }
        var totals = new LinkedHashMap<String, Long>();
        for (String s : List.of("new", "reopened", "seen", "fixed")) totals.put(s, groups.stream().filter(g -> s.equals(g.get("state"))).count());
        var out = new LinkedHashMap<String, Object>();
        out.put("days", d); out.put("generated_at", java.time.Instant.now().truncatedTo(java.time.temporal.ChronoUnit.SECONDS).toString());
        out.put("totals", totals); out.put("groups", groups);
        return out;
    }

    record GroupIn(String status, String note) {}

    /** 묶음의 처리 상태와 메모를 적는다. 그 묶음의 오류가 한 줄도 없으면 404. */
    @PatchMapping("/error-groups/{fingerprint}")
    Map<String, Object> mark(@RequestHeader(name = "X-Admin-Key", required = false) String key, @PathVariable String fingerprint, @RequestBody GroupIn in) {
        admin(key);
        if (in.status() == null || !STATUSES.contains(in.status()) || (in.note() != null && in.note().length() > 500))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "status new|seen|fixed, note up to 500 characters");
        Integer has = db.queryForObject("SELECT count(*) FROM app_service.error_report WHERE fingerprint = ?", Integer.class, fingerprint);
        if (has == null || has == 0) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        String note = in.note() == null ? null : cut(in.note(), 500);
        db.update("""
            INSERT INTO app_service.error_group(fingerprint, status, note) VALUES (?,?,coalesce(?, ''))
            ON CONFLICT (fingerprint) DO UPDATE SET status = excluded.status, note = coalesce(?, app_service.error_group.note), status_at = now()""",
            fingerprint, in.status(), note, note);
        return Map.of("fingerprint", fingerprint, "status", in.status());
    }
}
