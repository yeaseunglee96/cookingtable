package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

import javax.imageio.ImageIO;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-870: the card news the server draws in the shorts' eight designs. The step photos come in (multipart, as the short and the carousel send them),
 * up to ten JPEG cards (cover + up to 8 steps + ending) are kept in publish_media, and the Instagram carousel posts them by media_id. Real HTTP, Flyway and a
 * disposable PostgreSQL 16; Instagram itself is never called (its calls out are replaced by answers the test chooses), and no model is called.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class CardNewsTest {
    static final String KEY = java.util.Base64.getEncoder().encodeToString(new byte[32]);
    static final String OWNER = "card-cook", OTHER = "card-bystander";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    AppApi api;
    CardNews cards;
    String base;
    UUID user, other;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body, String type) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE card_news_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/card_news_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header");
        sql = app.getBean(JdbcTemplate.class);
        api = app.getBean(AppApi.class);
        cards = new CardNews(sql, api);
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        user = person(OWNER);
        other = person(OTHER);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    UUID person(String owner) {
        UUID id = UUID.randomUUID();
        sql.update("INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES (?,?,?)", id, owner, owner);
        return id;
    }
    @BeforeEach void clean() { sql.update("DELETE FROM app_service.publish_media"); }

    int mediaOf(UUID who) { return sql.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE user_id = ?", Integer.class, who); }

    // ---------- pictures ----------
    static byte[] jpeg(int w, int h, Color c) throws Exception {
        var im = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics();
        g.setColor(c); g.fillRect(0, 0, w, h);
        g.setColor(Color.WHITE); g.fillOval(w / 4, h / 4, w / 2, h / 2);
        g.dispose();
        var out = new ByteArrayOutputStream();
        ImageIO.write(im, "jpg", out);
        return out.toByteArray();
    }

    /** the same JPEG with comment segments added until it is about `size` bytes: a real picture that is big in bytes, not in pixels */
    static byte[] padded(byte[] jpeg, int size) {
        var out = new ByteArrayOutputStream();
        out.write(jpeg, 0, 2);   // SOI
        for (int have = jpeg.length; have < size; have += 65_535) {
            out.write(0xFF); out.write(0xFE); out.write(0xFF); out.write(0xFF);   // COM, length 65535 (its own two bytes included)
            out.write(new byte[65_533], 0, 65_533);
        }
        out.write(jpeg, 2, jpeg.length - 2);
        return out.toByteArray();
    }

    // ---------- HTTP ----------
    Reply multipart(String owner, String path, List<Object[]> parts) throws Exception {
        String boundary = "----cardtest" + UUID.randomUUID();
        var out = new ByteArrayOutputStream();
        for (Object[] p : parts) {
            out.write(("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + p[0] + "\"" + (p[1] == null ? "" : "; filename=\"" + p[1] + "\"") + "\r\n"
                + (p[2] == null ? "" : "Content-Type: " + p[2] + "\r\n") + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.write((byte[]) p[3]);
            out.write("\r\n".getBytes());
        }
        out.write(("--" + boundary + "--\r\n").getBytes());
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "multipart/form-data; boundary=" + boundary)
            .POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray()));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        String type = r.headers().firstValue("content-type").orElse("");
        return new Reply(r.statusCode(), r.body().length > 0 && type.contains("json") ? json.readTree(r.body()) : null, type);
    }
    static Object[] field(String name, String value) { return new Object[] {name, null, null, value.getBytes(StandardCharsets.UTF_8)}; }
    static Object[] file(String name, byte[] bytes) { return new Object[] {name, "f.jpg", "image/jpeg", bytes}; }

    /** the fields every request needs, for the steps given */
    List<Object[]> form(String style, String... labels) {
        var parts = new ArrayList<Object[]>(List.of(field("dish", "불고기"), field("minutes", "4"), field("style", style), field("mark", "true"),
            field("hook", "퇴근 후 십 분이면 돼요"), field("cta", "저장해 두세요"), field("level", "쉬움"), field("serv", "2"), field("date", "2026-11-13")));
        for (int i = 0; i < labels.length; i++) { parts.add(field("label", labels[i])); parts.add(field("at", String.valueOf(20 + 55 * i))); }
        return parts;
    }

    static final Color[] COLORS = {new Color(200, 70, 40), new Color(60, 140, 70), new Color(50, 90, 180), new Color(190, 160, 40), new Color(120, 60, 150)};

    /** the request with the value of one field replaced */
    static List<Object[]> with(List<Object[]> parts, String name, String value) {
        var out = new ArrayList<Object[]>();
        for (Object[] p : parts) out.add(p[0].equals(name) ? field(name, value) : p);
        return out;
    }

    String[] steps(int n) {
        String[] out = new String[n];
        for (int i = 0; i < n; i++) out[i] = "단계 " + (i + 1) + " 볶기";
        return out;
    }

    // ---------- grouping: no more than 8 step cards ----------
    @Test void upToEightStepsAreOneCardEach() {
        for (int n = 1; n <= CardNews.MAX_STEP_CARDS; n++) {
            var names = new ArrayList<String>();
            for (int i = 0; i < n; i++) names.add("단계 " + (i + 1));
            var g = CardNews.group(names, CardNews.MAX_STEP_CARDS);
            assertEquals(n, g.size());
            for (int i = 0; i < n; i++) { assertEquals(List.of(i), g.get(i).from()); assertEquals("단계 " + (i + 1), g.get(i).label()); }
        }
    }

    @Test void moreStepsAreMergedByTheShortestNeighbouringPairAndKeepTheirOrder() {
        // 9 steps, one card too many: the two neighbours whose joined name is the shortest become one card ("물 · 면"), nothing else changes
        var names = List.of("양파를 아주 얇게 썰어 준비하기", "고추 송송", "마늘 다지기와 생강 손질하기", "물", "면", "소스를 넣고 오래 졸이기", "그릇에 담아 모양내기", "치즈 올리기와 굽기", "파슬리 뿌려 마무리");
        var g = CardNews.group(names, 8);
        assertEquals(8, g.size());
        assertEquals(List.of(3, 4), g.get(3).from(), "물 + 면");
        assertEquals("물 · 면", g.get(3).label());
        var seen = new ArrayList<Integer>();
        for (var card : g) seen.addAll(card.from());
        assertEquals(List.of(0, 1, 2, 3, 4, 5, 6, 7, 8), seen, "every step is in exactly one card, in order");
        assertEquals(List.of(0), g.get(0).from());
        assertEquals(List.of(8), g.get(7).from(), "the first and the last step stay their own cards here");
    }

    @Test void thirtyStepsBecomeEightCardsCoveringEveryStepOnce() {
        var names = new ArrayList<String>();
        for (int i = 0; i < 30; i++) names.add("단계 " + (i + 1) + (i % 3 == 0 ? " 손질" : ""));
        var g = CardNews.group(names, CardNews.MAX_STEP_CARDS);
        assertEquals(8, g.size());
        var seen = new ArrayList<Integer>();
        for (var card : g) { assertFalse(card.from().isEmpty()); seen.addAll(card.from()); }
        for (int i = 0; i < 30; i++) assertEquals(i, seen.get(i), "in order, once each");
        assertEquals(30, seen.size());
        // the same input always gives the same cards
        assertEquals(g, CardNews.group(names, CardNews.MAX_STEP_CARDS));
    }

    @Test void equalNamesMergeFromTheFrontAndALimitBelowOneStillGivesOneCard() {
        var names = new ArrayList<String>();
        for (int i = 0; i < 9; i++) names.add("볶기");
        var g = CardNews.group(names, 8);
        assertEquals(List.of(0, 1), g.get(0).from(), "a tie goes to the earlier pair");
        assertEquals(1, CardNews.group(names, 0).size());
        assertEquals(9, CardNews.group(names, 0).get(0).from().size());
        // the app's "(뒤)" tail and a closing mark are not in the card's name
        assertEquals("양파 볶기", CardNews.group(List.of("양파 볶기 (뒤)"), 8).get(0).label());
        assertEquals("양파 볶기 · 밥 넣기", CardNews.group(List.of("양파 볶기!", "밥 넣기"), 1).get(0).label());
    }

    // ---------- POST /publish/cards over real HTTP ----------
    @Test void fourStepsGiveSixCardsKeptAsJpegAtTheirPublicAddresses() throws Exception {
        var parts = form("neon", steps(4));
        for (int i = 0; i < 4; i++) parts.add(file("photo_" + i, jpeg(1280, 720, COLORS[i])));
        parts.add(file("cover", jpeg(900, 1200, COLORS[4])));
        var r = multipart(OWNER, "/publish/cards", parts);
        assertEquals(200, r.code());
        var b = r.body();
        assertEquals("neon", b.get("style").asText());
        assertEquals(1080, b.get("width").asInt());
        assertEquals(1350, b.get("height").asInt());
        assertEquals("jpeg", b.get("format").asText());
        assertEquals(4, b.get("steps").asInt());
        assertEquals(4, b.get("shown").asInt());
        assertFalse(b.get("merged").asBoolean());
        assertEquals(6, b.get("count").asInt());
        var list = b.get("cards");
        assertEquals(6, list.size());
        assertEquals("cover", list.get(0).get("kind").asText());
        assertEquals("end", list.get(5).get("kind").asText());
        for (int i = 1; i <= 4; i++) {
            assertEquals("step", list.get(i).get("kind").asText());
            assertEquals(i - 1, list.get(i).get("step").asInt());
            assertEquals(1, list.get(i).get("from").size());
            assertEquals(i - 1, list.get(i).get("from").get(0).asInt());
        }
        assertEquals(6, b.get("media_ids").size());
        var seen = new java.util.HashSet<String>();
        for (int i = 0; i < 6; i++) {
            String id = list.get(i).get("media_id").asText();
            assertTrue(id.matches("[0-9a-f]{32}"), id);
            assertTrue(id.startsWith(CardNews.ID_MARK), "cards are recognisable by their id");
            assertEquals(GooglePublish.MEDIA + id, list.get(i).get("url").asText());
            assertEquals(id, b.get("media_ids").get(i).asText());
            assertTrue(seen.add(id), "every card has its own id");
            assertEquals("image/jpeg", sql.queryForObject("SELECT content_type FROM app_service.publish_media WHERE id = ? AND user_id = ?", String.class, id, user));
        }
        assertEquals(6, mediaOf(user));
        assertEquals(0, mediaOf(other));
        // the public address serves the picture itself: a JPEG, 1080x1350, cached for a long time (Instagram fetches it from there)
        var get = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/media/" + list.get(2).get("media_id").asText())).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        assertEquals(200, get.statusCode());
        assertEquals("image/jpeg", get.headers().firstValue("content-type").orElse(""));
        var im = ImageIO.read(new ByteArrayInputStream(get.body()));
        assertEquals(1080, im.getWidth());
        assertEquals(1350, im.getHeight());
        assertEquals("image/jpeg", PublishFiles.photo(get.body()));
    }

    @Test void moreThanEightStepsMakeTenCardsAndSayWhichStepsEachOneMerged() throws Exception {
        var parts = form("timeline", steps(12));
        for (int i = 0; i < 12; i++) parts.add(file("photo_" + i, jpeg(640, 480, COLORS[i % 5])));
        var r = multipart(OWNER, "/publish/cards", parts);
        assertEquals(200, r.code());
        var b = r.body();
        assertEquals(12, b.get("steps").asInt());
        assertEquals(8, b.get("shown").asInt());
        assertTrue(b.get("merged").asBoolean());
        assertEquals(10, b.get("count").asInt(), "the Instagram carousel's limit: cover + 8 steps + ending");
        var seen = new ArrayList<Integer>();
        for (var card : b.get("cards")) for (var s : card.get("from")) seen.add(s.asInt());
        assertEquals(List.of(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11), seen);
        assertEquals(10, mediaOf(user));
        // the numbering of the cards is the cards': the last step card is 7 (0-based), the 8th
        assertEquals(7, b.get("cards").get(8).get("step").asInt());
    }

    @Test void stepsWithoutAPhotoAndRequestsWithoutAnyPhotoStillGetCards() throws Exception {
        var some = form("polaroid", steps(3));
        some.add(file("photo_0", jpeg(400, 400, COLORS[0])));
        some.add(file("photo_2", jpeg(400, 400, COLORS[2])));
        assertEquals(5, multipart(OWNER, "/publish/cards", some).body().get("count").asInt(), "step 1 has no photo: its card is drawn without one");
        assertEquals(5, multipart(OWNER, "/publish/cards", form("wide", steps(3))).body().get("count").asInt(), "no photo at all: the cards are lettering on a dark background");
        // the old way of sending the photos (once per step, in order, as the carousel does) works too
        var legacy = form("sticker", steps(2));
        legacy.add(file("image", jpeg(400, 400, COLORS[0])));
        legacy.add(file("image", jpeg(400, 400, COLORS[1])));
        assertEquals(4, multipart(OWNER, "/publish/cards", legacy).body().get("count").asInt());
    }

    @Test void anOldStyleNameAndAnUnknownOneStillGetTheNewDesigns() throws Exception {
        assertEquals("polaroid", multipart(OWNER, "/publish/cards", form("vlog", steps(2))).body().get("style").asText());
        assertEquals("retro", multipart(OWNER, "/publish/cards", form("nonsense", steps(2))).body().get("style").asText());
        for (String k : ShortRender.Look.KEYS) assertEquals(k, multipart(OWNER, "/publish/cards", form(k, steps(1))).body().get("style").asText());
    }

    @Test void aSingleStepNameWithACommaIsNotSplitIntoTwoSteps() throws Exception {
        var parts = form("retro", "양파, 고추 볶기");
        var b = multipart(OWNER, "/publish/cards", parts).body();
        assertEquals(1, b.get("steps").asInt());
        assertEquals(3, b.get("count").asInt());
    }

    @Test void theRequestIsCheckedBeforeAnyCardIsDrawn() throws Exception {
        var ok = form("retro", steps(2));
        // no steps, too many steps
        assertEquals(422, multipart(OWNER, "/publish/cards", List.<Object[]>of(field("dish", "불고기"))).code());
        assertEquals(422, multipart(OWNER, "/publish/cards", form("retro", steps(CardNews.MAX_STEPS_IN + 1))).code());
        // a dish name, intro, closing line or detail that is too long, or no dish name
        var longDish = new ArrayList<>(ok); longDish.set(0, field("dish", "가".repeat(41)));
        assertEquals(422, multipart(OWNER, "/publish/cards", longDish).code());
        var noDish = new ArrayList<>(ok); noDish.set(0, field("dish", "  "));
        assertEquals(422, multipart(OWNER, "/publish/cards", noDish).code());
        assertEquals(422, multipart(OWNER, "/publish/cards", with(ok, "hook", "가".repeat(41))).code());
        assertEquals(422, multipart(OWNER, "/publish/cards", with(ok, "cta", "가".repeat(41))).code());
        assertEquals(422, multipart(OWNER, "/publish/cards", with(ok, "level", "가".repeat(21))).code());
        assertEquals(422, multipart(OWNER, "/publish/cards", with(ok, "date", "2026-11-13".repeat(3))).code());
        // a photo for a step that does not exist, and photos that do not match the steps one for one
        var ghost = new ArrayList<>(ok); ghost.add(file("photo_5", jpeg(40, 40, COLORS[0])));
        assertEquals(422, multipart(OWNER, "/publish/cards", ghost).code());
        var named = new ArrayList<>(ok); named.add(file("photo_x", jpeg(40, 40, COLORS[0])));
        assertEquals(422, multipart(OWNER, "/publish/cards", named).code());
        var half = new ArrayList<>(ok); half.add(file("image", jpeg(40, 40, COLORS[0])));
        assertEquals(422, multipart(OWNER, "/publish/cards", half).code());
        // not a picture, a picture of another kind, one over 5 MB, one with far too many pixels
        var fake = new ArrayList<>(ok); fake.add(new Object[] {"photo_0", "a.jpg", "image/jpeg", "<html>hi</html>".getBytes()});
        assertEquals(415, multipart(OWNER, "/publish/cards", fake).code());
        var gif = new ArrayList<>(ok); gif.add(new Object[] {"photo_0", "a.gif", "image/gif", "GIF89a......".getBytes()});
        assertEquals(415, multipart(OWNER, "/publish/cards", gif).code());
        var big = new ArrayList<>(ok); big.add(file("photo_0", padded(jpeg(40, 40, COLORS[0]), (int) GooglePublish.MAX_PHOTO_BYTES + 100_000)));
        assertEquals(415, multipart(OWNER, "/publish/cards", big).code());
        byte[] huge = jpeg(40, 40, COLORS[0]);
        for (int i = 0; i + 8 < huge.length; i++) if ((huge[i] & 255) == 0xFF && (huge[i + 1] & 255) == 0xC0) { huge[i + 5] = 0x1F; huge[i + 6] = 0x40; huge[i + 7] = 0x1F; huge[i + 8] = 0x40; break; }   // 8000 x 8000
        var pixels = new ArrayList<>(ok); pixels.add(file("photo_0", huge));
        assertEquals(415, multipart(OWNER, "/publish/cards", pixels).code());
        // somebody who never joined (a complete request: the check that fails is the login)
        assertEquals(401, multipart("nobody", "/publish/cards", ok).code());
        assertEquals(0, mediaOf(user), "nothing was drawn or kept for any of these");
        assertEquals(200, multipart(OWNER, "/publish/cards", with(ok, "hook", "가".repeat(40))).code(), "forty characters is the limit, not thirty-nine");
    }

    @Test void photosOverSixtyMegabytesInAllAreRefusedWith413() throws Exception {
        byte[] one = padded(jpeg(64, 64, COLORS[0]), 4_900_000);
        var parts = form("retro", steps(13));
        for (int i = 0; i < 13; i++) parts.add(file("photo_" + i, one));   // 13 x 4.9 MB: each is fine, together they are not
        assertEquals(413, multipart(OWNER, "/publish/cards", parts).code());
        assertEquals(0, mediaOf(user));
    }

    // ---------- keeping: the cards of one request, the older ones, the nightly sweep ----------
    String cardId() { return CardNews.ID_MARK + java.util.HexFormat.of().formatHex(new java.security.SecureRandom().generateSeed(12)); }
    String photoId() { return java.util.HexFormat.of().formatHex(new java.security.SecureRandom().generateSeed(16)); }

    void insert(UUID who, String id, String type, String age) {
        sql.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes, created_at) VALUES (?,?,?,?, clock_timestamp() - ?::interval)", id, who, type, new byte[] {1, 2, 3}, age);
    }

    @Test void drawingAgainRemovesThisPersonsCardsFromMoreThanAnHourAgoAndNothingElse() throws Exception {
        String old = cardId(), recent = cardId(), othersOld = cardId(), blogPhoto = photoId();
        insert(user, old, "image/jpeg", "2 hours");
        insert(user, recent, "image/jpeg", "5 minutes");
        insert(other, othersOld, "image/jpeg", "3 hours");
        insert(user, blogPhoto, "image/jpeg", "3 hours");   // a blog photo of the same person: its id does not start with the cards' mark
        var r = multipart(OWNER, "/publish/cards", form("retro", steps(2)));
        assertEquals(200, r.code());
        var left = sql.queryForList("SELECT id FROM app_service.publish_media WHERE user_id = ?", String.class, user);
        assertFalse(left.contains(old), "an old card of this person is gone");
        assertTrue(left.contains(recent), "a recent one stays (the person may be about to post it)");
        assertTrue(left.contains(blogPhoto), "a photo that is not a card stays");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE id = ?", Integer.class, othersOld), "somebody else's cards are not touched");
        assertEquals(1 + 1 + 4, mediaOf(user), "the recent card, the blog photo and the four new cards (cover, two steps, ending)");
    }

    @Test void theNightlySweepRemovesCardsOlderThanADayForEveryoneAndNothingElse() {
        String a = cardId(), b = cardId(), fresh = cardId(), photo = photoId();
        insert(user, a, "image/jpeg", "2 days");
        insert(other, b, "image/jpeg", "30 hours");
        insert(user, fresh, "image/jpeg", "3 hours");
        insert(user, photo, "image/jpeg", "40 days");   // a blog photo: photos stay, as they always did
        assertEquals(2, cards.sweep(1));
        var left = sql.queryForList("SELECT id FROM app_service.publish_media", String.class);
        assertTrue(left.contains(fresh) && left.contains(photo));
        assertEquals(2, left.size());
        assertEquals(0, cards.sweep(1), "a second sweep finds nothing");
    }

    @Test void aRequestThatFailsHalfWayLeavesNoCardsBehind() throws Exception {
        var failing = new CardNews(sql, api) {
            final AtomicInteger calls = new AtomicInteger();
            @Override BufferedImage decode(MultipartFile f) {
                if (calls.incrementAndGet() == 3) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo could not be read");
                return super.decode(f);
            }
        };
        var req = new MockHttpServletRequest();
        for (String l : steps(4)) req.addParameter("label", l);
        var parts = new LinkedMultiValueMap<String, MultipartFile>();
        for (int i = 0; i < 4; i++) parts.add("photo_" + i, new MockMultipartFile("photo_" + i, "p.jpg", "image/jpeg", jpeg(300, 300, COLORS[i])));
        insert(user, photoId(), "image/jpeg", "1 minutes");   // media this person had before: stays
        var e = assertThrows(ResponseStatusException.class, () -> failing.render(OWNER, "불고기", 4, req, null, parts, true, "retro", "", "", "", "", "", null));
        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, e.getStatusCode());
        assertEquals(3, failing.calls.get(), "the cover and the first step card were drawn and kept before the third picture failed");
        assertEquals(1, mediaOf(user), "and both were removed again; only what was there before is left");
    }

    // ---------- the Instagram carousel posts cards by media_id ----------
    /** Instagram with its calls out replaced; every create() is written down, create() fails at the given call (0: never) */
    InstagramPublish instagram(int failAtCreate, List<String> forms) {
        var creates = new AtomicInteger();
        var ig = new InstagramPublish(sql, api, null, "app", "secret", "cfg", "", KEY) {
            @Override String create(Link l, String form) {
                forms.add(form);
                if (creates.incrementAndGet() == failAtCreate) throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "instagram refused the media");
                return "container" + creates.get();
            }
            @Override void waitFinished(Link l, String container) { }
            @Override Map<String, Object> finish(UUID u, Link l, String container, String recordId, String provider) { return Map.of("url", "https://www.instagram.com/p/cards/"); }
        };
        sql.update("DELETE FROM app_service.publish_link WHERE provider = 'instagram'");
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'instagram', ?, '', now() + interval '30 days', 'ig1', '@cook')", user, ig.seal("token"));
        return ig;
    }

    /** n cards kept for the person by the real endpoint code, their ids in order */
    List<String> keptCards(UUID who, String owner, int n) throws Exception {
        var req = new MockHttpServletRequest();
        for (String l : steps(Math.max(1, n - 2))) req.addParameter("label", l);
        @SuppressWarnings("unchecked")
        var ids = (List<String>) new CardNews(sql, api).render(owner, "불고기", 4, req, null, new LinkedMultiValueMap<>(), true, "retro", "", "", "", "", "", null).get("media_ids");
        return ids;
    }

    @Test void theCarouselPostsTheCardsByMediaIdInOrderAndKeepsThemWhatHappens() throws Exception {
        var ids = keptCards(user, OWNER, 6);
        assertEquals(6, ids.size());
        var forms = new ArrayList<String>();
        var out = instagram(0, forms).carousel(OWNER, "맛있어요", "rec", null, ids);
        assertEquals("https://www.instagram.com/p/cards/", out.get("url"));
        // six children in the order given, then the carousel that lists them
        assertEquals(7, forms.size());
        for (int i = 0; i < 6; i++) assertEquals("is_carousel_item=true&image_url=" + InstagramPublish.enc(GooglePublish.MEDIA + ids.get(i)), forms.get(i));
        assertTrue(forms.get(6).startsWith("media_type=CAROUSEL&children="));
        assertEquals(6, mediaOf(user), "nothing was uploaded again and nothing was removed");

        // a post that Instagram refuses halfway leaves the cards for the next try (they are not this request's to remove)
        var failing = new ArrayList<String>();
        var e = assertThrows(ResponseStatusException.class, () -> instagram(3, failing).carousel(OWNER, "x", null, null, ids));
        assertEquals(HttpStatus.BAD_GATEWAY, e.getStatusCode());
        assertEquals(6, mediaOf(user));
        // one card is a single picture post
        var single = new ArrayList<String>();
        instagram(0, single).carousel(OWNER, "한 장", null, null, List.of(ids.get(0)));
        assertEquals(1, single.size());
        assertEquals("image_url=" + InstagramPublish.enc(GooglePublish.MEDIA + ids.get(0)) + "&caption=" + InstagramPublish.enc("한 장"), single.get(0));
    }

    @Test void onlyThePersonsOwnJpegCardsCanBePosted() throws Exception {
        var mine = keptCards(user, OWNER, 3);
        var forms = new ArrayList<String>();
        var ig = instagram(0, forms);
        var theirs = keptCards(other, OTHER, 3);
        String video = photoId();
        insert(user, video, "video/mp4", "1 minutes");
        for (String bad : List.of(theirs.get(0), "0".repeat(32), "not-a-card", "../etc/passwd", video)) {
            var e = assertThrows(ResponseStatusException.class, () -> ig.carousel(OWNER, "x", null, null, List.of(mine.get(0), bad)), bad);
            assertEquals(HttpStatus.NOT_FOUND, e.getStatusCode(), bad);
        }
        assertEquals(0, forms.size(), "nothing was sent to Instagram for any of these");
        // photos or card ids, not both; and neither is 422 as before
        var both = assertThrows(ResponseStatusException.class, () -> ig.carousel(OWNER, "x", null, List.of(new MockMultipartFile("image", "a.jpg", "image/jpeg", jpeg(16, 16, COLORS[0]))), mine));
        assertEquals(HttpStatus.UNPROCESSABLE_CONTENT, both.getStatusCode());
        var none = assertThrows(ResponseStatusException.class, () -> ig.carousel(OWNER, "x", null, null, null));
        assertEquals(HttpStatus.UNPROCESSABLE_CONTENT, none.getStatusCode());
        var blank = assertThrows(ResponseStatusException.class, () -> ig.carousel(OWNER, "x", null, List.of(), List.of(" ", "")));
        assertEquals(HttpStatus.UNPROCESSABLE_CONTENT, blank.getStatusCode());
        // an expired link is answered 428 before any card is looked up or sent
        sql.update("UPDATE app_service.publish_link SET expires_at = now() - interval '1 day' WHERE user_id = ? AND provider = 'instagram'", user);
        var expired = assertThrows(ResponseStatusException.class, () -> ig.carousel(OWNER, "x", null, null, mine));
        assertEquals(HttpStatus.PRECONDITION_REQUIRED, expired.getStatusCode());
        assertEquals(0, forms.size());
    }

    @Test void moreThanTenCardIdsPostTheFirstTenLikeTheTenPhotoLimit() throws Exception {
        var ids = new ArrayList<String>();
        for (int i = 0; i < 11; i++) { String id = cardId(); insert(user, id, "image/jpeg", "1 minutes"); ids.add(id); }
        var forms = new ArrayList<String>();
        instagram(0, forms).carousel(OWNER, "x", null, null, ids);
        assertEquals(10 + 1, forms.size(), "ten items and the carousel");
    }

    @Test void theCarouselEndpointTakesMediaIdFieldsOverHttp() throws Exception {
        // Instagram is not set up in this test app, so the answer is 503: not 400 for a missing `image` part, which is what the old signature gave
        var parts = new ArrayList<Object[]>(List.of(field("caption", "맛있어요"), field("record_id", "r1"), field("media_id", cardId()), field("media_id", cardId())));
        assertEquals(503, multipart(OWNER, "/publish/instagram/carousel", parts).code());
        assertEquals(503, multipart(OWNER, "/publish/instagram/carousel", new ArrayList<>(List.of(field("caption", "x"), file("image", jpeg(16, 16, COLORS[0]))))).code(), "the photo way is unchanged");
    }
}
