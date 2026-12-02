package com.robotable.app;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The uploaded video's sha256 and length, read from request-service (S15P31E109-484). The two services keep separate
 * databases, so app-service asks request-service's own API: GET /api/v1/requests/{id}. A finished media request carries
 * result.analysis.source.sha256 and result.analysis.media.duration_s (request-service MediaAnalysis).
 *
 * The caller's own login is passed on unchanged (login tokens carry both audiences, robotable-app and robotable-request,
 * auth-service TokenIssuer), so request-service itself checks that the request belongs to this person. The app never
 * reports the hash or the length: a reward is decided on what the server saw.
 */
@Component
class VideoFacts {
    record Facts(String sha256, double durationS) {}

    private final String base;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final JsonMapper json = JsonMapper.builder().build();

    VideoFacts(@Value("${app.request-service-url:}") String base) { this.base = base.replaceAll("/+$", ""); }

    Facts of(UUID requestId, String authorization, String devOwner) {
        if (base.isBlank()) throw new Reward.Refusal(HttpStatus.SERVICE_UNAVAILABLE, "request_service_not_configured");
        HttpRequest.Builder b = HttpRequest.newBuilder(URI.create(base + "/api/v1/requests/" + requestId)).timeout(Duration.ofSeconds(10)).GET();
        if (authorization != null) b.header("Authorization", authorization);
        else if (devOwner != null) b.header(Caller.DEV_HEADER, devOwner);   // local tests only (app.auth.mode=dev-header)
        HttpResponse<byte[]> r;
        try { r = http.send(b.build(), HttpResponse.BodyHandlers.ofByteArray()); }
        catch (Exception e) { throw new Reward.Refusal(HttpStatus.BAD_GATEWAY, "request_service_unreachable"); }
        if (r.statusCode() == 404) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found");
        if (r.statusCode() == 401 || r.statusCode() == 403) throw new Reward.Refusal(HttpStatus.FORBIDDEN, "upload_not_yours");
        if (r.statusCode() != 200) throw new Reward.Refusal(HttpStatus.BAD_GATEWAY, "request_service_error");
        JsonNode n = json.readTree(r.body());
        if (!"succeeded".equals(n.path("state").asText())) throw new Reward.Refusal(HttpStatus.CONFLICT, "analysis_not_finished");
        JsonNode a = n.path("result").path("analysis");
        String sha = a.path("source").path("sha256").asText();
        JsonNode d = a.path("media").path("duration_s");
        if (!sha.matches("[0-9a-f]{64}") || !d.isNumber() || d.asDouble() <= 0) throw new Reward.Refusal(HttpStatus.BAD_GATEWAY, "request_service_error");
        return new Facts(sha, d.asDouble());
    }
}
