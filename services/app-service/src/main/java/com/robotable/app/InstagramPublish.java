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
 * 인스타그램 자동 게시 (S15P31E109-401): step photos as a carousel, the short as a reel.
 * New Meta apps (2026) only offer "API setup with Unified login": a Facebook Login for Business configuration
 * (INSTAGRAM_CONFIG_ID) whose consent screen lets the person pick their Instagram professional account.
 * <ol>
 *   <li>POST /publish/instagram/start → facebook.com/dialog/oauth with config_id</li>
 *   <li>GET /publish/instagram/callback: the code becomes a long-lived token, sealed in publish_link; the Instagram
 *       account id is found and kept as target_id (and @username as target_url)</li>
 *   <li>POST /publish/instagram/carousel, /reel: Instagram fetches media from public URLs, so photos and videos are
 *       kept in publish_media (random-id public addresses) first; a reel container is polled until it is FINISHED</li>
 * </ol>
 * The app is unpublished: only accounts in the app's business portfolio can connect until Meta reviews it.
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class InstagramPublish {
    private static final Logger log = LoggerFactory.getLogger(InstagramPublish.class);
    static final String CALLBACK = "https://k15e109.p.ssafy.io/api/app/v1/publish/instagram/callback";
    static final String GRAPH = "https://graph.facebook.com/v23.0";
    static final int MAX_PHOTOS = 10;
    // S15P31E109-769: a long-lived Meta token lasts about 60 days and cannot be renewed here. When Meta does not say how long, the link is
    // taken to end 60 days after it was made, less a margin, so the app asks to reconnect in time; it is never "no end" (it was 3650 days).
    static final Duration FALLBACK_LIFETIME = Duration.ofDays(60), EXPIRY_MARGIN = Duration.ofDays(2), RECONNECT_SOON = Duration.ofDays(7);

    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
    private final SecureRandom random = new SecureRandom();
    private final Map<String, Pending> pending = new ConcurrentHashMap<>();
    private final String appId, appSecret, configId, knownAccount;
    private final ShortRender render;
    private final byte[] key;

    record Pending(UUID user, String back, Instant at) {}

    InstagramPublish(JdbcTemplate db, AppApi app, ShortRender render,
                     @Value("${INSTAGRAM_APP_ID:}") String appId, @Value("${INSTAGRAM_APP_SECRET:}") String appSecret,
                     @Value("${INSTAGRAM_CONFIG_ID:}") String configId, @Value("${INSTAGRAM_ACCOUNT_ID:}") String knownAccount,
                     @Value("${PUBLISH_TOKEN_KEY:}") String key) {
        this.db = db; this.app = app; this.render = render; this.appId = appId; this.appSecret = appSecret; this.configId = configId; this.knownAccount = knownAccount;
        this.key = key.isBlank() ? null : Base64.getDecoder().decode(key);
    }

    boolean configured() { return !appId.isBlank() && !appSecret.isBlank() && !configId.isBlank() && key != null; }

    @GetMapping("/instagram/status")
    Map<String, Object> status(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        var rows = db.queryForList("SELECT target_url, expires_at, linked_at FROM app_service.publish_link WHERE user_id = ? AND provider = 'instagram'", user);
        return Map.of("instagram", view(configured(), rows.isEmpty() ? null : (String) rows.get(0).get("target_url"),
            rows.isEmpty() ? null : effectiveEnd(rows.get(0)), Instant.now()));
    }

    /**
     * S15P31E109-769: when a link ends as far as this service is concerned: the stored end, but never later than 60 days after the link was made.
     * A link made while Meta gave no expires_in was stored as ending in 3650 days (the production row said 2036-10-31); reading it through this sum makes
     * the answer right even before correctOldEnds() has put the right date in the row.
     */
    static Instant effectiveEnd(Instant stored, Instant linkedAt) {
        Instant cap = linkedAt == null ? stored : linkedAt.plus(FALLBACK_LIFETIME);
        return stored.isAfter(cap) ? cap : stored;
    }

    private static Instant effectiveEnd(Map<String, Object> row) {
        Object linked = row.get("linked_at");
        return effectiveEnd(((Timestamp) row.get("expires_at")).toInstant(), linked == null ? null : ((Timestamp) linked).toInstant());
    }

    /**
     * Puts the right end into every instagram link that ends later than 60 days after it was made: one guarded UPDATE that changes nothing else (not the token,
     * not links that are already right), so running it again, at every start, is harmless. Answers how many rows it changed.
     */
    int correctOldEnds() {
        int days = (int) FALLBACK_LIFETIME.toDays();
        return db.update("UPDATE app_service.publish_link SET expires_at = linked_at + make_interval(days => ?) WHERE provider = 'instagram' AND expires_at > linked_at + make_interval(days => ?)", days, days);
    }

    /** every start: after the migrations, once the application is up. A failure here only leaves the old date, which effectiveEnd already answers right. */
    @org.springframework.context.event.EventListener(org.springframework.boot.context.event.ApplicationReadyEvent.class)
    void onReady() {
        try {
            int n = correctOldEnds();
            if (n > 0) log.warn("instagram links ending later than {} days after they were made: {} corrected", FALLBACK_LIFETIME.toDays(), n);
        } catch (Exception e) {
            log.warn("instagram link ends not corrected: {}", e.getClass().getSimpleName());
        }
    }

    /**
     * S15P31E109-769: what the app is told about the link. Meta's long-lived token lasts about 60 days and cannot be refreshed here, so the app asks
     * to reconnect near the end and says so once it has ended.
     * connected: it can post now. expired: there was a link and it has ended ("인스타그램 연결이 끝났어요 · 다시 연결"). days_left: whole days left
     * (0 once ended or under a day). reconnect_soon: it ends within 7 days ("N일 뒤 끝나요 · 다시 연결"). expires_at: when it ends (ISO, "" without a link).
     * Before, days were counted by truncation, so for the first day after the end the status still said "connected" while posting answered 428.
     */
    static Map<String, Object> view(boolean available, String account, Instant expiresAt, Instant now) {
        var m = new LinkedHashMap<String, Object>();
        m.put("available", available);
        if (expiresAt == null) {
            m.put("connected", false); m.put("expired", false); m.put("account", ""); m.put("days_left", 0L); m.put("reconnect_soon", false); m.put("expires_at", "");
            return m;
        }
        Duration left = Duration.between(now, expiresAt);
        boolean live = left.compareTo(Duration.ZERO) > 0;
        m.put("connected", live); m.put("expired", !live); m.put("account", account == null ? "" : account);
        m.put("days_left", live ? left.toDays() : 0L); m.put("reconnect_soon", live && left.compareTo(RECONNECT_SOON) <= 0); m.put("expires_at", expiresAt.toString());
        return m;
    }

    /**
     * S15P31E109-769: when the link made now ends. Meta's own answer (expires_in seconds, less a minute) when it gives one; when it does not, the usual
     * 60 days of a long-lived token less a margin. (A missing expires_in used to become 3650 days, so the app never asked to reconnect.)
     */
    static Instant linkEnd(JsonNode exchange, Instant now) {
        long secs = exchange == null ? 0 : exchange.path("expires_in").asLong(0);
        return secs > 0 ? now.plusSeconds(Math.max(60, secs - 60)) : now.plus(FALLBACK_LIFETIME).minus(EXPIRY_MARGIN);
    }

    // ---------- connect ----------
    record StartIn(String back) {}

    @PostMapping("/instagram/start")
    Map<String, Object> start(@Caller.Owner String owner, @RequestBody(required = false) StartIn in) {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "instagram publishing is not set up");
        UUID user = app.userId(owner);
        pending.values().removeIf(p -> p.at().isBefore(Instant.now().minusSeconds(600)));
        byte[] b = new byte[24]; random.nextBytes(b);
        String state = HexFormat.of().formatHex(b);
        pending.put(state, new Pending(user, in != null && "app".equals(in.back()) ? "app" : "web", Instant.now()));
        return Map.of("url", "https://www.facebook.com/v23.0/dialog/oauth?response_type=code&override_default_response_type=true"
            + "&client_id=" + enc(appId) + "&config_id=" + enc(configId) + "&redirect_uri=" + enc(CALLBACK) + "&state=" + state);
    }

    @GetMapping("/instagram/callback")
    ResponseEntity<Void> callback(@RequestParam(required = false) String code, @RequestParam(required = false) String state,
                                  @RequestParam(required = false) String error) {
        Pending p = state == null ? null : pending.remove(state);
        String result;
        if (p == null || p.at().isBefore(Instant.now().minusSeconds(600))) result = "expired";
        else if (code == null || error != null) result = "denied";
        else {
            try {
                JsonNode t = get(GRAPH + "/oauth/access_token?client_id=" + enc(appId) + "&client_secret=" + enc(appSecret)
                    + "&redirect_uri=" + enc(CALLBACK) + "&code=" + enc(code), null);
                String token = t.path("access_token").asText("");
                if (token.isBlank()) throw new IllegalStateException("no token: " + t.path("error").path("message").asText(""));
                // a user token from the dialog lasts about an hour; swap it for a long-lived one when Meta allows it
                JsonNode ll = get(GRAPH + "/oauth/access_token?grant_type=fb_exchange_token&client_id=" + enc(appId)
                    + "&client_secret=" + enc(appSecret) + "&fb_exchange_token=" + enc(token), null);
                if (!ll.path("access_token").asText("").isBlank()) { token = ll.path("access_token").asText(); t = ll; }
                String[] ig = findAccount(token);
                if (ig[0].isBlank()) { log.warn("instagram connected but no instagram account found: {}", ig[1]); result = "noaccount"; }
                else {
                    Timestamp until = Timestamp.from(linkEnd(t, Instant.now()));
                    db.update("""
                        INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url)
                        VALUES (?, 'instagram', ?, '', ?, ?, ?)
                        ON CONFLICT (user_id, provider) DO UPDATE SET access_enc = EXCLUDED.access_enc, expires_at = EXCLUDED.expires_at,
                          target_id = EXCLUDED.target_id, target_url = EXCLUDED.target_url, linked_at = clock_timestamp()
                        """, p.user(), seal(token), until, ig[0], ig[1]);
                    result = "ok";
                }
            } catch (Exception e) {
                log.warn("instagram token exchange failed: {}", e.getMessage());
                result = "failed";
            }
        }
        String back = p != null && "app".equals(p.back()) ? "cooking-record://publish?instagram=" + result
            : "https://k15e109.p.ssafy.io/app/settings?instagram=" + result;
        return ResponseEntity.status(HttpStatus.FOUND).location(URI.create(back)).build();
    }

    // the Instagram professional account behind this token: directly on the token (Instagram-login-compatible
    // configuration) or through a Facebook page; {id, "@username"} or {"", what was tried}
    String[] findAccount(String token) throws Exception {
        List<String> tried = new ArrayList<>();
        // unified login (business integration): the Instagram account the person picked is in the token's granular scopes
        JsonNode dbg = get(GRAPH + "/debug_token?input_token=" + enc(token) + "&access_token=" + enc(appId + "|" + appSecret), null);
        List<String> ids = new ArrayList<>(), scopes = new ArrayList<>();
        for (JsonNode sc : dbg.path("data").path("granular_scopes")) {
            scopes.add(sc.path("scope").asText("") + "(" + sc.path("target_ids").size() + ")");
            for (JsonNode t : sc.path("target_ids")) if (!ids.contains(t.asText())) ids.add(t.asText());
        }
        tried.add("scopes " + scopes);
        // a target can be the Instagram account itself, or the business portfolio / page that holds it
        for (String id : ids) {
            JsonNode who = get(GRAPH + "/" + id + "?fields=id,username", token);
            if (who.hasNonNull("username")) return new String[] {id, "@" + who.path("username").asText()};
            for (String edge : List.of("/instagram_accounts", "/owned_instagram_accounts")) {
                JsonNode list = get(GRAPH + "/" + id + edge + "?fields=id,username", token);
                for (JsonNode a : list.path("data")) if (a.hasNonNull("username")) return new String[] {a.path("id").asText(), "@" + a.path("username").asText()};
            }
            JsonNode pg = get(GRAPH + "/" + id + "?fields=instagram_business_account%7Bid,username%7D", token);
            JsonNode a = pg.path("instagram_business_account");
            if (a.hasNonNull("username")) return new String[] {a.path("id").asText(), "@" + a.path("username").asText()};
            tried.add("target " + id + " " + who.path("error").path("message").asText("no username"));
        }
        // the business portfolios this person manages, and the Instagram accounts in them
        JsonNode biz = get(GRAPH + "/me/businesses?fields=id,owned_instagram_accounts%7Bid,username%7D,instagram_accounts%7Bid,username%7D", token);
        for (JsonNode b : biz.path("data"))
            for (String edge : List.of("owned_instagram_accounts", "instagram_accounts"))
                for (JsonNode a : b.path(edge).path("data")) if (a.hasNonNull("username")) return new String[] {a.path("id").asText(), "@" + a.path("username").asText()};
        tried.add("businesses " + (biz.has("error") ? biz.path("error").path("message").asText("") : biz.path("data").size()));
        // last: the account the app was set up for (INSTAGRAM_ACCOUNT_ID), only when this token can really see it
        if (!knownAccount.isBlank()) {
            JsonNode who = get(GRAPH + "/" + knownAccount + "?fields=id,username", token);
            if (who.hasNonNull("username")) return new String[] {knownAccount, "@" + who.path("username").asText()};
            tried.add("known " + who.path("error").path("message").asText("no username"));
        }
        tried.add("debug_token " + (dbg.has("error") ? dbg.path("error").path("message").asText("") : "scopes " + dbg.path("data").path("granular_scopes").size()));
        for (String url : List.of(GRAPH + "/me?fields=id,name",
                                  "https://graph.instagram.com/v23.0/me?fields=user_id,username",
                                  GRAPH + "/me/accounts?fields=instagram_business_account%7Bid,username%7D")) {
            JsonNode r = get(url, token);
            tried.add(url.replaceAll("\\?.*", "") + " " + (r.has("error") ? r.path("error").path("message").asText("") : "ok"));
            if (r.has("data")) {
                for (JsonNode pg : r.path("data")) {
                    JsonNode a = pg.path("instagram_business_account");
                    if (a.has("id")) return new String[] {a.path("id").asText(), "@" + a.path("username").asText("")};
                }
            } else if (r.hasNonNull("username")) {
                String id = r.path("user_id").asText(r.path("id").asText(""));
                if (!id.isBlank()) return new String[] {id, "@" + r.path("username").asText()};
            }
        }
        return new String[] {"", String.join("; ", tried)};
    }

    /** Meta says the token itself is no good any more (expired, revoked, the person changed their password): OAuthException code 190 */
    static boolean tokenRefused(JsonNode r) { return r != null && r.path("error").path("code").asInt(0) == 190; }

    /** S15P31E109-769: answers 428 like an expired link; keeping() then marks the link ended, so the settings screen says so instead of "connected" */
    static final class TokenRefused extends ResponseStatusException {
        TokenRefused() { super(HttpStatus.PRECONDITION_REQUIRED, "instagram link expired"); }
    }

    void endLink(UUID user) {
        db.update("UPDATE app_service.publish_link SET expires_at = least(expires_at, clock_timestamp() - interval '1 second') WHERE user_id = ? AND provider = 'instagram'", user);
    }

    @DeleteMapping("/instagram")
    Map<String, Object> disconnect(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        db.update("DELETE FROM app_service.publish_link WHERE user_id = ? AND provider = 'instagram'", user);
        return Map.of("connected", false);
    }

    // ---------- publish ----------
    record Link(String token, String igId, String account) {}

    Link link(UUID user) {
        var rows = db.queryForList("SELECT access_enc, target_id, target_url, expires_at, linked_at FROM app_service.publish_link WHERE user_id = ? AND provider = 'instagram'", user);
        if (rows.isEmpty()) throw new ResponseStatusException(HttpStatus.PRECONDITION_REQUIRED, "connect instagram first");
        var r = rows.get(0);
        if (effectiveEnd(r).isBefore(Instant.now())) throw new ResponseStatusException(HttpStatus.PRECONDITION_REQUIRED, "instagram link expired");
        return new Link(open((String) r.get("access_enc")), (String) r.get("target_id"), (String) r.get("target_url"));
    }

    /** keeps one file and answers its public address; its id is added to kept so a failed post can remove it again */
    String keep(UUID user, String type, byte[] bytes, List<String> kept) {
        byte[] b = new byte[16]; random.nextBytes(b);
        String id = HexFormat.of().formatHex(b);
        db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?,?,?,?)", id, user, type, bytes);
        kept.add(id);
        return GooglePublish.MEDIA + id;
    }

    /** the part of a post that keeps files for Instagram to fetch; it is given the list those files' ids go into */
    interface Post { Map<String, Object> run(List<String> kept) throws Exception; }

    /**
     * S15P31E109-558: runs a post and, if it does not go out, removes the files this request kept (only those ids). They are public by
     * their random address and nobody will fetch them any more; before, every failed post (a refused container, an expired link, a
     * container that never finished) left the person's photos on our domain for good. Instagram has its own copy once a container
     * is FINISHED, so removing them after a late failure costs nothing.
     */
    Map<String, Object> keeping(UUID user, Post post) throws Exception {
        List<String> kept = new ArrayList<>();
        boolean posted = false;
        try {
            Map<String, Object> out = post.run(kept);
            posted = true;
            return out;
        } catch (TokenRefused e) {
            endLink(user);
            throw e;
        } finally {
            if (!posted) PublishMediaCleanup.drop(db, user, kept);
        }
    }

    /**
     * The photo carousel. Either {@code image} (the photos themselves) or, since S15P31E109-870, {@code media_id} (once per card, in order): the cards
     * the server drew for this person (POST /publish/cards, {@link CardNews}). Those are already kept at their public address, so nothing is uploaded
     * again, and they are not this request's to remove: a refused post leaves them for the next try, like a rendered short sent to a reel.
     */
    @PostMapping(value = "/instagram/carousel", consumes = "multipart/form-data")
    Map<String, Object> carousel(@Caller.Owner String owner, @RequestParam String caption,
                                 @RequestParam(name = "record_id", required = false) String recordId,
                                 @RequestParam(name = "image", required = false) List<MultipartFile> images,
                                 @RequestParam(name = "media_id", required = false) List<String> mediaIds) throws Exception {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "instagram publishing is not set up");
        List<MultipartFile> photos = images == null ? List.of() : images.stream().filter(f -> !f.isEmpty()).limit(MAX_PHOTOS).toList();
        List<String> cards = mediaIds == null ? List.of() : mediaIds.stream().map(String::strip).filter(s -> !s.isEmpty()).limit(MAX_PHOTOS).toList();
        if (!photos.isEmpty() && !cards.isEmpty()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "photos or card ids, not both");
        if ((photos.isEmpty() && cards.isEmpty()) || caption.length() > 2200) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "1~10 photos, caption up to 2200");
        for (MultipartFile f : photos)
            if (f.getSize() > GooglePublish.MAX_PHOTO_BYTES || !"image/jpeg".equals(PublishFiles.photo(f.getBytes())))
                throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "JPEG photos of 5 MB or less");
        UUID user = app.userId(owner);
        return keeping(user, kept -> {
            Link l = link(user);
            List<String> cardUrls = cards.isEmpty() ? List.of() : cardUrls(user, cards);
            int count = cards.isEmpty() ? photos.size() : cardUrls.size();
            // the address Instagram fetches the i-th picture from: a card is there already; an uploaded photo is kept first (and removed again if the post fails)
            java.util.function.IntFunction<String> urlOf = i -> {
                if (!cards.isEmpty()) return cardUrls.get(i);
                try { return keep(user, "image/jpeg", photos.get(i).getBytes(), kept); }
                catch (java.io.IOException e) { throw new java.io.UncheckedIOException(e); }
            };
            String container;
            if (count == 1) {
                container = create(l, "image_url=" + enc(urlOf.apply(0)) + "&caption=" + enc(caption));
            } else {
                List<String> children = new ArrayList<>();
                for (int i = 0; i < count; i++) children.add(create(l, "is_carousel_item=true&image_url=" + enc(urlOf.apply(i))));
                container = create(l, "media_type=CAROUSEL&children=" + enc(String.join(",", children)) + "&caption=" + enc(caption));
            }
            // -532: Instagram fetches and processes the photos first; publishing before FINISHED is refused with 9007
            // "Media ID is not available" (seen with a 9-photo carousel on 2026-11-10), so wait as the reel and story do
            waitFinished(l, container);
            return finish(user, l, container, recordId, "instagram");
        });
    }

    /** the public addresses of cards the server drew for this person (JPEG, id in the order given); 404 when one is not theirs or is gone */
    List<String> cardUrls(UUID user, List<String> ids) {
        List<String> urls = new ArrayList<>();
        for (String id : ids) {
            if (!id.matches("[0-9a-f]{32}")) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such card");
            var rows = db.queryForList("SELECT content_type FROM app_service.publish_media WHERE id = ? AND user_id = ?", String.class, id, user);
            if (rows.isEmpty() || !"image/jpeg".equals(rows.get(0))) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such card");
            urls.add(GooglePublish.MEDIA + id);
        }
        return urls;
    }

    @PostMapping(value = "/instagram/reel", consumes = "multipart/form-data")
    Map<String, Object> reel(@Caller.Owner String owner, @RequestParam String caption,
                             @RequestParam(name = "record_id", required = false) String recordId,
                             @RequestParam(name = "media_id", required = false) String mediaId,
                             @RequestParam(required = false) MultipartFile video) throws Exception {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "instagram publishing is not set up");
        if (caption.length() > 2200) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "caption up to 2200");
        UUID user = app.userId(owner);
        return keeping(user, kept -> {
            String url;
            if (mediaId != null && !mediaId.isBlank()) {   // a short the server rendered for this person (phone): not kept by this request, so never removed by it
                var rows = db.queryForList("SELECT content_type FROM app_service.publish_media WHERE id = ? AND user_id = ?", String.class, mediaId, user);
                if (rows.isEmpty() || !rows.get(0).startsWith("video/")) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such short");
                url = GooglePublish.MEDIA + mediaId;
            } else {
                if (video == null || video.isEmpty() || video.getSize() > GooglePublish.MAX_VIDEO_BYTES)
                    throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "an MP4 video of 40 MB or less");
                byte[] bytes = video.getBytes();
                url = keep(user, PublishFiles.mp4(bytes), bytes, kept);
            }
            Link l = link(user);
            String container = create(l, "media_type=REELS&share_to_feed=true&video_url=" + enc(url) + "&caption=" + enc(caption));
            // Instagram downloads and processes the video first: wait for FINISHED (about 10–60 s)
            for (int i = 0; i < 60; i++) {
                JsonNode s = get(GRAPH + "/" + container + "?fields=status_code,status", l.token());
                if (tokenRefused(s)) throw new TokenRefused();
                String code = s.path("status_code").asText("");
                if ("FINISHED".equals(code)) break;
                if ("ERROR".equals(code) || "EXPIRED".equals(code)) {
                    log.warn("instagram reel processing failed: {}", s.path("status").asText(""));
                    throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram could not process the video");
                }
                Thread.sleep(3000);
            }
            return finish(user, l, container, recordId, "instagram_reel");
        });
    }

    /**
     * 스토리 (S15P31E109-401). A story has no caption and the API cannot add stickers or links, so the words are drawn
     * into the picture: either the short itself (already 9:16 with captions) or one 720x1280 card made from the
     * finished-dish photo with the style's opening card (dish, steps, minutes) on top.
     */
    @PostMapping(value = "/instagram/story", consumes = "multipart/form-data")
    Map<String, Object> story(@Caller.Owner String owner,
                              @RequestParam(name = "record_id", required = false) String recordId,
                              @RequestParam(name = "media_id", required = false) String mediaId,
                              @RequestParam(required = false) MultipartFile video,
                              @RequestParam(required = false) MultipartFile image,
                              @RequestParam(defaultValue = "") String dish, @RequestParam(defaultValue = "1") int minutes,
                              @RequestParam(name = "label", required = false) List<String> labels,
                              @RequestParam(defaultValue = "speed") String style, @RequestParam(defaultValue = "") String hook) throws Exception {
        if (!configured()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "instagram publishing is not set up");
        UUID user = app.userId(owner);
        return keeping(user, kept -> {
            String form;
            if (mediaId != null && !mediaId.isBlank()) {
                var rows = db.queryForList("SELECT content_type FROM app_service.publish_media WHERE id = ? AND user_id = ?", String.class, mediaId, user);
                if (rows.isEmpty() || !rows.get(0).startsWith("video/")) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such short");
                form = "media_type=STORIES&video_url=" + enc(GooglePublish.MEDIA + mediaId);
            } else if (video != null && !video.isEmpty()) {
                if (video.getSize() > GooglePublish.MAX_VIDEO_BYTES)
                    throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "an MP4 video of 40 MB or less");
                byte[] bytes = video.getBytes();
                form = "media_type=STORIES&video_url=" + enc(keep(user, PublishFiles.mp4(bytes), bytes, kept));
            } else if (image != null && !image.isEmpty()) {
                if (image.getSize() > GooglePublish.MAX_PHOTO_BYTES)
                    throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo of 5 MB or less");
                PublishFiles.photo(image.getBytes());
                if (dish.isBlank() || dish.length() > 40 || hook.length() > 40) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "dish 1~40, hook up to 40");
                form = "media_type=STORIES&image_url=" + enc(keep(user, "image/jpeg", storyCard(image.getBytes(), dish, Math.max(1, minutes),
                    labels == null ? List.of() : labels.stream().limit(ShortRender.MAX_STEPS).toList(), ShortRender.Look.of(style), hook), kept));
            } else throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "a short, a video or a photo");
            Link l = link(user);
            String container = create(l, form);
            if (form.contains("video_url")) waitFinished(l, container);
            return finish(user, l, container, recordId, "instagram_story");
        });
    }

    // the photo filling a 9:16 frame (cover), the style's opening card on top, as a JPEG
    byte[] storyCard(byte[] photo, String dish, int minutes, List<String> labels, ShortRender.Look look, String hook) throws Exception {
        var src = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(photo));
        if (src == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "the photo could not be read");
        int W = ShortRender.W, H = ShortRender.H;
        var out = new java.awt.image.BufferedImage(W, H, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var g = out.createGraphics();
        g.setRenderingHint(java.awt.RenderingHints.KEY_INTERPOLATION, java.awt.RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        // S15P31E109-534: the photo fills the look's picture area (the whole screen, except the clean look, which keeps it under its
        // cream title area), so the dish is not half hidden behind the title
        var area = look.area();
        double k = Math.max((double) area.w() / src.getWidth(), (double) area.h() / src.getHeight());
        int dw = (int) Math.round(src.getWidth() * k), dh = (int) Math.round(src.getHeight() * k);
        g.setClip(area.x(), area.y(), area.w(), area.h());
        g.drawImage(src, area.x() + (area.w() - dw) / 2, area.y() + (area.h() - dh) / 2, dw, dh, null);
        g.setClip(null);
        g.drawImage(render.titleCard(dish, Math.max(1, labels.size()), minutes, look, hook, labels.isEmpty() ? List.of(dish) : labels), 0, 0, null);
        g.dispose();
        var bo = new java.io.ByteArrayOutputStream();
        javax.imageio.ImageIO.write(out, "jpg", bo);
        return bo.toByteArray();
    }

    void waitFinished(Link l, String container) throws Exception {
        for (int i = 0; i < 60; i++) {
            JsonNode s = get(GRAPH + "/" + container + "?fields=status_code,status", l.token());
            if (tokenRefused(s)) throw new TokenRefused();
            String code = s.path("status_code").asText("");
            if ("FINISHED".equals(code)) return;
            if ("ERROR".equals(code) || "EXPIRED".equals(code)) {
                log.warn("instagram video processing failed: {}", s.path("status").asText(""));
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram could not process the video");
            }
            Thread.sleep(3000);
        }
    }

    String create(Link l, String form) throws Exception {
        JsonNode r = post(GRAPH + "/" + l.igId() + "/media", form, l.token());
        if (!r.has("id")) {
            log.warn("instagram media container refused: {}", GooglePublish.cut(r.toString()));
            if (tokenRefused(r)) throw new TokenRefused();
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram refused the media");
        }
        return r.path("id").asText();
    }

    Map<String, Object> finish(UUID user, Link l, String container, String recordId, String provider) throws Exception {
        JsonNode r = post(GRAPH + "/" + l.igId() + "/media_publish", "creation_id=" + enc(container), l.token());
        if (!r.has("id")) {
            log.warn("instagram publish refused: {}", GooglePublish.cut(r.toString()));
            if (tokenRefused(r)) throw new TokenRefused();
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram refused the post");
        }
        String url = get(GRAPH + "/" + r.path("id").asText() + "?fields=permalink", l.token()).path("permalink").asText("");
        if (url.isBlank()) url = "https://www.instagram.com/" + l.account().replace("@", "") + "/";
        db.update("INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES (?,?,?,?)", user, recordId, provider, url);
        return Map.of("url", url);
    }

    // ---------- http ----------
    JsonNode get(String url, String token) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(20)).GET();
        if (token != null) b.header("Authorization", "Bearer " + token);
        return json.readTree(http.send(b.build(), HttpResponse.BodyHandlers.ofString()).body());
    }
    JsonNode post(String url, String form, String token) throws Exception {
        return json.readTree(http.send(HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(60))
            .header("Authorization", "Bearer " + token).header("Content-Type", "application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofString(form)).build(), HttpResponse.BodyHandlers.ofString()).body());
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
    static String enc(String s) { return URLEncoder.encode(s, StandardCharsets.UTF_8); }
}
