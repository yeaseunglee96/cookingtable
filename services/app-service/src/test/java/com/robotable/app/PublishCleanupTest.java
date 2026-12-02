package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

import javax.imageio.ImageIO;
import javax.net.ssl.SSLSession;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

/**
 * S15P31E109-558: what a publish request kept for the blog or Instagram to fetch goes again when the post does not go out (only that
 * request's files), and the cafe takes the same 5 MB photo limit as the blog. Real database; Google, Instagram and Naver are never called:
 * the calls out are replaced by answers the test chooses.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class PublishCleanupTest {
    static final String KEY = Base64.getEncoder().encodeToString(new byte[32]);
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    AppApi api;
    UUID user, other;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE publish_cleanup_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/publish_cleanup_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header");
        sql = app.getBean(JdbcTemplate.class);
        api = app.getBean(AppApi.class);
        user = person("cleaner");
        other = person("bystander");
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'google', 'a', 'r', now(), '1', 'https://x.blogspot.com/')", user);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    UUID person(String owner) {
        UUID id = UUID.randomUUID();
        sql.update("INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES (?,?,?)", id, owner, owner);
        return id;
    }
    @BeforeEach void clean() {
        sql.update("DELETE FROM app_service.publish_media");
        sql.update("DELETE FROM app_service.publish_post");
        // media the person made earlier (a rendered short, or an earlier post) and somebody else's: these are never this request's to remove
        sql.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES ('" + "a".repeat(32) + "', ?, 'video/mp4', ?)", user, new byte[] {0, 0, 0, 0, 'f', 't', 'y', 'p'});
        sql.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES ('" + "b".repeat(32) + "', ?, 'image/jpeg', ?)", other, new byte[] {1});
    }
    int mediaOf(UUID who) { return sql.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE user_id = ?", Integer.class, who); }

    static byte[] jpeg(int px) throws Exception {
        var out = new ByteArrayOutputStream();
        ImageIO.write(new java.awt.image.BufferedImage(px, px, java.awt.image.BufferedImage.TYPE_INT_RGB), "jpg", out);
        return out.toByteArray();
    }
    static List<MultipartFile> photos(int n) throws Exception {
        var list = new java.util.ArrayList<MultipartFile>();
        for (int i = 0; i < n; i++) list.add(new MockMultipartFile("image", "p" + i + ".jpg", "image/jpeg", jpeg(16 + i)));
        return list;
    }

    /** an answer from "Google", as the HTTP client would give it */
    static HttpResponse<String> reply(int code, String body) {
        return new HttpResponse<>() {
            public int statusCode() { return code; }
            public HttpRequest request() { return null; }
            public Optional<HttpResponse<String>> previousResponse() { return Optional.empty(); }
            public HttpHeaders headers() { return HttpHeaders.of(Map.of(), (a, b) -> true); }
            public String body() { return body; }
            public Optional<SSLSession> sslSession() { return Optional.empty(); }
            public URI uri() { return URI.create("http://localhost/"); }
            public HttpClient.Version version() { return HttpClient.Version.HTTP_1_1; }
        };
    }

    GooglePublish google(HttpResponse<String> answer) {
        return new GooglePublish(sql, api, "id", "secret", KEY) {
            @Override HttpResponse<String> withToken(Link link, UUID u, Call call) { return answer; }   // never reaches Google
        };
    }

    // ---------- Blogger ----------
    @Test void aBloggerPostThatGoesOutKeepsItsPhotos() throws Exception {
        var out = google(reply(200, "{\"url\":\"https://x.blogspot.com/p/1.html\"}")).postBlog("cleaner", "제목", "<p>a</p><p><img src='#0' /></p><p><img src='#1' /></p>", "rec", photos(2));
        assertEquals(2, out.get("photos"));
        assertEquals(1 + 2, mediaOf(user), "the blog shows these two now: they stay");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.publish_post WHERE user_id = ? AND provider = 'blogger'", Integer.class, user));
    }

    @Test void aBloggerPostThatBloggerRefusesRemovesThePhotosItKept() throws Exception {
        var e = assertThrows(ResponseStatusException.class, () -> google(reply(500, "{}")).postBlog("cleaner", "제목", "<p><img src='#0' /></p>", null, photos(3)));
        assertEquals(HttpStatus.BAD_GATEWAY, e.getStatusCode());
        assertEquals(1, mediaOf(user), "only the one that was there before is left");
        assertEquals(1, mediaOf(other), "and nobody else's media was touched");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.publish_post", Integer.class));
    }

    @Test void aBloggerPostWithoutAUsableLoginAlsoRemovesThem() throws Exception {
        // the token ran out and there is no refresh token: the real withToken answers 428 after the photos were kept
        var real = new GooglePublish(sql, api, "id", "secret", KEY);
        sql.update("UPDATE app_service.publish_link SET expires_at = now() - interval '1 hour', refresh_enc = '' WHERE user_id = ? AND provider = 'google'", user);
        var e = assertThrows(ResponseStatusException.class, () -> real.postBlog("cleaner", "제목", "<p><img src='#0' /></p>", null, photos(2)));
        assertEquals(HttpStatus.PRECONDITION_REQUIRED, e.getStatusCode());
        assertEquals(1, mediaOf(user));
    }

    // ---------- Instagram ----------
    /** Instagram with its calls out replaced: create() fails at the given call (0: never), the processing wait and the final publish succeed */
    InstagramPublish instagram(int failAtCreate, AtomicInteger creates) {
        var ig = new InstagramPublish(sql, api, null, "app", "secret", "cfg", "", KEY) {
            @Override String create(Link l, String form) {
                if (creates.incrementAndGet() == failAtCreate) throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram refused the media");
                return "container" + creates.get();
            }
            @Override void waitFinished(Link l, String container) { }
            @Override Map<String, Object> finish(UUID u, Link l, String container, String recordId, String provider) { return Map.of("url", "https://www.instagram.com/p/x/"); }
        };
        sql.update("DELETE FROM app_service.publish_link WHERE user_id = ? AND provider = 'instagram'", user);
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'instagram', ?, '', now() + interval '30 days', 'ig1', '@cook')", user, ig.seal("token"));
        return ig;
    }

    @Test void anInstagramCarouselThatGoesOutKeepsItsPhotos() throws Exception {
        var out = instagram(0, new AtomicInteger()).carousel("cleaner", "맛있어요", null, photos(3), null);
        assertEquals("https://www.instagram.com/p/x/", out.get("url"));
        assertEquals(1 + 3, mediaOf(user));
    }

    @Test void anInstagramCarouselThatFailsHalfWayRemovesEveryPhotoItKept() throws Exception {
        var creates = new AtomicInteger();
        var e = assertThrows(ResponseStatusException.class, () -> instagram(3, creates).carousel("cleaner", "맛있어요", null, photos(3), null));   // the third item is refused
        assertEquals(HttpStatus.BAD_GATEWAY, e.getStatusCode());
        assertEquals(3, creates.get());
        assertEquals(1, mediaOf(user), "all three photos kept for this request (the third just before its refusal) were removed");
        assertEquals(1, mediaOf(other));
    }

    @Test void anExpiredInstagramLoginKeepsNothing() throws Exception {
        var ig = instagram(0, new AtomicInteger());
        sql.update("UPDATE app_service.publish_link SET expires_at = now() - interval '1 day' WHERE user_id = ? AND provider = 'instagram'", user);
        var e = assertThrows(ResponseStatusException.class, () -> ig.carousel("cleaner", "x", null, photos(2), null));
        assertEquals(HttpStatus.PRECONDITION_REQUIRED, e.getStatusCode());
        assertEquals(1, mediaOf(user));
    }

    static byte[] mp4() { return new byte[] {0, 0, 0, 24, 'f', 't', 'y', 'p', 'i', 's', 'o', 'm', 0, 0, 0, 0}; }

    @Test void aReelFromAnUploadedVideoIsRemovedWhenItFailsButARenderedShortIsNot() throws Exception {
        var e = assertThrows(ResponseStatusException.class, () -> instagram(1, new AtomicInteger()).reel("cleaner", "x", null, null,
            new MockMultipartFile("video", "v.mp4", "video/mp4", mp4())));
        assertEquals(HttpStatus.BAD_GATEWAY, e.getStatusCode());
        assertEquals(1, mediaOf(user), "the uploaded video was kept for this request and removed");
        // a short the server rendered earlier (media_id) was not kept by this request: a refused reel must leave it for the next try
        assertThrows(ResponseStatusException.class, () -> instagram(1, new AtomicInteger()).reel("cleaner", "x", null, "a".repeat(32), null));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE id = ?", Integer.class, "a".repeat(32)));
    }

    // ---------- Naver cafe ----------
    /** counts how many times the upload is read: each getBytes() reads the whole file again */
    static class CountingFile extends MockMultipartFile {
        final AtomicInteger reads = new AtomicInteger();
        CountingFile(byte[] content) { super("image", "c.jpg", "image/jpeg", content); }
        @Override public byte[] getBytes() throws java.io.IOException { reads.incrementAndGet(); return super.getBytes(); }
    }

    AppApi stopsHere() {
        return new AppApi(null, null, null) { @Override UUID userId(String owner) { throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "stop here"); } };
    }

    @Test void aCafePhotoOverFiveMegabytesIsRefused() throws Exception {
        byte[] big = new byte[(int) GooglePublish.MAX_PHOTO_BYTES + 1];
        System.arraycopy(jpeg(16), 0, big, 0, 4);   // starts like a JPEG: only the size is wrong
        var cafe = new NaverPublish(sql, stopsHere(), "id", "secret", "1", "1", KEY);
        var e = assertThrows(ResponseStatusException.class, () -> cafe.postCafe("cleaner", "제목", "<p>a</p>", null, List.of(new MockMultipartFile("image", "big.jpg", "image/jpeg", big))));
        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, e.getStatusCode(), "the same 415 and words as the blog");
        assertEquals("photos must be images of 5 MB or less", e.getReason());
    }

    @Test void eachCafePhotoIsReadOnce() throws Exception {
        var a = new CountingFile(jpeg(16)); var b = new CountingFile(jpeg(24));
        var cafe = new NaverPublish(sql, stopsHere(), "id", "secret", "1", "1", KEY);
        var e = assertThrows(ResponseStatusException.class, () -> cafe.postCafe("cleaner", "제목", "<p>a</p>", null, List.of(a, b)));
        assertEquals(HttpStatus.UNAUTHORIZED, e.getStatusCode(), "the photos passed, and the stand-in login stopped it");
        assertEquals(1, a.reads.get());
        assertEquals(1, b.reads.get());
        // a photo that is not a picture is still refused (the check on the bytes)
        var fake = assertThrows(ResponseStatusException.class, () -> cafe.postCafe("cleaner", "제목", "<p>a</p>", null, List.of(new MockMultipartFile("image", "x.jpg", "image/jpeg", "<svg/>".getBytes()))));
        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, fake.getStatusCode());
    }
}
