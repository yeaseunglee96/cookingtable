package com.robotable.app;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 네이버 카페 자동 게시 (S15P31E109-391).
 * <ol>
 *   <li>POST /publish/naver/start: the app asks for a Naver consent URL (state ties the answer to this user for 10 minutes)</li>
 *   <li>GET /publish/naver/callback: Naver sends the person back here; the code becomes tokens, kept encrypted
 *       (AES-GCM, PUBLISH_TOKEN_KEY) in publish_link and never sent to the app</li>
 *   <li>POST /publish/naver/cafe: posts the recipe (subject, HTML content, up to 6 photos) to the team cafe board
 *       (NAVER_CAFE_ID / NAVER_CAFE_MENU_ID) with the person's own Naver account, refreshing the token when needed</li>
 * </ol>
 * The Naver app is still "개발 중", so only its registered members can connect until Naver reviews it.
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class NaverPublish {
    private static final Logger log = LoggerFactory.getLogger(NaverPublish.class);
    static final String CALLBACK = "https://k15e109.p.ssafy.io/api/app/v1/publish/naver/callback";
    static final int MAX_PHOTOS = 6;

    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
    private final SecureRandom random = new SecureRandom();
    private final Map<String, Pending> pending = new ConcurrentHashMap<>();
    private final String clientId, clientSecret, cafeId, menuId;
    private final byte[] key;

    record Pending(UUID user, String back, Instant at) {}

    NaverPublish(JdbcTemplate db, AppApi app,
                 @Value("${NAVER_CLIENT_ID:}") String clientId, @Value("${NAVER_CLIENT_SECRET:}") String clientSecret,
                 @Value("${NAVER_CAFE_ID:}") String cafeId, @Value("${NAVER_CAFE_MENU_ID:}") String menuId,
                 @Value("${PUBLISH_TOKEN_KEY:}") String key) {
        this.db = db; this.app = app;
        this.clientId = clientId; this.clientSecret = clientSecret; this.cafeId = cafeId; this.menuId = menuId;
        this.key = key.isBlank() ? null : Base64.getDecoder().decode(key);
    }

    boolean configured() { return !clientId.isBlank() && !clientSecret.isBlank() && key != null; }

    // ---------- status ----------
    @GetMapping("/status")
    Map<String, Object> status(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        boolean linked = !db.queryForList("SELECT 1 FROM app_service.publish_link WHERE user_id = ? AND provider = 'naver'", Integer.class, user).isEmpty();
        return Map.of("naver", Map.of("available", configured() && !cafeId.isBlank(), "connected", linked,
            "cafe_url", cafeId.isBlank() ? "" : "https://cafe.naver.com/f-e/cafes/" + cafeId + "/menus/" + menuId));
    }

    // ---------- connect ----------
    record StartIn(String back) {}

    @PostMapping("/naver/start")
    Map<String, Object> start(@Caller.Owner String owner, @RequestBody(required = false) StartIn in) {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "naver publishing is not set up");
        UUID user = app.userId(owner);
        pending.values().removeIf(p -> p.at().isBefore(Instant.now().minusSeconds(600)));
        byte[] b = new byte[24]; random.nextBytes(b);
        String state = HexFormat.of().formatHex(b);
        pending.put(state, new Pending(user, in != null && "app".equals(in.back()) ? "app" : "web", Instant.now()));
        String url = "https://nid.naver.com/oauth2.0/authorize?response_type=code&client_id=" + enc(clientId)
            + "&redirect_uri=" + enc(CALLBACK) + "&state=" + state;
        return Map.of("url", url);
    }

    // Naver sends the person back here (no login header on a browser redirect: the one-time state says who it is)
    @GetMapping("/naver/callback")
    ResponseEntity<Void> callback(@RequestParam(required = false) String code, @RequestParam(required = false) String state,
                                  @RequestParam(required = false) String error) {
        Pending p = state == null ? null : pending.remove(state);
        String result;
        if (p == null || p.at().isBefore(Instant.now().minusSeconds(600))) result = "expired";
        else if (code == null || error != null) result = "denied";
        else {
            try {
                JsonNode t = tokenCall("grant_type=authorization_code&client_id=" + enc(clientId) + "&client_secret=" + enc(clientSecret)
                    + "&code=" + enc(code) + "&state=" + enc(state));
                save(p.user(), t);
                result = "ok";
            } catch (Exception e) {
                log.warn("naver token exchange failed: {}", e.getMessage());
                result = "failed";
            }
        }
        String back = p != null && "app".equals(p.back()) ? "cooking-record://publish?naver=" + result
            : "https://k15e109.p.ssafy.io/app/settings?naver=" + result;
        return ResponseEntity.status(HttpStatus.FOUND).location(URI.create(back)).build();
    }

    @DeleteMapping("/naver")
    Map<String, Object> disconnect(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        String token = accessToken(user, false);
        if (token != null) {   // also ask Naver to forget the grant; the local row goes either way
            try { tokenCall("grant_type=delete&client_id=" + enc(clientId) + "&client_secret=" + enc(clientSecret)
                + "&access_token=" + enc(token) + "&service_provider=NAVER"); } catch (Exception e) { log.warn("naver revoke failed: {}", e.getMessage()); }
        }
        db.update("DELETE FROM app_service.publish_link WHERE user_id = ? AND provider = 'naver'", user);
        return Map.of("connected", false);
    }

    // ---------- post to the cafe ----------
    @PostMapping(value = "/naver/cafe", consumes = "multipart/form-data")
    Map<String, Object> postCafe(@Caller.Owner String owner, @RequestParam String subject, @RequestParam String content,
                                 @RequestParam(name = "record_id", required = false) String recordId,
                                 @RequestParam(name = "image", required = false) List<MultipartFile> images) throws Exception {
        if (!configured() || cafeId.isBlank()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "naver publishing is not set up");
        if (subject.isBlank() || subject.length() > 100 || content.isBlank() || content.length() > 20000)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "subject 1~100, content 1~20000 characters");
        List<MultipartFile> photos = images == null ? List.of() : images.stream().filter(f -> !f.isEmpty()).limit(MAX_PHOTOS).toList();
        // S15P31E109-558: one photo is at most 5 MB, as for the blog and Instagram (it was unchecked here), and each photo is read once:
        // getBytes() reads the whole upload again every time it is called
        List<byte[]> pics = new ArrayList<>();
        for (MultipartFile f : photos) {
            if (f.getSize() > GooglePublish.MAX_PHOTO_BYTES) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be images of 5 MB or less");
            byte[] bytes = f.getBytes();
            PublishFiles.photo(bytes);   // the bytes, not the phone's label (S15P31E109-461)
            pics.add(bytes);
        }
        UUID user = app.userId(owner);
        String token = accessToken(user, false);
        if (token == null) throw new ResponseStatusException(HttpStatus.PRECONDITION_REQUIRED, "connect naver first");
        // the cafe API refuses some bodies with 403 code 999 (a style attribute, a straight double quote): clean them here too,
        // so an older app still posts; if Naver still refuses, try once more with plain paragraphs (S15P31E109-391)
        subject = cafeSafe(subject); content = cafeSafe(content);
        // -548: the cafe takes no video; a YouTube short's address in the post becomes a ▶ thumbnail photo linking to it
        String shortUrl = CafeShortThumb.shortUrl(content);
        if (shortUrl != null) {
            try {
                byte[] thumb = CafeShortThumb.draw(pics.isEmpty() ? null : pics.get(pics.size() - 1));
                content = CafeShortThumb.withThumb(content, shortUrl, MAX_PHOTOS);
                pics = CafeShortThumb.withFirst(thumb, pics, MAX_PHOTOS);
            } catch (Exception e) { log.warn("cafe short thumbnail skipped: {}", e.getMessage()); }
        }
        HttpResponse<String> r = cafeCall(token, subject, content, pics);
        if (r.statusCode() == 401) { token = accessToken(user, true); if (token != null) r = cafeCall(token, subject, content, pics); }
        if (r.statusCode() == 403 && r.body().contains("999")) {
            log.warn("naver cafe refused the body, retrying as plain text");
            r = cafeCall(token, subject, plainParagraphs(content), pics);
        }
        if (r.statusCode() != 200) {
            log.warn("naver cafe post failed: {} {}", r.statusCode(), r.body().length() > 300 ? r.body().substring(0, 300) : r.body());
            // 401 after a refresh = the link is gone; 403 = Naver refused this post (e.g. a style attribute), the link is still fine
            throw new ResponseStatusException(r.statusCode() == 401 ? HttpStatus.PRECONDITION_REQUIRED : HttpStatus.BAD_GATEWAY, "naver refused the post");
        }
        JsonNode res = json.readTree(r.body()).path("message").path("result");
        String url = res.path("articleUrl").asText("");
        if (url.isBlank() && res.has("articleId")) url = "https://cafe.naver.com/f-e/cafes/" + cafeId + "/articles/" + res.path("articleId").asText();
        db.update("INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES (?,?,?,?)", user, recordId, "naver_cafe", url);
        return Map.of("url", url, "photos", pics.size());
    }

    // straight quotes → curly, no style attributes
    static String cafeSafe(String s) {
        return s.replaceAll("\\sstyle=\"[^\"]*\"", "").replaceAll("\\sstyle='[^']*'", "")
            .replaceAll("\"([^\"<>]*)\"", "“$1”").replace("&quot;", "”");
    }
    // only <p>, <br> and the <img src='#k' /> photo markers, everything else dropped
    static String plainParagraphs(String html) {
        return html.replaceAll("<(?!/?p>|br>|img src='#\\d+' />)[^>]*>", "");
    }

    // Naver's cafe API takes text fields URL-encoded in UTF-8 (its own sample double-encodes with MS949 for the plain form;
    // the multipart form, which also carries photos, takes the UTF-8 encoded text)
    HttpResponse<String> cafeCall(String token, String subject, String content, List<byte[]> photos) throws Exception {
        URI uri = URI.create("https://openapi.naver.com/v1/cafe/" + cafeId + "/menu/" + menuId + "/articles");
        HttpRequest.Builder b = HttpRequest.newBuilder(uri).timeout(Duration.ofSeconds(60)).header("Authorization", "Bearer " + token);
        if (photos.isEmpty()) {
            Charset ms949 = Charset.forName("MS949");
            String form = "subject=" + URLEncoder.encode(enc(subject), ms949) + "&content=" + URLEncoder.encode(enc(content), ms949);
            b.header("Content-Type", "application/x-www-form-urlencoded").POST(HttpRequest.BodyPublishers.ofString(form));
        } else {
            String boundary = "----recipick" + UUID.randomUUID();
            List<byte[]> parts = new ArrayList<>();
            parts.add(field(boundary, "subject", enc(subject)));
            parts.add(field(boundary, "content", enc(content)));
            for (int i = 0; i < photos.size(); i++) {
                byte[] photo = photos.get(i);
                String head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"image\"; filename=\"step" + (i + 1) + ".jpg\"\r\nContent-Type: "
                    + PublishFiles.photo(photo) + "\r\n\r\n";
                parts.add(head.getBytes(StandardCharsets.UTF_8)); parts.add(photo); parts.add("\r\n".getBytes(StandardCharsets.UTF_8));
            }
            parts.add(("--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
            b.header("Content-Type", "multipart/form-data; boundary=" + boundary).POST(HttpRequest.BodyPublishers.ofByteArrays(parts));
        }
        return http.send(b.build(), HttpResponse.BodyHandlers.ofString());
    }

    static byte[] field(String boundary, String name, String value) {
        return ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + name + "\"\r\n\r\n" + value + "\r\n").getBytes(StandardCharsets.UTF_8);
    }

    // ---------- tokens ----------
    JsonNode tokenCall(String query) throws Exception {
        HttpRequest req = HttpRequest.newBuilder(URI.create("https://nid.naver.com/oauth2.0/token?" + query)).timeout(Duration.ofSeconds(15)).GET().build();
        JsonNode t = json.readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body());
        if (t.has("error")) throw new IllegalStateException("naver token: " + t.path("error").asText());
        return t;
    }

    void save(UUID user, JsonNode t) {
        String refresh = t.path("refresh_token").asText("");
        Timestamp until = Timestamp.from(Instant.now().plusSeconds(Math.max(60, t.path("expires_in").asLong(3600)) - 60));
        int n = db.update("UPDATE app_service.publish_link SET access_enc = ?, refresh_enc = COALESCE(NULLIF(?, ''), refresh_enc), expires_at = ? WHERE user_id = ? AND provider = 'naver'",
            seal(t.path("access_token").asText()), refresh.isBlank() ? "" : seal(refresh), until, user);
        if (n == 0) db.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at) VALUES (?, 'naver', ?, ?, ?)",
            user, seal(t.path("access_token").asText()), seal(refresh), until);
    }

    // the person's access token, refreshed when it has expired (or when forced after a 401); null when not connected
    String accessToken(UUID user, boolean force) {
        List<Map<String, Object>> rows = db.queryForList("SELECT access_enc, refresh_enc, expires_at FROM app_service.publish_link WHERE user_id = ? AND provider = 'naver'", user);
        if (rows.isEmpty()) return null;
        Map<String, Object> r = rows.get(0);
        if (!force && ((Timestamp) r.get("expires_at")).toInstant().isAfter(Instant.now())) return open((String) r.get("access_enc"));
        try {
            save(user, tokenCall("grant_type=refresh_token&client_id=" + enc(clientId) + "&client_secret=" + enc(clientSecret)
                + "&refresh_token=" + enc(open((String) r.get("refresh_enc")))));
            return accessToken(user, false);
        } catch (Exception e) {
            log.warn("naver refresh failed: {}", e.getMessage());
            return null;
        }
    }

    String seal(String plain) {
        try {
            byte[] iv = new byte[12]; random.nextBytes(iv);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, iv));
            byte[] out = c.doFinal(plain.getBytes(StandardCharsets.UTF_8));
            return Base64.getEncoder().encodeToString(ByteBuffer.allocate(iv.length + out.length).put(iv).put(out).array());
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    String open(String sealed) {
        try {
            byte[] all = Base64.getDecoder().decode(sealed);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, all, 0, 12));
            return new String(c.doFinal(all, 12, all.length - 12), StandardCharsets.UTF_8);
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    static String enc(String s) { return URLEncoder.encode(s, StandardCharsets.UTF_8); }
}
