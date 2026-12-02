package com.robotable.app;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 구글 자동 게시: Blogger 글과 YouTube Shorts (S15P31E109-394). Same shape as {@link NaverPublish}.
 * <ol>
 *   <li>POST /publish/google/start → Google consent URL (Blogger + YouTube upload, offline so a refresh token comes back)</li>
 *   <li>GET /publish/google/callback: the code becomes tokens, sealed with PUBLISH_TOKEN_KEY in publish_link; the person's
 *       first Blogger blog is remembered as the place to post (target_id/target_url)</li>
 *   <li>POST /publish/google/blogger: title + HTML with &lt;img src='#k'&gt; markers + photos. Blogger has no photo upload
 *       API, so the photos are kept in publish_media and the markers become their public /publish/media/{id} addresses</li>
 *   <li>POST /publish/google/youtube: a short video goes to the person's channel, private by default</li>
 * </ol>
 * The Google project is "테스트 중": only its listed test users can connect until Google verifies it.
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class GooglePublish {
    private static final Logger log = LoggerFactory.getLogger(GooglePublish.class);
    static final String CALLBACK = "https://k15e109.p.ssafy.io/api/app/v1/publish/google/callback";
    static final String MEDIA = "https://k15e109.p.ssafy.io/api/app/v1/publish/media/";
    // youtube (manage) on top of upload: lets us read a video's processing state, change who can see it and delete test uploads
    static final String SCOPES = "https://www.googleapis.com/auth/blogger https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube";
    static final int MAX_PHOTOS = 10;
    static final long MAX_PHOTO_BYTES = 5L << 20, MAX_VIDEO_BYTES = 40L << 20;

    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
    private final SecureRandom random = new SecureRandom();
    private final Map<String, Pending> pending = new ConcurrentHashMap<>();
    private final String clientId, clientSecret;
    private final byte[] key;

    record Pending(UUID user, String back, Instant at) {}

    GooglePublish(JdbcTemplate db, AppApi app,
                  @Value("${GOOGLE_PUBLISH_CLIENT_ID:}") String clientId, @Value("${GOOGLE_PUBLISH_CLIENT_SECRET:}") String clientSecret,
                  @Value("${PUBLISH_TOKEN_KEY:}") String key) {
        this.db = db; this.app = app; this.clientId = clientId; this.clientSecret = clientSecret;
        this.key = key.isBlank() ? null : Base64.getDecoder().decode(key);
    }

    boolean configured() { return !clientId.isBlank() && !clientSecret.isBlank() && key != null; }

    /** where a short is uploaded; a test points it at a stand-in so no real upload (and no quota) is spent */
    String uploadUrl = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status";

    // S15P31E109-769: where a YouTube refusal by quota is noted for the admin (null in unit tests that build this class by hand: nothing is recorded)
    private ErrorReports reports;
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void reports(ErrorReports r) { this.reports = r; }

    @GetMapping("/google/status")
    Map<String, Object> status(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        var rows = db.queryForList("SELECT target_url FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", String.class, user);
        return Map.of("google", Map.of("available", configured(), "connected", !rows.isEmpty(), "blog_url", rows.isEmpty() ? "" : rows.get(0)));
    }

    // ---------- connect ----------
    record StartIn(String back) {}

    @PostMapping("/google/start")
    Map<String, Object> start(@Caller.Owner String owner, @RequestBody(required = false) StartIn in) {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "google publishing is not set up");
        UUID user = app.userId(owner);
        pending.values().removeIf(p -> p.at().isBefore(Instant.now().minusSeconds(600)));
        byte[] b = new byte[24]; random.nextBytes(b);
        String state = HexFormat.of().formatHex(b);
        pending.put(state, new Pending(user, in != null && "app".equals(in.back()) ? "app" : "web", Instant.now()));
        return Map.of("url", "https://accounts.google.com/o/oauth2/v2/auth?response_type=code&access_type=offline&prompt=consent"
            + "&include_granted_scopes=true&client_id=" + enc(clientId) + "&redirect_uri=" + enc(CALLBACK)
            + "&scope=" + enc(SCOPES) + "&state=" + state);
    }

    @GetMapping("/google/callback")
    ResponseEntity<Void> callback(@RequestParam(required = false) String code, @RequestParam(required = false) String state,
                                  @RequestParam(required = false) String error) {
        Pending p = state == null ? null : pending.remove(state);
        String result;
        if (p == null || p.at().isBefore(Instant.now().minusSeconds(600))) result = "expired";
        else if (code == null || error != null) result = "denied";
        else {
            try {
                JsonNode t = tokenCall("grant_type=authorization_code&code=" + enc(code) + "&redirect_uri=" + enc(CALLBACK));
                String access = t.path("access_token").asText("");
                if (access.isBlank()) throw new IllegalStateException("no access token: " + t.path("error").asText(""));
                String[] blog = firstBlog(access);
                save(p.user(), t, blog[0], blog[1]);
                result = blog[0].isBlank() ? "noblog" : "ok";
            } catch (Exception e) {
                log.warn("google token exchange failed: {}", e.getMessage());
                result = "failed";
            }
        }
        String back = p != null && "app".equals(p.back()) ? "cooking-record://publish?google=" + result
            : "https://k15e109.p.ssafy.io/app/settings?google=" + result;
        return ResponseEntity.status(HttpStatus.FOUND).location(URI.create(back)).build();
    }

    @DeleteMapping("/google")
    Map<String, Object> disconnect(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        var rows = db.queryForList("SELECT refresh_enc FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", String.class, user);
        if (!rows.isEmpty() && !rows.get(0).isBlank()) {   // ask Google to forget the grant too; the local row goes either way
            try {
                http.send(HttpRequest.newBuilder(URI.create("https://oauth2.googleapis.com/revoke")).timeout(Duration.ofSeconds(15))
                    .header("Content-Type", "application/x-www-form-urlencoded")
                    .POST(HttpRequest.BodyPublishers.ofString("token=" + enc(open(rows.get(0))))).build(), HttpResponse.BodyHandlers.discarding());
            } catch (Exception e) { log.warn("google revoke failed: {}", e.getMessage()); }
        }
        db.update("DELETE FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", user);
        return Map.of("connected", false);
    }

    // ---------- Blogger ----------
    static final Pattern MARK = Pattern.compile("<img src='#(\\d+)' />");

    @PostMapping(value = "/google/blogger", consumes = "multipart/form-data")
    Map<String, Object> postBlog(@Caller.Owner String owner, @RequestParam String title, @RequestParam String content,
                                 @RequestParam(name = "record_id", required = false) String recordId,
                                 @RequestParam(name = "image", required = false) List<MultipartFile> images) throws Exception {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "google publishing is not set up");
        if (title.isBlank() || title.length() > 150 || content.isBlank() || content.length() > 100_000)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "title 1~150, content 1~100000 characters");
        List<MultipartFile> photos = images == null ? List.of() : images.stream().filter(f -> !f.isEmpty()).limit(MAX_PHOTOS).toList();
        for (MultipartFile f : photos) {
            if (f.getSize() > MAX_PHOTO_BYTES) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be images of 5 MB or less");
            PublishFiles.photo(f.getBytes());   // the bytes, not the phone's label (S15P31E109-461)
        }
        UUID user = app.userId(owner);
        Link link = link(user);
        if (link.blogId().isBlank()) throw new ResponseStatusException(HttpStatus.CONFLICT, "no blogger blog on this google account");

        List<String> urls = new ArrayList<>();
        // S15P31E109-558: the photos kept for this request are public by their address. If the post does not go out they are removed
        // again (only these ids); before, every failed post left the person's photos on our domain for good.
        List<String> kept = new ArrayList<>();
        boolean posted = false;
        try {
            for (MultipartFile f : photos) urls.add(keepPhoto(user, f, kept));
            String html = withPhotos(content, urls);

            var body = new LinkedHashMap<String, Object>();
            body.put("kind", "blogger#post"); body.put("title", title); body.put("content", html);
            HttpResponse<String> r = withToken(link, user, t -> http.send(HttpRequest.newBuilder(
                    URI.create("https://www.googleapis.com/blogger/v3/blogs/" + link.blogId() + "/posts/"))
                .timeout(Duration.ofSeconds(30)).header("Authorization", "Bearer " + t).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(), HttpResponse.BodyHandlers.ofString()));
            if (r.statusCode() != 200) {
                log.warn("blogger post failed: {} {}", r.statusCode(), cut(r.body()));
                throw new ResponseStatusException(r.statusCode() == 401 ? HttpStatus.PRECONDITION_REQUIRED : HttpStatus.BAD_GATEWAY, "blogger refused the post");
            }
            posted = true;   // the blog now shows these addresses: from here on the photos stay, whatever else goes wrong
            String url = json.readTree(r.body()).path("url").asText("");
            db.update("INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES (?,?,?,?)", user, recordId, "blogger", url);
            return Map.of("url", url, "photos", urls.size());
        } finally {
            if (!posted) PublishMediaCleanup.drop(db, user, kept);
        }
    }

    // the k-th <img src='#k' /> becomes the k-th kept photo; markers without a photo are dropped
    static String withPhotos(String content, List<String> urls) {
        Matcher m = MARK.matcher(content);
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            int k = Integer.parseInt(m.group(1));
            m.appendReplacement(out, k < urls.size() ? Matcher.quoteReplacement("<img src=\"" + urls.get(k) + "\" alt=\"\" style=\"max-width:100%\" />") : "");
        }
        m.appendTail(out);
        return out.toString();
    }

    /** keeps one photo and answers its public address; its id is added to kept so the caller can remove it again if the post fails */
    String keepPhoto(UUID user, MultipartFile f, List<String> kept) throws Exception {
        byte[] b = new byte[16]; random.nextBytes(b);
        String id = HexFormat.of().formatHex(b);
        byte[] bytes = f.getBytes();
        db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?,?,?,?)", id, user, PublishFiles.photo(bytes), bytes);
        kept.add(id);
        return MEDIA + id;
    }

    // public on purpose: the blog shows these to its readers. The id is 128 random bits.
    @GetMapping("/media/{id}")
    ResponseEntity<byte[]> media(@PathVariable String id) {
        if (!id.matches("[0-9a-f]{32}")) return ResponseEntity.notFound().build();
        var rows = db.queryForList("SELECT content_type, bytes FROM app_service.publish_media WHERE id = ?", id);
        if (rows.isEmpty()) return ResponseEntity.notFound().build();
        return ResponseEntity.ok().cacheControl(CacheControl.maxAge(Duration.ofDays(365)).cachePublic())
            .contentType(MediaType.parseMediaType((String) rows.get(0).get("content_type"))).body((byte[]) rows.get(0).get("bytes"));
    }

    // ---------- YouTube ----------
    @PostMapping(value = "/google/youtube", consumes = "multipart/form-data")
    Map<String, Object> postVideo(@Caller.Owner String owner, @RequestParam String title, @RequestParam(required = false, defaultValue = "") String description,
                                  @RequestParam(required = false, defaultValue = "private") String privacy,
                                  @RequestParam(name = "record_id", required = false) String recordId,
                                  @RequestParam(required = false) MultipartFile video,
                                  @RequestParam(name = "media_id", required = false) String mediaId) throws Exception {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "google publishing is not set up");
        if (title.isBlank() || title.length() > 100 || description.length() > 5000)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "title 1~100, description up to 5000 characters");
        if (!List.of("private", "unlisted", "public").contains(privacy)) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "privacy");
        UUID user = app.userId(owner);
        // either the video itself (web: recorded in the browser) or a short the server rendered for this person (phone, S15P31E109-397)
        byte[] bytes; String type;
        if (mediaId != null && !mediaId.isBlank()) {
            var rows = db.queryForList("SELECT content_type, bytes FROM app_service.publish_media WHERE id = ? AND user_id = ?", mediaId, user);
            if (rows.isEmpty() || !((String) rows.get(0).get("content_type")).startsWith("video/")) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such short");
            type = (String) rows.get(0).get("content_type"); bytes = (byte[]) rows.get(0).get("bytes");
        } else {
            if (video == null || video.isEmpty() || video.getSize() > MAX_VIDEO_BYTES)
                throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a video of 40 MB or less");
            bytes = video.getBytes(); type = PublishFiles.video(bytes);
        }
        Link link = link(user);

        var snippet = new LinkedHashMap<String, Object>();
        snippet.put("title", title); snippet.put("description", description); snippet.put("categoryId", "26");   // Howto & Style
        String meta = json.writeValueAsString(Map.of("snippet", snippet, "status", Map.of("privacyStatus", privacy, "selfDeclaredMadeForKids", false)));
        String boundary = "recipick" + UUID.randomUUID();
        List<byte[]> parts = List.of(
            ("--" + boundary + "\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n" + meta + "\r\n--" + boundary
                + "\r\nContent-Type: " + type + "\r\n\r\n").getBytes(StandardCharsets.UTF_8),
            bytes, ("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
        HttpResponse<String> r = withToken(link, user, t -> http.send(HttpRequest.newBuilder(
                URI.create(uploadUrl))
            .timeout(Duration.ofMinutes(5)).header("Authorization", "Bearer " + t).header("Content-Type", "multipart/related; boundary=" + boundary)
            .POST(HttpRequest.BodyPublishers.ofByteArrays(parts)).build(), HttpResponse.BodyHandlers.ofString()));
        if (r.statusCode() != 200) {
            log.warn("youtube upload failed: {} {}", r.statusCode(), cut(r.body()));
            // S15P31E109-769: today's upload quota is used up (about 6 uploads a day on the default 10,000 units): say so, instead of a bare 502
            ProviderIssue.Issue quota = ProviderIssue.youtube(r.statusCode(), r.body());
            if (quota != null) {
                if (reports != null) reports.fromProvider(quota, "publish", "GooglePublish.postVideo");
                throw new ProviderIssue.Refusal(quota, HttpStatus.TOO_MANY_REQUESTS);
            }
            throw new ResponseStatusException(r.statusCode() == 401 ? HttpStatus.PRECONDITION_REQUIRED : HttpStatus.BAD_GATEWAY, "youtube refused the video");
        }
        String id = json.readTree(r.body()).path("id").asText("");
        String url = "https://youtube.com/shorts/" + id;
        db.update("INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES (?,?,?,?)", user, recordId, "youtube", url);
        return Map.of("url", url, "privacy", privacy);
    }

    // ---------- S15P31E109-950: the whole cooking video into the blog post ----------
    // QA 11/18: "요리 영상 통째로" did not reach the post. Blogger takes no video file and the phone cannot send hundreds of MB through the
    // 40 MB upload above, but the server already keeps the original the person sent for the AI split (RecordOriginalApi). That file is sent
    // straight to the person's YouTube with a resumable upload (streamed, never held in memory), and the post embeds the YouTube video.
    String resumableUrl = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status";
    private RecordOriginalApi originals;
    private VideoStore store;
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void originals(RecordOriginalApi o, VideoStore s) { this.originals = o; this.store = s; }

    @PostMapping("/google/youtube/original")
    Map<String, Object> postOriginal(@Caller.Owner String owner, @RequestParam String title, @RequestParam(required = false, defaultValue = "") String description,
                                     @RequestParam(required = false, defaultValue = "unlisted") String privacy,
                                     @RequestParam(name = "record_id") String recordId) throws Exception {
        if (!configured() || originals == null || store == null) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "google publishing is not set up");
        if (title.isBlank() || title.length() > 100 || description.length() > 5000)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "title 1~100, description up to 5000 characters");
        if (!List.of("private", "unlisted", "public").contains(privacy)) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "privacy");
        if (!recordId.matches("[A-Za-z0-9_-]{1,64}")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        VideoStore.Upload original = null;
        for (UUID upload : originals.uploads(user, recordId)) {
            try { VideoStore.Upload u = store.describe(upload); if ("finalized".equals(u.state())) { original = u; break; } }
            catch (VideoStore.Gone e) { /* the next candidate */ }
        }
        if (original == null) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no original video on the server for this record");
        Link link = link(user);
        var snippet = new LinkedHashMap<String, Object>();
        snippet.put("title", title); snippet.put("description", description); snippet.put("categoryId", "26");
        String meta = json.writeValueAsString(Map.of("snippet", snippet, "status", Map.of("privacyStatus", privacy, "selfDeclaredMadeForKids", false)));
        final long size = original.size();
        HttpResponse<String> start = withToken(link, user, t -> http.send(HttpRequest.newBuilder(URI.create(resumableUrl))
            .timeout(Duration.ofSeconds(30)).header("Authorization", "Bearer " + t).header("Content-Type", "application/json; charset=UTF-8")
            .header("X-Upload-Content-Type", "video/mp4").header("X-Upload-Content-Length", Long.toString(size))
            .POST(HttpRequest.BodyPublishers.ofString(meta)).build(), HttpResponse.BodyHandlers.ofString()));
        String session = start.headers().firstValue("Location").orElse("");
        if (start.statusCode() != 200 || session.isBlank()) refused(start);
        final UUID id = original.id();
        HttpResponse<String> r = withToken(link, user, t -> http.send(HttpRequest.newBuilder(URI.create(session))
            .timeout(Duration.ofMinutes(4)).header("Authorization", "Bearer " + t).header("Content-Type", "video/mp4")
            .PUT(HttpRequest.BodyPublishers.fromPublisher(HttpRequest.BodyPublishers.ofInputStream(() -> {
                try { return store.open(id); } catch (java.io.IOException e) { throw new java.io.UncheckedIOException(e); }
            }), size)).build(), HttpResponse.BodyHandlers.ofString()));
        if (r.statusCode() != 200 && r.statusCode() != 201) refused(r);
        String url = "https://www.youtube.com/watch?v=" + json.readTree(r.body()).path("id").asText("");
        db.update("INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES (?,?,?,?)", user, recordId, "youtube", url);
        return Map.of("url", url, "privacy", privacy);
    }

    private void refused(HttpResponse<String> r) {
        log.warn("youtube original upload failed: {} {}", r.statusCode(), cut(r.body()));
        ProviderIssue.Issue quota = ProviderIssue.youtube(r.statusCode(), r.body());
        if (quota != null) {
            if (reports != null) reports.fromProvider(quota, "publish", "GooglePublish.postOriginal");
            throw new ProviderIssue.Refusal(quota, HttpStatus.TOO_MANY_REQUESTS);
        }
        throw new ResponseStatusException(r.statusCode() == 401 ? HttpStatus.PRECONDITION_REQUIRED : HttpStatus.BAD_GATEWAY, "youtube refused the video");
    }

    // ---------- tokens ----------
    record Link(String blogId, String blogUrl) {}
    interface Call { HttpResponse<String> send(String token) throws Exception; }

    Link link(UUID user) {
        var rows = db.queryForList("SELECT target_id, target_url FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", user);
        if (rows.isEmpty()) throw new ResponseStatusException(HttpStatus.PRECONDITION_REQUIRED, "connect google first");
        return new Link((String) rows.get(0).get("target_id"), (String) rows.get(0).get("target_url"));
    }

    // one try with the kept token, and once more after a refresh when Google says it has expired
    HttpResponse<String> withToken(Link link, UUID user, Call call) throws Exception {
        String token = accessToken(user, false);
        if (token == null) throw new ResponseStatusException(HttpStatus.PRECONDITION_REQUIRED, "connect google first");
        HttpResponse<String> r = call.send(token);
        if (r.statusCode() == 401 && (token = accessToken(user, true)) != null) r = call.send(token);
        return r;
    }

    JsonNode tokenCall(String form) throws Exception {
        HttpRequest req = HttpRequest.newBuilder(URI.create("https://oauth2.googleapis.com/token")).timeout(Duration.ofSeconds(15))
            .header("Content-Type", "application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofString(form + "&client_id=" + enc(clientId) + "&client_secret=" + enc(clientSecret))).build();
        return json.readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body());
    }

    String[] firstBlog(String access) throws Exception {
        HttpResponse<String> r = http.send(HttpRequest.newBuilder(URI.create("https://www.googleapis.com/blogger/v3/users/self/blogs"))
            .timeout(Duration.ofSeconds(15)).header("Authorization", "Bearer " + access).GET().build(), HttpResponse.BodyHandlers.ofString());
        JsonNode items = r.statusCode() == 200 ? json.readTree(r.body()).path("items") : null;
        if (items == null || !items.isArray() || items.isEmpty()) return new String[] {"", ""};
        return new String[] {items.get(0).path("id").asText(""), items.get(0).path("url").asText("")};
    }

    void save(UUID user, JsonNode t, String blogId, String blogUrl) {
        Timestamp until = Timestamp.from(Instant.now().plusSeconds(Math.max(60, t.path("expires_in").asLong(3600) - 60)));
        String refresh = t.path("refresh_token").asText("");
        db.update("""
            INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url)
            VALUES (?, 'google', ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, provider) DO UPDATE SET access_enc = EXCLUDED.access_enc,
              refresh_enc = CASE WHEN EXCLUDED.refresh_enc = '' THEN publish_link.refresh_enc ELSE EXCLUDED.refresh_enc END,
              expires_at = EXCLUDED.expires_at, target_id = EXCLUDED.target_id, target_url = EXCLUDED.target_url, linked_at = clock_timestamp()
            """, user, seal(t.path("access_token").asText()), refresh.isBlank() ? "" : seal(refresh), until, blogId, blogUrl);
    }

    String accessToken(UUID user, boolean force) {
        var rows = db.queryForList("SELECT access_enc, refresh_enc, expires_at FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", user);
        if (rows.isEmpty()) return null;
        var r = rows.get(0);
        if (!force && ((Timestamp) r.get("expires_at")).toInstant().isAfter(Instant.now())) return open((String) r.get("access_enc"));
        String refresh = (String) r.get("refresh_enc");
        if (refresh.isBlank()) return null;
        try {
            JsonNode t = tokenCall("grant_type=refresh_token&refresh_token=" + enc(open(refresh)));
            String access = t.path("access_token").asText("");
            if (access.isBlank()) { log.warn("google refresh refused: {}", t.path("error").asText("")); return null; }
            db.update("UPDATE app_service.publish_link SET access_enc = ?, expires_at = ? WHERE user_id = ? AND provider = 'google'",
                seal(access), Timestamp.from(Instant.now().plusSeconds(Math.max(60, t.path("expires_in").asLong(3600) - 60))), user);
            return access;
        } catch (Exception e) {
            log.warn("google refresh failed: {}", e.getMessage());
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
        } catch (Exception e) { throw new IllegalStateException("seal failed", e); }
    }

    String open(String sealed) {
        try {
            byte[] all = Base64.getDecoder().decode(sealed);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, all, 0, 12));
            return new String(c.doFinal(all, 12, all.length - 12), StandardCharsets.UTF_8);
        } catch (Exception e) { throw new IllegalStateException("open failed", e); }
    }

    static String cut(String s) { return s.length() > 300 ? s.substring(0, 300) : s; }
    static String enc(String s) { return URLEncoder.encode(s, StandardCharsets.UTF_8); }
}
