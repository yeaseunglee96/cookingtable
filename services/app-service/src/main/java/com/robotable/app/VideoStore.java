package com.robotable.app;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.HexFormat;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Where the videos live (S15P31E109-562): request-service keeps the uploaded bytes, this service decides who may keep them.
 * The two services have separate databases and separate OS users, so this client uses request-service's loopback delivery API
 * (/internal/v1/delivery/uploads/{id}, shared key in X-Internal-Key; see request-service MEDIA_API.md):
 * what an upload is (owner, state, size, sha256), its exact bytes, and a delete. Off until app.request-service-url and
 * app.request-service-key are both set. Never throws for "the other side said no": see {@link Gone} and {@link Down}.
 */
@Component
class VideoStore {
    /** request-service holds no such upload (never existed, or the id is not a delivery upload). */
    static class Gone extends RuntimeException { Gone(String m) { super(m, null, false, false); } }
    /** request-service could not be reached or answered something unexpected: try again later. */
    static class Down extends RuntimeException { Down(String m, Throwable cause) { super(m, cause); } }

    /** state: receiving | finalized | purged */
    record Upload(UUID id, String owner, String state, long size, String sha256) {}

    private static final Logger log = LoggerFactory.getLogger(VideoStore.class);
    private final String base, key;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final JsonMapper json = JsonMapper.builder().build();

    VideoStore(@Value("${app.request-service-url:}") String base, @Value("${app.request-service-key:}") String key) {
        this.base = base.replaceAll("/+$", ""); this.key = key;
        // one line at start-up so an operator can see whether the delivery path is wired (never the key itself)
        log.info("video delivery to the request service is {}", configured() ? "on (" + this.base + ")" : "off: app.request-service-url and app.request-service-key are both needed");
    }

    boolean configured() { return !base.isBlank() && !key.isBlank(); }

    /**
     * Once at start-up, asks request-service about an upload that cannot exist: "no such upload" means the address and the key work
     * (the log says so); anything else says what is wrong. Only a log line for the operator, it changes nothing.
     */
    @EventListener(ApplicationReadyEvent.class)
    void selfCheck() {
        if (!configured()) return;
        try { describe(UUID.randomUUID()); log.warn("video delivery check: request-service answered for an upload that cannot exist"); }
        catch (Gone e) { log.info("video delivery check: request-service reachable and the key is accepted"); }
        catch (Down e) { log.warn("video delivery check failed, registration and deletion will not work until this is fixed: {}", e.getMessage()); }
    }

    private HttpRequest.Builder request(String path, Duration timeout) {
        return HttpRequest.newBuilder(URI.create(base + "/internal/v1/delivery/uploads/" + path)).timeout(timeout).header("X-Internal-Key", key);
    }

    private <T> HttpResponse<T> send(HttpRequest r, HttpResponse.BodyHandler<T> handler) {
        if (!configured()) throw new Down("request service not configured", null);
        try { return http.send(r, handler); }
        catch (IOException e) { throw new Down("request service unreachable", e); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new Down("interrupted", e); }
    }

    Upload describe(UUID id) {
        HttpResponse<byte[]> r = send(request(id.toString(), Duration.ofSeconds(10)).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        if (r.statusCode() == 404) throw new Gone("no such upload");
        if (r.statusCode() != 200) throw new Down("request service answered " + r.statusCode(), null);
        JsonNode n = json.readTree(r.body());
        String sha = n.path("sha256").asText();
        if (!sha.matches("[0-9a-f]{64}") || !n.path("size_bytes").isNumber() || n.path("owner_id").asText().isBlank())
            throw new Down("unexpected answer from request service", null);
        return new Upload(id, n.path("owner_id").asText(), n.path("state").asText(), n.path("size_bytes").asLong(), sha);
    }

    /**
     * Streams the video to {@code target} (created new) and returns the sha256 of what arrived. The caller compares it with
     * the registered hash; a short or long body is an error here already (the answer carries the exact length).
     */
    String download(UUID id, Path target, long expectedSize) throws IOException {
        HttpResponse<InputStream> r = send(request(id + "/content", Duration.ofMinutes(30)).GET().build(), HttpResponse.BodyHandlers.ofInputStream());
        try (InputStream in = r.body()) {
            if (r.statusCode() == 404 || r.statusCode() == 410) throw new Gone("the upload is gone (" + r.statusCode() + ")");
            if (r.statusCode() != 200) throw new Down("request service answered " + r.statusCode(), null);
            MessageDigest digest = sha256();
            long total = 0;
            try (OutputStream out = Files.newOutputStream(target, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) != -1) { digest.update(buf, 0, n); out.write(buf, 0, n); total += n; }
            }
            if (total != expectedSize) throw new IOException("video size " + total + " does not match the registered " + expectedSize);
            return HexFormat.of().formatHex(digest.digest());
        }
    }

    /**
     * S15P31E109-938: the upload's bytes as a stream, for handing the original back to its owner's phone (RecordOriginalApi).
     * The caller closes it. Gone when request-service no longer has it.
     */
    InputStream open(UUID id) throws IOException {
        HttpResponse<InputStream> r = send(request(id + "/content", Duration.ofMinutes(30)).GET().build(), HttpResponse.BodyHandlers.ofInputStream());
        if (r.statusCode() == 200) return r.body();
        r.body().close();
        if (r.statusCode() == 404 || r.statusCode() == 410) throw new Gone("the upload is gone (" + r.statusCode() + ")");
        throw new Down("request service answered " + r.statusCode(), null);
    }

    /** true = request-service has no copy any more (deleted now, deleted before, or never there); Down when it could not be asked. */
    boolean delete(UUID id) {
        // 10 s: a consent withdrawal waits for this call (VideoRetention.afterCommit), so a request-service that hangs must not hold the person's request for long
        HttpResponse<byte[]> r = send(request(id.toString(), Duration.ofSeconds(10)).DELETE().build(), HttpResponse.BodyHandlers.ofByteArray());
        if (r.statusCode() == 404) return true;
        if (r.statusCode() != 200) throw new Down("request service answered " + r.statusCode(), null);
        return json.readTree(r.body()).path("purged").asBoolean(false);
    }

    static MessageDigest sha256() {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
}
