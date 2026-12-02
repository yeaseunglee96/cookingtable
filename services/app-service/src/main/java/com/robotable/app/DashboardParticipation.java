package com.robotable.app;

import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.Collections;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/** Basic 인증을 마친 Nginx의 제한된 모집 프록시. 공개 ADMIN JWT 경로와 인증을 공유하지 않는다. */
@RestController
@RequestMapping("/internal/dashboard/v1/participation")
class DashboardParticipation {
    static final String KEY_HEADER = "X-Robotable-Dashboard-Key";
    static final String ACTOR_HEADER = "X-Robotable-Dashboard-Actor";
    private final ParticipationAdmin participation;
    private final byte[] key;
    private final String origin;

    DashboardParticipation(ParticipationAdmin participation,
        @Value("${app.dashboard.key-file:${APP_DASHBOARD_KEY_FILE:}}") String keyFile,
        @Value("${app.dashboard.public-origin:${APP_DASHBOARD_PUBLIC_ORIGIN:}}") String publicOrigin) {
        this.participation = participation;
        this.origin = publicOrigin.strip();
        if (keyFile.isBlank()) { key = null; return; } // 설정 전에는 기존 앱에 영향 없이 내부 경로만 거부
        try {
            Path path = Path.of(keyFile);
            if (Files.size(path) > 256) throw new IOException();
            String value = Files.readString(path, StandardCharsets.US_ASCII).strip();
            URI uri = URI.create(origin);
            boolean localHttp = "http".equals(uri.getScheme()) && uri.getHost() != null && Set.of("localhost", "127.0.0.1", "[::1]").contains(uri.getHost());
            if (!value.matches("[A-Za-z0-9_-]{43,128}") || uri.getHost() == null
                || !("https".equals(uri.getScheme()) || localHttp) || uri.getUserInfo() != null
                || uri.getRawQuery() != null || uri.getRawFragment() != null || !uri.getRawPath().isEmpty())
                throw new IOException();
            key = value.getBytes(StandardCharsets.US_ASCII);
        } catch (IOException | IllegalArgumentException e) {
            throw new IllegalStateException("dashboard proxy configuration invalid"); // 키 내용은 예외·로그에 남기지 않음
        }
    }

    @GetMapping
    ResponseEntity<Map<String, Object>> overview(HttpServletRequest request) throws Exception {
        return participation.overview(verify(request, false));
    }

    @PostMapping("/selections/{registrationId}")
    ResponseEntity<Map<String, Object>> select(HttpServletRequest request, @PathVariable UUID registrationId,
        @RequestBody ParticipationAdmin.SelectionIn input) {
        return participation.select(verify(request, true), registrationId, input);
    }

    @DeleteMapping("/selections/{registrationId}")
    ResponseEntity<Map<String, Object>> cancel(HttpServletRequest request, @PathVariable UUID registrationId,
        @RequestBody ParticipationAdmin.CancelIn input) {
        return participation.cancel(verify(request, true), registrationId, input);
    }

    // S15P31E109-930: the rewards screen (DashboardRewards) uses the same gate
    String verify(HttpServletRequest request, boolean change) {
        if (key == null) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
        // X-Forwarded-For는 신뢰하지 않는다. Nginx는 127.0.0.1로 연결하고 전달 헤더를 제거한다.
        if (!Set.of("127.0.0.1", "::1", "0:0:0:0:0:0:0:1").contains(request.getRemoteAddr()))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        String supplied = oneHeader(request, KEY_HEADER);
        if (supplied == null || supplied.length() > 128
            || !MessageDigest.isEqual(key, supplied.getBytes(StandardCharsets.US_ASCII)))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        String actor = oneHeader(request, ACTOR_HEADER);
        if (actor == null || !actor.matches("[A-Za-z0-9_.@-]{1,64}"))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        String from = oneHeader(request, "Origin");
        if ((change && !origin.equals(from)) || (from != null && !origin.equals(from))
            || "cross-site".equals(request.getHeader("Sec-Fetch-Site")))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        if (change && (request.getContentType() == null
            || !request.getContentType().split(";", 2)[0].strip().equalsIgnoreCase("application/json")))
            throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE);
        return "dashboard-basic:" + actor; // Google 사용자를 가장하지 않으며 기존 선정 감사 이력에 실제 Basic 사용자를 기록
    }

    private static String oneHeader(HttpServletRequest request, String name) {
        var values = Collections.list(request.getHeaders(name));
        return values.size() == 1 ? values.get(0) : null;
    }

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<Map<String, String>> refused(ResponseStatusException error) {
        return ResponseEntity.status(error.getStatusCode()).cacheControl(CacheControl.noStore())
            .body(Map.of("error", "dashboard_request_refused"));
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Map<String, String>> unavailable(Exception error) {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).cacheControl(CacheControl.noStore())
            .body(Map.of("error", "dashboard_temporarily_unavailable"));
    }
}
