package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/** Verifies only a server-owned video/read binding; ordinary phone-frame reads have no such binding. */
@RestController
class AnalysisResultVerificationApi {
    record VerifyIn(UUID request_id, String owner_id, String input_ref, String source_sha256,
                    UUID record_id, UUID read_id, String artifact_sha256) {}

    private final JdbcTemplate db;
    private final VideoStore videos;
    private final boolean enabled;
    private final byte[] keyDigest;
    private final JsonMapper json = JsonMapper.builder().build();

    AnalysisResultVerificationApi(JdbcTemplate db, VideoStore videos,
            @Value("${app.analysis-verification.enabled:false}") boolean enabled,
            @Value("${app.request-service-key:}") String key) {
        this.db = db;
        this.videos = videos;
        this.enabled = enabled;
        this.keyDigest = key.isBlank() ? null : digest(key);
    }

    private static byte[] digest(String value) {
        try { return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    private void authorize(String key, String remote) {
        if (!enabled || keyDigest == null || !videos.configured())
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if (!"127.0.0.1".equals(remote) && !"::1".equals(remote) && !"0:0:0:0:0:0:0:1".equals(remote))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        if (key == null || !MessageDigest.isEqual(keyDigest, digest(key)))
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
    }

    @PostMapping("/internal/v1/analysis/verify")
    Map<String, Object> verify(@RequestHeader(value = "X-Internal-Key", required = false) String key,
                               HttpServletRequest request, @RequestBody VerifyIn in) {
        authorize(key, request.getRemoteAddr());
        if (in == null || in.request_id() == null || in.record_id() == null || in.read_id() == null
                || in.owner_id() == null || !in.owner_id().matches("[A-Za-z0-9_.@-]{1,128}")
                || in.source_sha256() == null || !in.source_sha256().matches("[0-9a-f]{64}")
                || in.artifact_sha256() == null || !in.artifact_sha256().matches("[0-9a-f]{64}")
                || in.input_ref() == null || !in.input_ref().matches("media:[0-9a-fA-F-]{36}"))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT);
        UUID upload;
        try { upload = UUID.fromString(in.input_ref().substring(6)); }
        catch (IllegalArgumentException e) { throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT); }
        // Do not accept an artifact that a worker merely named. The binding must already have been made by the server.
        var rows = db.queryForList("""
            SELECT b.artifact_sha256, s.analyzer, s.steps::text AS steps
              FROM app_service.analysis_result_binding b
              JOIN app_service.app_user u ON u.owner_id=b.owner_id
              JOIN app_service.record r ON r.id=b.record_id AND r.user_id=u.id AND r.request_id=b.request_id
              JOIN app_service.step_read sr ON sr.id=b.read_id AND sr.user_id=u.id AND sr.state='ok'
                AND sr.record_client_id=r.client_id
              JOIN app_service.step_read_draft d ON d.read_id=sr.id AND d.record_client_id=r.client_id
              JOIN app_service.step_revision s ON s.record_id=r.id AND s.read_id=sr.id
             WHERE b.request_id=? AND b.source_upload_id=? AND b.owner_id=? AND b.source_sha256=?
               AND b.record_id=? AND b.read_id=? AND b.artifact_sha256=?
               AND s.revision=(SELECT max(revision) FROM app_service.step_revision WHERE record_id=r.id)
            """, in.request_id(), upload, in.owner_id(), in.source_sha256(), in.record_id(),
                in.read_id(), in.artifact_sha256());
        if (rows.size() != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "unverified_analysis_result");
        VideoStore.Upload source;
        try { source = videos.describe(upload); }
        catch (VideoStore.Gone | VideoStore.Down e) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "original_video_unavailable");
        }
        if (!source.owner().equals(in.owner_id()) || !source.sha256().equals(in.source_sha256())
                || !"finalized".equals(source.state()) || source.size() <= 0)
            throw new ResponseStatusException(HttpStatus.CONFLICT, "original_video_mismatch");
        var out = new LinkedHashMap<String, Object>();
        out.put("verified", true);
        out.put("request_id", in.request_id());
        out.put("owner_id", in.owner_id());
        out.put("input_ref", in.input_ref());
        out.put("source_sha256", in.source_sha256());
        out.put("record_id", in.record_id());
        out.put("read_id", in.read_id());
        out.put("artifact_sha256", in.artifact_sha256());
        out.put("analyzer", rows.get(0).get("analyzer"));
        out.put("steps", json.readTree((String) rows.get(0).get("steps")));
        return out;
    }
}
