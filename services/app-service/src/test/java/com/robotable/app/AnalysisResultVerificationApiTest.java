package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.server.ResponseStatusException;

class AnalysisResultVerificationApiTest {
    private static final UUID JOB = UUID.randomUUID(), UPLOAD = UUID.randomUUID(), RECORD = UUID.randomUUID(), READ = UUID.randomUUID();
    private static final String SHA = "a".repeat(64), ARTIFACT = "b".repeat(64);
    private final JdbcTemplate db = mock(JdbcTemplate.class);
    private final VideoStore videos = mock(VideoStore.class);
    private final MockHttpServletRequest request = new MockHttpServletRequest();

    private AnalysisResultVerificationApi.VerifyIn input() {
        return new AnalysisResultVerificationApi.VerifyIn(JOB, "owner", "media:" + UPLOAD, SHA, RECORD, READ, ARTIFACT);
    }

    private AnalysisResultVerificationApi api(boolean enabled, String key) {
        when(videos.configured()).thenReturn(true);
        request.setRemoteAddr("127.0.0.1");
        return new AnalysisResultVerificationApi(db, videos, enabled, key);
    }

    private static void denied(HttpStatus expected, Runnable action) {
        assertEquals(expected, assertThrows(ResponseStatusException.class, action::run).getStatusCode());
    }

    @Test void unavailableOrWrongInternalKeyNeverQueriesDb() {
        denied(HttpStatus.NOT_FOUND, () -> api(false, "secret").verify("secret", request, input()));
        denied(HttpStatus.NOT_FOUND, () -> api(true, "").verify("secret", request, input()));
        denied(HttpStatus.UNAUTHORIZED, () -> api(true, "secret").verify("wrong", request, input()));
        var api = api(true, "secret");
        request.setRemoteAddr("192.0.2.1");
        denied(HttpStatus.FORBIDDEN, () -> api.verify("secret", request, input()));
        verifyNoInteractions(db);
    }

    @Test void oldReadAndOtherArtifactCannotPassWithoutExactBinding() {
        var api = api(true, "secret");
        when(db.queryForList(anyString(), any(Object[].class))).thenReturn(List.of());
        denied(HttpStatus.CONFLICT, () -> api.verify("secret", request, input()));
        verify(videos, never()).describe(any());
    }

    @Test void verifiedResultUsesPersistedStepsAndChecksOriginal() {
        var api = api(true, "secret");
        when(db.queryForList(anyString(), any(Object[].class))).thenReturn(List.of(Map.of(
            "artifact_sha256", ARTIFACT, "analyzer", "read:model", "steps", "[{\"label\":\"준비\",\"start_s\":0,\"end_s\":1}]")));
        when(videos.describe(UPLOAD)).thenReturn(new VideoStore.Upload(UPLOAD, "owner", "finalized", 100, SHA));
        Map<String, Object> out = api.verify("secret", request, input());
        assertEquals(true, out.get("verified"));
        assertEquals(JOB, out.get("request_id"));
        assertEquals(ARTIFACT, out.get("artifact_sha256"));
        assertEquals("준비", ((tools.jackson.databind.JsonNode) out.get("steps")).path(0).path("label").asText());
        when(videos.describe(UPLOAD)).thenReturn(new VideoStore.Upload(UPLOAD, "another-owner", "finalized", 100, SHA));
        denied(HttpStatus.CONFLICT, () -> api.verify("secret", request, input()));
    }
}
