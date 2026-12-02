package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.time.OffsetDateTime;
import java.util.List;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

/** S15P31E109-955: 참여자가 올린 영상을 세는 규칙. */
class ParticipationUploadsTest {
    static final OffsetDateTime SIGNED = OffsetDateTime.parse("2026-11-16T03:00:00Z");
    static OffsetDateTime t(String s) { return s == null ? null : OffsetDateTime.parse(s); }
    static ParticipationUploads.Upload up(String sha, String state, String created, String finalized, String purged, String analysis) {
        return new ParticipationUploads.Upload(sha, state, t(created), t(finalized), t(purged), analysis);
    }

    @Test void countsFinishedUploadsAfterSigningOnceEachVideo() {
        var list = List.of(
            up("a", "finalized", "2026-11-16T04:00:00Z", "2026-11-16T04:10:00Z", null, "succeeded"),
            up("a", "finalized", "2026-11-16T05:00:00Z", "2026-11-16T05:10:00Z", null, "failed"),   // 같은 영상을 다시 올림: 한 번
            up("b", "finalized", "2026-11-17T01:00:00Z", "2026-11-17T01:20:00Z", "2026-11-18T00:00:00Z", "succeeded"),   // 나중에 정리돼도 올린 사실은 셈
            up("c", "finalized", "2026-11-15T01:00:00Z", "2026-11-15T01:20:00Z", null, "succeeded"),   // 신청 전: 세지 않음
            up("d", "receiving", "2026-11-17T02:00:00Z", null, null, "none"),                          // 아직 올라오는 중
            up("e", "receiving", "2026-11-17T03:00:00Z", null, "2026-11-19T00:40:00Z", "none"));     // 만료돼 정리된 미완성: 빼기
        var s = ParticipationUploads.count(list, SIGNED);
        assertEquals("ok", s.get("upload_count_status"));
        assertEquals(2, s.get("uploaded_video_count"));
        assertEquals(0, s.get("analysis_failed_video_count"), "a는 한 번이라도 분석에 성공했다");
        assertEquals(1, s.get("incomplete_upload_count"));
        assertEquals("2026-11-17T01:20Z", s.get("last_upload_at"));
    }

    @Test void aVideoWhoseEveryAnalysisFailedIsStillCountedAndReportedSeparately() {
        var s = ParticipationUploads.count(List.of(up("x", "finalized", "2026-11-17T00:00:00Z", "2026-11-17T00:05:00Z", null, "failed")), SIGNED);
        assertEquals(1, s.get("uploaded_video_count"));
        assertEquals(1, s.get("analysis_failed_video_count"));
    }

    @Test void nothingUploadedIsZeroNotUnknown() {
        var s = ParticipationUploads.count(List.of(), SIGNED);
        assertEquals(0, s.get("uploaded_video_count"));
        assertNull(s.get("last_upload_at"));
    }

    @Test void readsTheRequestServiceAnswer() {
        var body = JsonMapper.builder().build().readTree("""
            {"owner_id":"o","uploads":[{"upload_id":"u1","sha256":"aa","size_bytes":10,"state":"finalized",
              "created_at":"2026-11-17T12:18:23.400242+00:00","finalized_at":"2026-11-17T12:30:00+00:00","purged_at":null,"analysis":"succeeded"}]}""");
        var list = ParticipationUploads.parse(body);
        assertEquals(1, list.size());
        assertEquals(1, ParticipationUploads.count(list, SIGNED).get("uploaded_video_count"));
    }

    @Test void anUnreachableOrUnconfiguredServiceSaysUnavailableInsteadOfZero() {
        var s = new ParticipationUploads("", "").summary("owner", SIGNED);
        assertEquals("unavailable", s.get("upload_count_status"));
        assertNull(s.get("uploaded_video_count"));
        assertEquals(SIGNED, ParticipationUploads.since(java.sql.Timestamp.from(SIGNED.toInstant())));
    }
}
