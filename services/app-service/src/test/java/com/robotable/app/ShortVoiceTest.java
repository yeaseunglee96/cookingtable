package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import com.sun.net.httpserver.HttpServer;

/** S15P31E109-534: the spoken lines come from a (fake here) text-to-speech service, are cached, and never break the short. */
class ShortVoiceTest {
    HttpServer server;
    final List<String> bodies = new CopyOnWriteArrayList<>(), keys = new CopyOnWriteArrayList<>(), paths = new CopyOnWriteArrayList<>();
    final AtomicInteger calls = new AtomicInteger();
    volatile int failFirst = 0;       // the first N calls answer 500 (or 429 when failCode says so)
    volatile int failCode = 500;
    volatile String failText = null;  // a request whose body contains this text always fails with 400
    volatile String failBody = null;  // what a failing call answers (default: a bare "nope")

    String start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", ex -> {
            String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            bodies.add(body); keys.add(String.valueOf(ex.getRequestHeaders().getFirst("X-Goog-Api-Key"))); paths.add(ex.getRequestURI().getPath());
            int n = calls.incrementAndGet();
            int code = 200;
            byte[] out;
            if (n <= failFirst) { code = failCode; out = (failBody != null ? failBody : "{\"error\":{\"message\":\"nope\"}}").getBytes(); }
            else if (failText != null && body.contains(failText)) { code = 400; out = "{}".getBytes(); }
            else out = ("{\"audioContent\":\"" + Base64.getEncoder().encodeToString(ShortVoice.tone(0.8, 440, 300)) + "\"}").getBytes();
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(code, out.length);
            ex.getResponseBody().write(out); ex.close();
        });
        server.start();
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    @AfterEach void stop() { if (server != null) server.stop(0); }

    static List<String> script() { return List.of("불고기, 4분 컷! 이게 진짜 된다고?", "치익! 양파 볶기!", "완성! 비주얼 실화냐"); }

    @Test void theLeadingQuietIsTrimmedAndTheEdgesAreSoftened() {
        var take = ShortVoice.trim(3, ShortVoice.tone(0.8, 440, 300));
        assertNotNull(take);
        assertEquals(3, take.slot());
        // 0.8 s of tone, 40 ms of the quiet kept in front and no tail left: 0.84 s
        assertEquals(0.84, take.seconds(), 0.02);
        ByteBuffer b = ByteBuffer.wrap(take.wav()).order(ByteOrder.LITTLE_ENDIAN);
        assertEquals(0x46464952, b.getInt(0));
        assertEquals(24000, b.getInt(24));
        assertEquals(0, b.getShort(44), "starts from silence (no click)");
        assertNull(ShortVoice.trim(0, ShortVoice.tone(0.0, 440, 500)), "a silent answer is no take");
        assertNull(ShortVoice.trim(0, "not a wav".getBytes()));
    }

    @Test void theRequestCarriesTheKeyTheVoiceAndTheStyleSpeed() throws Exception {
        String base = start();
        var v = new ShortVoice(null, "test-key-123", 20000, 4000, base);
        var nar = v.narrate(UUID.randomUUID(), "speed", "aoede", script());
        assertEquals("ok", nar.status());
        assertEquals("Aoede", nar.voice(), "the name is matched without caring about the case");
        assertEquals(3, nar.takes().size());
        assertEquals(List.of(0, 1, 2), nar.takes().stream().map(ShortVoice.Take::slot).toList());
        assertEquals(3, bodies.size());
        for (String path : paths) assertEquals("/v1/text:synthesize", path);
        for (String k : keys) assertEquals("test-key-123", k);
        assertTrue(bodies.get(0).contains("\"name\":\"ko-KR-Chirp3-HD-Aoede\""), bodies.get(0));
        assertTrue(bodies.get(0).contains("\"languageCode\":\"ko-KR\"") && bodies.get(0).contains("\"audioEncoding\":\"LINEAR16\""), bodies.get(0));
        assertTrue(bodies.stream().allMatch(b -> b.contains("\"speakingRate\":1.0")), "a 예능 reads at an ordinary pace too (-962: every style 1.0; it was 1.2)");
        assertFalse(bodies.stream().anyMatch(b -> b.contains("test-key-123")), "the key goes in the header only");
    }

    @Test void aStepNumberIsFollowedByAShortPause() {
        assertEquals(java.util.Map.of("markup", "3단계 [pause short] 양파 볶기!"), ShortVoice.input("3단계, 양파 볶기!"));
        assertEquals(java.util.Map.of("text", "오늘은 파스타, 8단계로 만들어요!"), ShortVoice.input("오늘은 파스타, 8단계로 만들어요!"));
        assertEquals(java.util.Map.of("text", "1단계, [이상한] 이름"), ShortVoice.input("1단계, [이상한] 이름"), "brackets in a name: plain text, no markup to break");
        assertEquals(java.util.Map.of("markup", "완성! [pause short] 파스타 맛있게 드세요!"), ShortVoice.input("완성! 파스타 맛있게 드세요!"));
        assertEquals(java.util.Map.of("text", "파스타 맛있게 드세요!"), ShortVoice.input("파스타 맛있게 드세요!"), "one sentence: plain text");
    }

    @Test void everyStyleHasItsOwnPaceAndAListedDefaultVoice() {
        assertEquals(1.0, ShortVoice.rate("speed"), 1e-9);   // -962: every style at 1.0 (was 1.2, and long lines were sped up by up to 1.25x more)
        assertEquals(1.0, ShortVoice.rate("meme"), 1e-9);   // -950: the sticker voice reads each step by name at an ordinary pace
        assertEquals(1.0, ShortVoice.rate("vlog"), 1e-9);
        assertEquals(1.0, ShortVoice.rate("story"), 1e-9);
        assertEquals(1.0, ShortVoice.rate("info"), 1e-9);
        assertEquals(1.0, ShortVoice.rate("diet"), 1e-9);
        // -962: no look pushes its voice faster than 1.1x, and an unknown look reads at an ordinary pace; what does not fit a slot makes the slot longer
        for (String look : List.of("speed", "vlog", "info", "meme", "diet", "story", "unknown")) assertTrue(ShortVoice.rate(look) <= 1.1, look);
        assertEquals(1.0, ShortVoice.rate("unknown"), 1e-9);
        assertEquals(30, ShortVoice.VOICES.size());
        for (String look : List.of("speed", "vlog", "info", "meme", "diet", "story")) assertTrue(ShortVoice.VOICES.containsKey(ShortVoice.defaultVoice(look)), look);
        assertEquals("Puck", ShortVoice.resolve("PUCK", "speed"));
        assertEquals("Zephyr", ShortVoice.resolve("not-a-voice", "speed"), "an unknown name falls back to the style's voice");
        assertEquals("Puck", ShortVoice.resolve("", "meme"));
        assertEquals("Puck", ShortVoice.resolve(null, "meme"));
    }

    @Test void theSameLinesAreRememberedAndCostNothingTheSecondTime() throws Exception {
        String base = start();
        var v = new ShortVoice(null, "k", 20000, 4000, base);
        assertEquals("ok", v.narrate(UUID.randomUUID(), "vlog", "Achernar", script()).status());
        assertEquals(3, calls.get());
        var again = v.narrate(UUID.randomUUID(), "vlog", "Achernar", script());
        assertEquals("ok", again.status());
        assertEquals(3, again.takes().size());
        assertEquals(3, calls.get(), "no new call for the same voice, speed and words");
        v.narrate(UUID.randomUUID(), "vlog", "Achird", script());
        assertEquals(6, calls.get(), "another voice is another request");
    }

    /**
     * S15P31E109-558: a cache (a small LRU shared by every request) can drop a line between "is it there?" and "give it to me".
     * This one drops each line after it was looked up twice, which is what another request's inserts can do at any moment. Asking
     * with containsKey and then get used to lose the line (no take, a failed count); now each line is read once and kept in a local.
     */
    static class VanishingCache extends java.util.HashMap<String, ShortVoice.Take> {
        final java.util.Map<Object, Integer> lookups = new java.util.HashMap<>();
        private ShortVoice.Take look(Object key) {
            int n = lookups.merge(key, 1, Integer::sum);
            if (n > 2) { super.remove(key); return null; }
            return super.get(key);
        }
        @Override public boolean containsKey(Object key) { return look(key) != null; }
        @Override public ShortVoice.Take get(Object key) { return look(key); }
    }

    @Test void aLineThatTheCacheDropsInTheMeantimeIsStillSpoken() throws Exception {
        String base = start();
        var v = new ShortVoice(null, "k", 20000, 4000, base);
        assertEquals("ok", v.narrate(UUID.randomUUID(), "vlog", "Achernar", script()).status());   // fills the cache with the three lines
        assertEquals(3, calls.get());
        var vanishing = new VanishingCache();
        vanishing.putAll(v.cache);
        assertEquals(3, vanishing.size());
        v.cache = vanishing;
        var again = v.narrate(UUID.randomUUID(), "vlog", "Achernar", script());
        assertEquals("ok", again.status(), "every line was found when it was first looked for");
        assertEquals(List.of(0, 1, 2), again.takes().stream().map(ShortVoice.Take::slot).toList());
        assertEquals(3, calls.get(), "and nothing was asked of the service again");
    }

    @Test void noKeyOrNoBudgetMeansASilentShort() throws Exception {
        String base = start();
        assertEquals("off", new ShortVoice(null, "", 20000, 4000, base).narrate(UUID.randomUUID(), "speed", "", script()).status());
        assertEquals("off", new ShortVoice(null, "k", 0, 4000, base).narrate(UUID.randomUUID(), "speed", "", script()).status(), "a daily limit of 0 turns it off");
        assertEquals("off", new ShortVoice(null, "k", 20000, 4000, base).narrate(UUID.randomUUID(), "speed", "", List.of("", " ", "")).status(), "nothing to say");
        assertEquals(0, calls.get());
    }

    @Test void aShakyServiceNeverBreaksTheShort() throws Exception {
        String base = start();
        var v = new ShortVoice(null, "k", 20000, 4000, base);
        failFirst = 1; failCode = 429;
        var nar = v.narrate(UUID.randomUUID(), "info", "Kore", List.of("한 줄"));
        assertEquals("ok", nar.status(), "one retry after a 429");
        assertEquals(2, calls.get());

        calls.set(0); failFirst = 100; failCode = 500;
        var bad = new ShortVoice(null, "k", 20000, 4000, base).narrate(UUID.randomUUID(), "info", "Kore", List.of("다른 한 줄", "또 다른 줄"));
        assertEquals("error", bad.status());
        assertTrue(bad.takes().isEmpty());

        failFirst = 0; calls.set(0); failText = "망가진";
        var some = new ShortVoice(null, "k", 20000, 4000, base).narrate(UUID.randomUUID(), "diet", "Despina", List.of("멀쩡한 줄", "망가진 줄", "마지막 줄"));
        assertEquals("partial", some.status());
        assertEquals(List.of(0, 2), some.takes().stream().map(ShortVoice.Take::slot).toList(), "the lines that worked still play");
    }

    /**
     * S15P31E109-769: a short without its voice used to leave no trace. The reason Google gave (billing off, quota, key, server) is kept on the
     * narration and noted once for the admin; a line Google just cannot say is not the service's fault and is not noted.
     */
    @Test void whyTheVoiceFailedIsKeptForTheAdminButABadLineIsNot() throws Exception {
        String base = start();
        var seen = new java.util.ArrayList<ProviderIssue.Issue>();
        var recorder = new ErrorReports(null) { @Override void fromProvider(ProviderIssue.Issue issue, String feature, String where) { seen.add(issue); assertEquals("short", feature); } };
        failFirst = 100; failCode = 403;
        failBody = "{\"error\":{\"code\":403,\"message\":\"This API method requires billing to be enabled.\",\"status\":\"PERMISSION_DENIED\"}}";
        var v = new ShortVoice(null, "k", 20000, 4000, base);
        v.reports(recorder);
        var billing = v.narrate(UUID.randomUUID(), "info", "Kore", List.of("한 줄", "또 한 줄", "마지막 줄"));
        assertEquals("error", billing.status());
        assertEquals("billing", billing.why());
        assertEquals(1, seen.size(), "three lines failed for one reason: one note, not three");
        assertEquals("provider:google_tts:billing", seen.get(0).stage());
        assertEquals("목소리를 만들지 못해 소리 없이 만들었어요", ShortVoice.notice(billing.status()));

        failCode = 429; failBody = "{\"error\":{\"status\":\"RESOURCE_EXHAUSTED\"}}"; seen.clear();
        assertEquals("quota", v.narrate(UUID.randomUUID(), "info", "Kore", List.of("다른 줄")).why(), "after its one retry");
        failCode = 503; failBody = null; seen.clear();
        assertEquals("unavailable", v.narrate(UUID.randomUUID(), "info", "Kore", List.of("또 다른 줄")).why());
        assertEquals(List.of("provider:google_tts:unavailable"), seen.stream().map(ProviderIssue.Issue::stage).toList());

        // a line Google refuses with a plain 400 is that line's problem
        failCode = 400; failBody = "{\"error\":{\"code\":400,\"message\":\"Invalid text\",\"status\":\"INVALID_ARGUMENT\"}}"; seen.clear();
        var plain = v.narrate(UUID.randomUUID(), "info", "Kore", List.of("이 줄은 못 읽어요"));
        assertEquals("error", plain.status());
        assertEquals("", plain.why());
        assertTrue(seen.isEmpty());

        // everything fine: nothing noted, no reason
        failFirst = 0; failBody = null; failText = null; seen.clear();
        var fine = v.narrate(UUID.randomUUID(), "info", "Kore", List.of("멀쩡한 줄"));
        assertEquals("ok", fine.status());
        assertEquals("", fine.why());
        assertTrue(seen.isEmpty());
    }

    @Test void aDeadServerAnswersWithAStatusNotAnException() {
        var v = new ShortVoice(null, "k", 20000, 4000, "http://127.0.0.1:1");   // nothing listens there
        var nar = v.narrate(UUID.randomUUID(), "speed", "", List.of("안녕"));
        assertEquals("error", nar.status());
    }

    @Test void longTextIsCutAndLinesKeepTheirSlots() throws Exception {
        String base = start();
        var v = new ShortVoice(null, "k", 20000, 4000, base);
        String huge = "가".repeat(500);
        var lines = new ArrayList<String>(List.of("", huge, ""));
        var nar = v.narrate(UUID.randomUUID(), "story", "", lines);
        assertEquals("ok", nar.status());
        assertEquals(List.of(1), nar.takes().stream().map(ShortVoice.Take::slot).toList());
        assertTrue(bodies.get(0).length() < 600, "at most " + ShortVoice.MAX_TEXT + " characters go out");
    }

    /** the app's own voice list (apps/cooking_app/src/lib/shortvoice.ts) and this server must agree: a name the server does not know
     *  would silently fall back to the style's voice, so the voice the person picked would never be heard */
    @Test void theAppsVoiceListMatchesTheServer() throws Exception {
        java.nio.file.Path ts = java.nio.file.Path.of("..", "..", "apps", "cooking_app", "src", "lib", "shortvoice.ts");
        org.junit.jupiter.api.Assumptions.assumeTrue(java.nio.file.Files.exists(ts), "the app is not in this checkout");
        String src = java.nio.file.Files.readString(ts);
        var entry = java.util.regex.Pattern.compile("v\\(\"(\\w+)\",\\s*\"[^\"]*\",\\s*\"(여|남)\"").matcher(src);
        int seen = 0;
        while (entry.find()) {
            seen++;
            String id = entry.group(1);
            assertTrue(ShortVoice.VOICES.containsKey(id), "the server does not know the voice " + id);
            assertEquals(entry.group(2).equals("여") ? 'F' : 'M', ShortVoice.VOICES.get(id).charValue(), "gender of " + id);
        }
        assertTrue(seen >= 20, "the app describes " + seen + " voices");
        int at = src.indexOf("DEFAULT_VOICE");
        var defaults = java.util.regex.Pattern.compile("(\\w+): \"(\\w+)\"").matcher(src.substring(src.indexOf("{", at), src.indexOf("}", at)));
        int styles = 0;
        while (defaults.find()) { styles++; assertEquals(defaults.group(2), ShortVoice.defaultVoice(defaults.group(1)), "default voice of " + defaults.group(1)); }
        assertEquals(6, styles);
    }
}
