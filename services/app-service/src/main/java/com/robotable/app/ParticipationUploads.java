package com.robotable.app;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.*;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-955: 참여 신청자가 "영상을 몇 편 올렸는지" 센다.
 *
 * 전에는 대시보드가 participation_record(앱에서 "제출할 영상 직접 선택"을 누른 기록)만 셌다. 그런데 참여자 대부분은
 * 일반 분석 화면에서 영상을 올려서 그 기록이 생기지 않았고, 숫자가 0에 머물렀다. 업로드 기록은 request-service의 DB에 있으므로,
 * 같은 서버의 내부 조회(/internal/v1/delivery/owner-uploads, 공유 키)로 그 계정의 업로드 목록을 받아 여기서 센다.
 *
 * 한 편으로 세는 기준: 참여 신청 시각 이후에 시작해 끝까지 올라온(finalized) 업로드. 같은 영상(sha256)을 여러 번 올렸으면 한 번만 센다.
 * 중간에 멈춘 업로드(receiving)는 세지 않고, 아직 정리되지 않은 것만 따로 알려 준다. 분석이 실패한 영상도 업로드는 끝났으므로 세되, 실패 수를 따로 알려 준다.
 * 나중에 보관 기간이 끝나 지워진(purged) 업로드도 올린 사실은 남으므로 센다. 리워드 금액 계산은 여기와 무관하다.
 *
 * request-service에 닿지 못하면 숫자 대신 upload_count_status=unavailable을 돌려준다(화면은 "확인 불가"로 표시). 예외를 던지지 않는다.
 */
@Component
class ParticipationUploads {
    record Upload(String sha256, String state, OffsetDateTime createdAt, OffsetDateTime finalizedAt, OffsetDateTime purgedAt, String analysis) {}

    private final String base, key;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final JsonMapper json = JsonMapper.builder().build();

    ParticipationUploads(@Value("${app.request-service-url:}") String base, @Value("${app.request-service-key:}") String key) {
        this.base = base.replaceAll("/+$", ""); this.key = key;
    }

    /** owner(로그인 계정 id)가 since(참여 신청 시각) 이후 올린 영상 요약. 실패하면 status만 unavailable인 지도를 돌려준다. */
    Map<String, Object> summary(String owner, OffsetDateTime since) {
        try { return count(fetch(owner), since); }
        catch (Exception e) { return unavailable(); }
    }

    List<Upload> fetch(String owner) throws Exception {
        if (base.isBlank() || key.isBlank() || owner == null) throw new IllegalStateException("request service not configured");
        var r = http.send(HttpRequest.newBuilder(URI.create(base + "/internal/v1/delivery/owner-uploads?owner_id=" + URLEncoder.encode(owner, StandardCharsets.UTF_8)))
            .timeout(Duration.ofSeconds(5)).header("X-Internal-Key", key).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        if (r.statusCode() != 200) throw new IllegalStateException("request service answered " + r.statusCode());
        return parse(json.readTree(r.body()));
    }

    static List<Upload> parse(JsonNode body) {
        var out = new ArrayList<Upload>();
        for (JsonNode u : body.path("uploads"))
            out.add(new Upload(u.path("sha256").asText(), u.path("state").asText(), time(u.get("created_at")), time(u.get("finalized_at")), time(u.get("purged_at")), u.path("analysis").asText("none")));
        return out;
    }

    private static OffsetDateTime time(JsonNode n) {
        if (n == null || n.isNull() || n.asText().isBlank()) return null;
        return OffsetDateTime.parse(n.asText());
    }

    /** DB가 돌려준 신청 시각(Timestamp·OffsetDateTime 어느 쪽이든)을 비교용으로 바꾼다. 모르는 값이면 null(=전체 기간). */
    static OffsetDateTime since(Object value) {
        if (value instanceof java.sql.Timestamp t) return t.toInstant().atOffset(java.time.ZoneOffset.UTC);
        if (value instanceof OffsetDateTime t) return t;
        if (value instanceof java.time.Instant t) return t.atOffset(java.time.ZoneOffset.UTC);
        return null;
    }

    /** 세는 규칙만 따로 둔 함수(테스트 대상). */
    static Map<String, Object> count(List<Upload> uploads, OffsetDateTime since) {
        var bySha = new LinkedHashMap<String, List<Upload>>();
        int incomplete = 0; OffsetDateTime last = null;
        for (var u : uploads) {
            if (u.createdAt() == null || (since != null && u.createdAt().isBefore(since))) continue;
            if ("finalized".equals(u.state())) {
                bySha.computeIfAbsent(u.sha256(), k -> new ArrayList<>()).add(u);
                if (u.finalizedAt() != null && (last == null || u.finalizedAt().isAfter(last))) last = u.finalizedAt();
            } else if ("receiving".equals(u.state()) && u.purgedAt() == null) incomplete++;   // 기간이 지나 정리된 미완성은 빼고, 아직 남은 것만
        }
        int failed = 0;
        for (var same : bySha.values())
            if (same.stream().allMatch(u -> "failed".equals(u.analysis()))) failed++;
        var out = new LinkedHashMap<String, Object>();
        out.put("upload_count_status", "ok");
        out.put("uploaded_video_count", bySha.size());
        out.put("analysis_failed_video_count", failed);
        out.put("incomplete_upload_count", incomplete);
        out.put("last_upload_at", last == null ? null : last.toString());
        return out;
    }

    static Map<String, Object> unavailable() {
        var out = new LinkedHashMap<String, Object>();
        out.put("upload_count_status", "unavailable");
        out.put("uploaded_video_count", null);
        out.put("analysis_failed_video_count", null);
        out.put("incomplete_upload_count", null);
        out.put("last_upload_at", null);
        return out;
    }
}
