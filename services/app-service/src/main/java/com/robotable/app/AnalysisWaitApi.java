package com.robotable.app;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/**
 * 서버 대기 예상 (S15P31E109-938, vc5 QA 11/17). "2/4 서버 대기"가 "빠르면 오후 12:15쯤 · 약 1분"이라고 했는데, 실제로는 앞 사람의 249초 영상이
 * 판독되는 동안 4분 24초를 기다렸고(업로드 끝 12:13:39 → 판독 시작 12:18:03) 판독도 4분 20초 걸렸다. 앱은 영상 길이로만 짐작했다.
 * <p>
 * 원본 영상은 한 편씩 판독되고(AnalysisOriginalProcessor), 판독 시간은 영상 길이에 거의 비례하지 않는다(서버 담당 세션 분석: 고정 약 210초 +
 * 세로 영상 +40초 + 후처리 약 13초). 그래서 길이 대신 이 서버의 사실을 센다.
 * <ul>
 *   <li>지금 판독 중: app_service.analysis_processing_attempt 중 끝나지도 실패하지도 않은 것(20분 넘은 것은 멈춘 것으로 보고 뺀다)과 그 경과 시간.</li>
 *   <li>내 앞 대기: 분석 요청이 연결된 기록(record.request_id) 중 아직 판독이 시작되지 않았고(시도 행 없음) 내 기록보다 먼저 만들어진 것.
 *       대기열 자체는 request-service에 있어 여기서는 볼 수 없으므로, 앱 서버가 아는 것으로 어림한다. 최근 2시간 것만 센다(요청이 판독 전에
 *       취소·만료되면 시도 행이 생기지 않아 영원히 '대기'로 남기 때문).</li>
 *   <li>한 편 판독 시간: 최근 끝난 판독 10건(시도 행의 시작~끝). 가장 빠른 값과 가장 느린 값을 범위로 쓴다. 기록이 없으면 263초(210+40+13).</li>
 * </ul>
 * 개인정보는 내보내지 않는다: 다른 사람의 기록은 수와 시간만 센다.
 */
@RestController
@RequestMapping("/api/app/v1")
class AnalysisWaitApi {
    /** no finished reading yet: the measured fixed part (210 s) + a portrait video (40 s) + the steps after it (13 s) */
    static final double DEFAULT_READ_S = 263;
    static final int RECENT = 10;
    static final int STALE_MINUTES = 20;
    static final int QUEUE_HOURS = 2;

    private final JdbcTemplate db;
    private final AppApi app;

    AnalysisWaitApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    /** how long one reading takes: the fastest, the middle and the slowest of the recent ones */
    record Spread(double fastest, double typical, double slowest, int samples) {
        static Spread of(List<Double> recent) {
            var v = recent.stream().filter(x -> x != null && x > 0).sorted().toList();
            if (v.isEmpty()) return new Spread(DEFAULT_READ_S, DEFAULT_READ_S, DEFAULT_READ_S, 0);
            double mid = v.size() % 2 == 1 ? v.get(v.size() / 2) : (v.get(v.size() / 2 - 1) + v.get(v.size() / 2)) / 2;
            return new Spread(v.get(0), mid, v.get(v.size() - 1), v.size());
        }
    }

    /** seconds until my reading starts and until it ends, low and high. Readings go one at a time: the ones running finish first, then the ones ahead */
    static Map<String, Object> estimate(String state, int ahead, List<Double> runningElapsed, double myElapsed, Spread s) {
        double startLo = 0, startHi = 0;
        // a reading already past the slowest seen is near its end, not done: at least half a minute is left
        for (double e : runningElapsed) { startLo += Math.max(0, s.fastest() - e); startHi += Math.max(30, s.slowest() - e); }
        startLo += ahead * s.fastest(); startHi += ahead * s.slowest();
        double endLo, endHi;
        if (state.equals("reading")) { startLo = 0; startHi = 0; endLo = Math.max(0, s.fastest() - myElapsed); endHi = Math.max(30, s.slowest() - myElapsed); }
        else { endLo = startLo + s.fastest(); endHi = startHi + s.slowest(); }
        var out = new LinkedHashMap<String, Object>();
        out.put("state", state);
        out.put("ahead", ahead);
        out.put("reading_now", runningElapsed.size());
        out.put("start_after_s", List.of(Math.round(startLo), Math.round(startHi)));
        out.put("finish_after_s", List.of(Math.round(endLo), Math.round(endHi)));
        out.put("read_s", Map.of("fastest", Math.round(s.fastest()), "typical", Math.round(s.typical()), "slowest", Math.round(s.slowest()), "samples", s.samples()));
        return out;
    }

    @GetMapping("/analysis/wait")
    Map<String, Object> wait(@Caller.Owner String owner, @RequestParam("record_id") String recordId) {
        if (recordId == null || !recordId.matches("[A-Za-z0-9_-]{1,64}")) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT);
        UUID user = app.userId(owner);
        var mine = db.queryForList("SELECT id, request_id, created_at FROM app_service.record WHERE user_id = ? AND client_id = ?", user, recordId);
        if (mine.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        UUID myId = (UUID) mine.get(0).get("id"), myRequest = (UUID) mine.get(0).get("request_id");
        List<Double> recent = db.queryForList("""
            SELECT EXTRACT(EPOCH FROM (finished_at - started_at))::double precision FROM app_service.analysis_processing_attempt
             WHERE finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT ?""", Double.class, RECENT);
        Spread spread = Spread.of(recent);
        List<Map<String, Object>> running = db.queryForList("""
            SELECT request_id, EXTRACT(EPOCH FROM (clock_timestamp() - started_at))::double precision AS elapsed FROM app_service.analysis_processing_attempt
             WHERE finished_at IS NULL AND failed_at IS NULL AND started_at > clock_timestamp() - make_interval(mins => ?)""", STALE_MINUTES);
        String state = "waiting";
        double myElapsed = 0;
        var others = new ArrayList<Double>();
        for (var r : running) {
            if (myRequest != null && myRequest.equals(r.get("request_id"))) { state = "reading"; myElapsed = (Double) r.get("elapsed"); }
            else others.add((Double) r.get("elapsed"));
        }
        if (myRequest == null) state = "unknown";
        else if (!state.equals("reading")) {
            var done = db.queryForList("SELECT finished_at IS NOT NULL AS ok, failed_at IS NOT NULL AS failed FROM app_service.analysis_processing_attempt WHERE request_id = ?", myRequest);
            if (!done.isEmpty() && (Boolean.TRUE.equals(done.get(0).get("ok")) || Boolean.TRUE.equals(done.get(0).get("failed")))) state = "done";
            else if (!done.isEmpty()) state = "reading";   // started more than STALE_MINUTES ago and not ended: say reading, the app has the server's own state
        }
        Integer ahead = state.equals("waiting") ? db.queryForObject("""
            SELECT count(*)::int FROM app_service.record r
             WHERE r.request_id IS NOT NULL AND r.id <> ? AND r.created_at < ? AND r.created_at > clock_timestamp() - make_interval(hours => ?)
               AND NOT EXISTS (SELECT 1 FROM app_service.analysis_processing_attempt a WHERE a.request_id = r.request_id)""",
            Integer.class, myId, mine.get(0).get("created_at"), QUEUE_HOURS) : 0;
        // while mine is read, the others "running" are not ahead of it any more
        return estimate(state, ahead == null ? 0 : ahead, state.equals("waiting") ? others : List.of(), myElapsed, spread);
    }
}
