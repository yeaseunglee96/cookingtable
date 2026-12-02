package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.imageio.ImageIO;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * QA 시험 (S15P31E109-537): 숏폼(쇼츠) 만들기를 실제 HTTP·실제 ffmpeg 로 여러 입력에 돌려 보고 결과표를 쓴다.
 * 평소 테스트에는 끼지 않는다(ffmpeg 를 수십 번 돌려 몇 분 걸림). 돌릴 때:
 *   ./mvnw.cmd test -Dtest=QaShortGenerationTest -Dqa=true
 * 결과표는 target/qa-short-report.md 에 남는다. 유료 호출은 없다(음성은 가짜 TTS 서버가 답한다).
 * 판정: 기대한 응답 코드와 같으면 통과. 500 은 기대값이 될 수 없다(서버가 처리하지 못한 예외라는 뜻).
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class QaShortGenerationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    com.sun.net.httpserver.HttpServer fakeTts;
    final AtomicBoolean ttsBroken = new AtomicBoolean();
    final List<String[]> rows = new ArrayList<>();
    record Reply(int code, JsonNode body, long ms) {}

    @BeforeAll void start() throws Exception {
        Assumptions.assumeTrue(Boolean.getBoolean("qa"), "QA run only: -Dqa=true");
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed");
        fakeTts = com.sun.net.httpserver.HttpServer.create(new java.net.InetSocketAddress("127.0.0.1", 0), 0);
        fakeTts.createContext("/", ex -> {
            ex.getRequestBody().readAllBytes();
            if (ttsBroken.get()) { ex.sendResponseHeaders(500, -1); ex.close(); return; }
            byte[] out = ("{\"audioContent\":\"" + java.util.Base64.getEncoder().encodeToString(ShortVoice.tone(0.8, 440, 300)) + "\"}").getBytes();
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(200, out.length);
            ex.getResponseBody().write(out); ex.close();
        });
        fakeTts.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE app_service_qa");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/app_service_qa",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header",
            "--GOOGLE_TTS_API_KEY=qa-key", "--GOOGLE_TTS_URL=http://127.0.0.1:" + fakeTts.getAddress().getPort(), "--TTS_CHARS_PER_DAY=1000000", "--TTS_CHARS_PER_USER_DAY=1000000");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        assertEquals(201, json("qa", "POST", "/users", "{\"nickname\":\"큐에이\"}").code());
    }

    @AfterAll void stop() throws Exception {
        if (!rows.isEmpty()) {
            var sb = new StringBuilder("| 번호 | 시험 | 기대 | 실제 | 판정 | 걸린 시간(ms) | 비고 |\n|---|---|---|---|---|---|---|\n");
            for (String[] r : rows) sb.append("| ").append(String.join(" | ", r)).append(" |\n");
            Files.createDirectories(Path.of("target"));
            Files.writeString(Path.of("target", "qa-short-report.md"), sb.toString(), StandardCharsets.UTF_8);
        }
        if (app != null) app.close();
        if (pg != null) pg.close();
        if (fakeTts != null) fakeTts.stop(0);
    }

    // ---------- 요청 도우미 ----------
    Reply json(String owner, String method, String path, String body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8));
        if (owner != null) b.header("X-Owner-Id", owner);
        long t0 = System.nanoTime();
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), tree(r), (System.nanoTime() - t0) / 1_000_000);
    }
    JsonNode tree(HttpResponse<byte[]> r) {
        try { return r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null; }
        catch (Exception e) { return null; }
    }
    Reply multipart(String owner, List<Object[]> parts) throws Exception {
        String boundary = "----qashort" + UUID.randomUUID();
        var out = new ByteArrayOutputStream();
        for (Object[] p : parts) {
            out.write(("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + p[0] + "\"" + (p[1] == null ? "" : "; filename=\"" + p[1] + "\"") + "\r\n"
                + (p[2] == null ? "" : "Content-Type: " + p[2] + "\r\n") + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.write((byte[]) p[3]);
            out.write("\r\n".getBytes());
        }
        out.write(("--" + boundary + "--\r\n").getBytes());
        var b = HttpRequest.newBuilder(URI.create(base + "/publish/short")).header("Content-Type", "multipart/form-data; boundary=" + boundary)
            .POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray()));
        if (owner != null) b.header("X-Owner-Id", owner);
        long t0 = System.nanoTime();
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), tree(r), (System.nanoTime() - t0) / 1_000_000);
    }
    static Object[] field(String name, String value) { return new Object[] {name, null, null, value.getBytes(StandardCharsets.UTF_8)}; }
    static Object[] file(String name, String filename, String type, byte[] bytes) { return new Object[] {name, filename, type, bytes}; }
    static Object[] jpg(String name, byte[] bytes) { return file(name, "f.jpg", "image/jpeg", bytes); }

    // ---------- 그림 만들기 ----------
    static BufferedImage draw(int w, int h, int x, int type) {
        var im = new BufferedImage(w, h, type);
        var g = im.createGraphics();
        g.setColor(new Color(60, 40, 30)); g.fillRect(0, 0, w, h);
        g.setColor(new Color(240, 200, 80)); g.fillOval(Math.floorMod(x, Math.max(1, w)), h / 3, Math.max(1, w / 4), Math.max(1, w / 4));
        g.dispose();
        return im;
    }
    static byte[] jpeg(int w, int h, int x) throws Exception { return ShortRenderTest.jpeg(draw(w, h, x, BufferedImage.TYPE_INT_RGB)); }
    static byte[] png(int w, int h, int x, boolean alpha) throws Exception {
        var bo = new ByteArrayOutputStream();
        ImageIO.write(draw(w, h, x, alpha ? BufferedImage.TYPE_INT_ARGB : BufferedImage.TYPE_INT_RGB), "png", bo);
        return bo.toByteArray();
    }
    /** a real JPEG followed by filler bytes: still a JPEG to every reader, but as heavy as asked */
    static byte[] heavy(byte[] jpeg, int bytes) {
        byte[] out = new byte[bytes];
        System.arraycopy(jpeg, 0, out, 0, jpeg.length);
        return out;
    }

    List<Object[]> plan(String dish, String style, List<String> labels) {
        var p = new ArrayList<Object[]>(List.of(field("dish", dish), field("minutes", "5"), field("style", style)));
        for (String l : labels) p.add(field("label", l));
        return p;
    }
    /** steps x frames moving clips of the given size */
    List<Object[]> moving(String style, int steps, int frames, int w, int h) throws Exception {
        var labels = new ArrayList<String>();
        for (int i = 0; i < steps; i++) labels.add("단계 " + (i + 1) + " 볶기");
        var p = plan("김치볶음밥", style, labels);
        for (int s = 0; s < steps; s++) for (int i = 0; i < frames; i++) p.add(jpg("frame_" + s, jpeg(w, h, 10 + i * 12)));
        return p;
    }

    int no = 0;
    void row(String name, String want, Reply r, String note) {
        boolean ok = List.of(want.split("/")).contains(String.valueOf(r.code()));
        rows.add(new String[] {"S" + String.format("%02d", ++no), name, want, String.valueOf(r.code()), ok ? "통과" : "실패", String.valueOf(r.ms()), note});
    }
    String note(Reply r) {
        if (r.body() == null) return "";
        if (r.code() == 200 && r.body().has("seconds")) return r.body().get("seconds").asDouble() + "초, " + r.body().get("bytes").asLong() / 1024 + "KB, 음성 " + r.body().get("voice_status").asText();
        return r.body().has("error") ? r.body().get("error").asText() : "";
    }
    void run(String name, String want, List<Object[]> parts) throws Exception { Reply r = multipart("qa", parts); row(name, want, r, note(r)); }

    @Test void shortsAcrossInputs() throws Exception {
        // --- 정상 입력 ---
        run("정상: 4단계, 단계마다 장면 6장(720x1280), 레트로 예능 스타일", "200", moving("retro", 4, 6, 720, 1280));
        for (String style : List.of("magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide")) run("정상: 스타일 " + style + ", 2단계 x 6장", "200", moving(style, 2, 6, 360, 640));
        for (String style : List.of("vlog", "info", "meme", "diet", "story")) run("정상: 옛 앱의 스타일 이름 " + style + "(새 디자인으로 바뀜), 2단계 x 6장", "200", moving(style, 2, 6, 360, 640));
        run("모르는 스타일 이름(기본 스타일로 대체)", "200", moving("nonsense", 2, 3, 360, 640));
        // --- 짧은 영상 / 단계가 적은 영상 ---
        var one = plan("계란후라이", "speed", List.of("달걀 굽기")); one.add(jpg("image", jpeg(360, 640, 30)));
        run("단계 1개, 사진 1장(가장 작은 입력)", "200", one);
        run("단계 1개, 장면 2장", "200", moving("speed", 1, 2, 360, 640));
        // --- 긴 영상 ---
        run("단계 10개 x 장면 24장 = 240장(허용 최대)", "200", moving("speed", 10, 24, 360, 640));
        run("단계 11개(허용 초과)", "422", moving("speed", 11, 1, 180, 320));
        var over = moving("speed", 1, 25, 180, 320);
        run("한 단계에 장면 25장(허용 초과)", "422", over);
        // --- 글자 입력 ---
        var blank = plan("김치볶음밥", "speed", List.of(" ", "밥 볶기")); blank.add(jpg("frame_0", jpeg(360, 640, 5))); blank.add(jpg("frame_1", jpeg(360, 640, 5)));
        run("단계 이름이 빈칸(기본 이름으로 대체)", "200", blank);
        var longLabel = plan("김치볶음밥", "meme", List.of("아주 ".repeat(60) + "긴 단계 이름 🍳🔥", "밥 볶기")); longLabel.add(jpg("frame_0", jpeg(360, 640, 5))); longLabel.add(jpg("frame_1", jpeg(360, 640, 5)));
        run("단계 이름 190자 + 이모지", "200/422", longLabel);
        var symbols = plan("김치<b>볶음</b>밥 & \"따옴표\"", "info", List.of("%d %s {0} \\n ';--", "밥 볶기")); symbols.add(jpg("frame_0", jpeg(360, 640, 5))); symbols.add(jpg("frame_1", jpeg(360, 640, 5)));
        run("요리·단계 이름에 특수문자(<, &, %, 따옴표)", "200", symbols);
        var longDish = plan("가".repeat(41), "speed", List.of("볶기")); longDish.add(jpg("frame_0", jpeg(360, 640, 5)));
        run("요리 이름 41자(허용 초과)", "422", longDish);
        var noDish = plan(" ", "speed", List.of("볶기")); noDish.add(jpg("frame_0", jpeg(360, 640, 5)));
        run("요리 이름이 빈칸", "422", noDish);
        var badMin = moving("speed", 1, 2, 360, 640); badMin.removeIf(p -> p[0].equals("minutes")); badMin.add(field("minutes", "abc"));
        run("조리 시간이 숫자가 아님", "400", badMin);
        var negMin = moving("speed", 1, 2, 360, 640); negMin.removeIf(p -> p[0].equals("minutes")); negMin.add(field("minutes", "-5"));
        run("조리 시간이 음수(1분으로 대체)", "200", negMin);
        var atOdd = moving("info", 2, 2, 360, 640); atOdd.add(field("at", "10"));
        run("단계 시각(at)이 단계 수보다 적음", "200/422", atOdd);
        // --- 그림 종류·크기 ---
        var pngs = plan("김치볶음밥", "speed", List.of("볶기")); for (int i = 0; i < 4; i++) pngs.add(file("frame_0", "f.png", "image/png", png(360, 640, i * 20, false)));
        run("PNG 장면", "200", pngs);
        var alpha = plan("김치볶음밥", "speed", List.of("볶기")); for (int i = 0; i < 3; i++) alpha.add(file("frame_0", "f.png", "image/png", png(360, 640, i * 20, true)));
        run("투명 배경 PNG 장면", "200", alpha);
        run("홀수 크기 장면(361x641)", "200", moving("speed", 2, 3, 361, 641));
        run("아주 작은 장면(2x2)", "200/422", moving("speed", 1, 2, 2, 2));
        run("가로로 긴 큰 사진(4000x3000)", "200", moving("vlog", 1, 1, 4000, 3000));
        var gray = plan("김치볶음밥", "speed", List.of("볶기")); gray.add(jpg("frame_0", ShortRenderTest.jpeg(draw(360, 640, 5, BufferedImage.TYPE_BYTE_GRAY))));
        run("흑백 JPEG", "200", gray);
        var mixKinds = plan("김치볶음밥", "speed", List.of("볶기")); mixKinds.add(jpg("frame_0", jpeg(360, 640, 5))); mixKinds.add(file("frame_0", "f.png", "image/png", png(360, 640, 5, false)));
        run("한 단계에 JPEG 과 PNG 가 섞임", "422", mixKinds);
        // --- 잘못된 파일 ---
        byte[] whole = jpeg(720, 1280, 5);
        var cut = plan("김치볶음밥", "speed", List.of("볶기")); cut.add(jpg("frame_0", java.util.Arrays.copyOf(whole, whole.length / 3)));
        run("중간에 잘린 JPEG(앞 1/3 만)", "200/415/422", cut);
        var headerOnly = plan("김치볶음밥", "speed", List.of("볶기")); headerOnly.add(jpg("frame_0", new byte[] {(byte) 0xFF, (byte) 0xD8, (byte) 0xFF, (byte) 0xE0, 0, 0, 0, 0}));
        run("JPEG 머리 4바이트만 있는 파일", "415/422", headerOnly);
        var text = plan("김치볶음밥", "speed", List.of("볶기")); text.add(jpg("frame_0", "<html>사진 아님</html>".getBytes(StandardCharsets.UTF_8)));
        run("사진이 아닌 파일(HTML)", "415", text);
        var empty = plan("김치볶음밥", "speed", List.of("볶기")); empty.add(jpg("frame_0", new byte[0]));
        run("0바이트 파일", "415/422", empty);
        var gif = plan("김치볶음밥", "speed", List.of("볶기")); gif.add(file("frame_0", "f.gif", "image/gif", "GIF89a........".getBytes()));
        run("GIF(숏폼은 JPEG·PNG 만)", "415", gif);
        var big = plan("김치볶음밥", "speed", List.of("볶기")); big.add(jpg("frame_0", heavy(whole, 6 << 20)));
        run("사진 한 장이 6MB(허용 5MB)", "415", big);
        var total = plan("김치볶음밥", "speed", List.of("볶기")); byte[] h49 = heavy(jpeg(360, 640, 5), 4_900_000); for (int i = 0; i < 13; i++) total.add(jpg("frame_0", h49));
        run("장면 합계 63MB(허용 60MB)", "413", total);
        var noPics = plan("김치볶음밥", "speed", List.of("볶기", "담기"));
        run("사진·장면이 하나도 없음", "422", noPics);
        // --- 로그인 ---
        Reply anon = multipart(null, moving("speed", 1, 2, 360, 640)); row("로그인 정보 없음", "401", anon, "");
        Reply stranger = multipart("never-joined", moving("speed", 1, 2, 360, 640)); row("가입하지 않은 사용자", "401", stranger, "");
        // --- 음성 ---
        var talk = moving("speed", 2, 4, 360, 640); talk.add(field("voice", "on"));
        Reply v = multipart("qa", talk); row("음성 켬(가짜 음성 서버가 정상 응답)", "200", v, note(v));
        ttsBroken.set(true);
        var talk2 = moving("vlog", 2, 4, 360, 640); talk2.add(field("voice", "on"));
        Reply vb = multipart("qa", talk2); row("음성 켬, 음성 서버가 500 으로 실패(무음으로 만들어져야 함)", "200", vb, note(vb));
        ttsBroken.set(false);
        var badVoice = moving("speed", 1, 2, 360, 640); badVoice.add(field("voice", "없는목소리"));
        Reply bv = multipart("qa", badVoice); row("없는 목소리 이름", "200/422", bv, note(bv));
    }

    @Test void madeShortCanBeDownloadedAndPlays() throws Exception {
        Reply r = multipart("qa", moving("speed", 3, 6, 720, 1280));
        row("만든 숏폼 응답", "200", r, note(r));
        Assumptions.assumeTrue(r.code() == 200);
        long t0 = System.nanoTime();
        var got = client.send(HttpRequest.newBuilder(URI.create(base.replace("/api/app/v1", "") + URI.create(r.body().get("url").asText()).getPath())).header("X-Owner-Id", "qa").build(), HttpResponse.BodyHandlers.ofByteArray());
        Path f = Files.createTempFile("qa-short", ".mp4");
        Files.write(f, got.body());
        String probe = "";
        try {
            var p = new ProcessBuilder("ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height", "-of", "csv=p=0", f.toString()).redirectErrorStream(true).start();
            probe = new String(p.getInputStream().readAllBytes()).strip().replace("\r", "").replace("\n", " / ");
            p.waitFor();
        } catch (Exception e) { probe = "ffprobe 없음: " + e.getClass().getSimpleName(); }
        Files.deleteIfExists(f);
        row("만든 숏폼 내려받기와 ffprobe 확인(응답 길이 " + r.body().get("seconds").asDouble() + "초)", "200",
            new Reply(got.statusCode(), null, (System.nanoTime() - t0) / 1_000_000), got.headers().firstValue("content-type").orElse("") + ", " + got.body().length / 1024 + "KB, " + probe);
    }

    @Test void manyShortsAtOnce() throws Exception {
        // 서버는 ffmpeg 를 한 번에 2개까지만 돌린다(나머지는 60초까지 기다림). 6개를 동시에 보내 전부 만들어지는지 본다.
        var pool = Executors.newFixedThreadPool(6);
        try {
            List<Future<Reply>> jobs = new ArrayList<>();
            for (int i = 0; i < 6; i++) { var parts = moving("speed", 3, 6, 360, 640); jobs.add(pool.submit((Callable<Reply>) () -> multipart("qa", parts))); }
            int ok = 0; long worst = 0; var codes = new ArrayList<Integer>();
            for (var j : jobs) { Reply r = j.get(); codes.add(r.code()); if (r.code() == 200) ok++; worst = Math.max(worst, r.ms()); }
            row("동시에 6건 요청", "200", new Reply(ok == 6 ? 200 : codes.stream().filter(c -> c != 200).findFirst().orElse(0), null, worst), "성공 " + ok + "/6, 응답 코드 " + codes + ", 가장 오래 걸린 요청 기준 시간");
            // 같은 요청을 바로 이어서 5번
            int ok2 = 0; long sum = 0;
            var same = moving("info", 2, 4, 360, 640);
            for (int i = 0; i < 5; i++) { Reply r = multipart("qa", same); if (r.code() == 200) ok2++; sum += r.ms(); }
            row("같은 요청을 연속 5번", "200", new Reply(ok2 == 5 ? 200 : 0, null, sum / 5), "성공 " + ok2 + "/5, 시간은 한 건 평균");
        } finally { pool.shutdownNow(); }
    }

    @Test void shortCardsForTheBrowser() throws Exception {
        String labels10 = "[" + "\"볶기\",".repeat(9) + "\"담기\"]";
        Reply a = json("qa", "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"minutes\":4,\"labels\":[\"양파 볶기\",\"고기 넣기\"],\"style\":\"diet\"}");
        row("웹용 카드: 정상 2단계", "200", a, a.body() != null && a.body().has("cards") ? "카드 " + a.body().get("cards").size() + "장" : "");
        Reply b = json("qa", "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":" + labels10 + "}");
        row("웹용 카드: 10단계", "200", b, b.body() != null && b.body().has("cards") ? "카드 " + b.body().get("cards").size() + "장" : "");
        row("웹용 카드: 단계 없음", "422", json("qa", "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":[]}"), "");
        row("웹용 카드: 빈 본문 {}", "422", json("qa", "POST", "/publish/short/cards", "{}"), "");
        row("웹용 카드: 깨진 JSON", "400", json("qa", "POST", "/publish/short/cards", "{\"dish\":"), "");
        row("웹용 카드: 단계 이름에 null(빈 이름으로 처리)", "200", json("qa", "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":[null,\"볶기\"]}"), "");
        row("웹용 카드: 단계 시각(at)에 글자", "400", json("qa", "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":[\"볶기\"],\"at\":[\"x\"]}"), "");
        row("웹용 카드: 로그인 정보 없음", "401", json(null, "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":[\"볶기\"]}"), "");
    }
}
