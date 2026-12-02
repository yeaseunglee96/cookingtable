package com.robotable.app;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import jakarta.annotation.PreDestroy;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 숏폼 음성 멘트 (S15P31E109-534): Google Cloud Text-to-Speech 의 한국어 Chirp3-HD 목소리로 자막과 같은 말을 읽는다.
 * 켜짐 조건: 서버 환경 변수 GOOGLE_TTS_API_KEY 가 있을 때만(없으면 늘 무음으로 만든다). 키는 로그·응답·예외 글에 절대 넣지 않는다.
 * 비용 보호: 글자 수를 tts_usage 에 남기고, 하루 전체(TTS_CHARS_PER_DAY, 기본 20000)와 사람당(TTS_CHARS_PER_USER_DAY, 기본 4000)
 * 한도를 넘으면 그 숏폼은 소리 없이 만든다. 한도 0 이면 끈 것과 같다. 같은 목소리·같은 말은 기억해 두었다가 다시 쓴다(글자 수도 안 센다).
 * 어떤 이유로든 실패하면 예외 대신 상태("limit", "error", "partial")만 돌려주고 숏폼은 무음으로라도 만들어진다.
 */
@Component
class ShortVoice {
    private static final Logger log = LoggerFactory.getLogger(ShortVoice.class);
    static final String PREFIX = "ko-KR-Chirp3-HD-";
    /** 2026-11-10 /v1/voices?languageCode=ko-KR 에서 조회한 Chirp3-HD 30개. 값: 성별(F 여, M 남) */
    static final Map<String, Character> VOICES = Map.ofEntries(
        Map.entry("Achernar", 'F'), Map.entry("Achird", 'M'), Map.entry("Algenib", 'M'), Map.entry("Algieba", 'M'), Map.entry("Alnilam", 'M'),
        Map.entry("Aoede", 'F'), Map.entry("Autonoe", 'F'), Map.entry("Callirrhoe", 'F'), Map.entry("Charon", 'M'), Map.entry("Despina", 'F'),
        Map.entry("Enceladus", 'M'), Map.entry("Erinome", 'F'), Map.entry("Fenrir", 'M'), Map.entry("Gacrux", 'F'), Map.entry("Iapetus", 'M'),
        Map.entry("Kore", 'F'), Map.entry("Laomedeia", 'F'), Map.entry("Leda", 'F'), Map.entry("Orus", 'M'), Map.entry("Puck", 'M'),
        Map.entry("Pulcherrima", 'F'), Map.entry("Rasalgethi", 'M'), Map.entry("Sadachbia", 'M'), Map.entry("Sadaltager", 'M'), Map.entry("Schedar", 'M'),
        Map.entry("Sulafat", 'F'), Map.entry("Umbriel", 'M'), Map.entry("Vindemiatrix", 'F'), Map.entry("Zephyr", 'F'), Map.entry("Zubenelgenubi", 'M'));

    /** 스타일의 기본 목소리 (앱에서 고르지 않았을 때) */
    static String defaultVoice(String look) {
        return switch (look) {
            case "vlog" -> "Achernar";
            case "info" -> "Erinome";
            case "meme" -> "Puck";
            case "diet" -> "Despina";
            case "story" -> "Vindemiatrix";
            default -> "Zephyr";
        };
    }

    /**
     * 말하는 빠르기: 예능은 살짝 밝게, 밈·레시피·깔끔은 또렷한 보통 속도, 브이로그·스토리는 차분하게. 어느 말투도 몰아붙이지 않는다.
     * S15P31E109-962: 칸에 안 들어가는 말은 더 빨리 감지 않고 그 칸을 늘린다(ShortRender.pace), 그래서 여기 값이 들리는 속도의 전부다.
     */
    static double rate(String look) {
        // -962 (이예승 11/20: 모든 스타일 1.0배): every style reads at an ordinary pace; a long line grows its slot instead of being sped up
        return 1.0;
    }

    /** 앱이 보낸 목소리 이름(대소문자 무시)을 목록에 있는 이름으로, 모르는 이름이면 스타일 기본 목소리로 */
    static String resolve(String requested, String look) {
        if (requested != null) for (String v : VOICES.keySet()) if (v.equalsIgnoreCase(requested.strip())) return v;
        return defaultVoice(look);
    }

    /** 말 한 토막: 말하는 칸(0 = 첫 장면, 1..n = 단계, n+1 = 마무리), 앞뒤 무음을 뗀 16비트 24 kHz WAV, 길이(초) */
    record Take(int slot, byte[] wav, double seconds) {}

    /**
     * 해설 전체: 토막들, 상태(ok·partial·limit·error·off), 실제로 쓴 목소리.
     * why (S15P31E109-769): 목소리가 빠진 까닭이 Google 쪽이면 그 종류(billing·quota·auth·unavailable), 아니면 "" (운영자에게만 알린다)
     */
    record Narration(List<Take> takes, String status, String voice, String why) {
        Narration(List<Take> takes, String status, String voice) { this(takes, status, voice, ""); }
        static Narration none(String status) { return new Narration(List.of(), status, ""); }
        boolean spoken() { return !takes.isEmpty(); }
    }

    /**
     * S15P31E109-769: 목소리를 부탁했는데 소리가 다 들어가지 못했을 때 사용자에게 보일 말(숏폼 응답의 voice_notice). 괜찮으면 "".
     * 앱에도 같은 말이 있어(shortvoice.ts) 옛 서버와도 맞는다.
     */
    static String notice(String status) {
        return switch (status == null ? "" : status) {
            case "error" -> "목소리를 만들지 못해 소리 없이 만들었어요";
            case "partial" -> "목소리가 일부 단계에서만 들어갔어요";
            case "limit" -> "오늘 목소리 사용량을 다 써서 소리 없이 만들었어요";
            case "off" -> "아직 목소리를 쓸 수 없어서 소리 없이 만들었어요";
            default -> "";
        };
    }

    static final int MAX_TEXT = 120;
    private final JdbcTemplate db;
    private final String key, base;
    private final int perDay, perUserDay;
    private final JsonMapper json = JsonMapper.builder().build();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
    private final ExecutorService pool = Executors.newFixedThreadPool(4, r -> { Thread t = new Thread(r, "short-tts"); t.setDaemon(true); return t; });
    Map<String, Take> cache = Collections.synchronizedMap(new LinkedHashMap<>(16, .75f, true) {   // not private: a test swaps in a cache that evicts on cue
        @Override protected boolean removeEldestEntry(Map.Entry<String, Take> e) { return size() > 120; }
    });

    ShortVoice(JdbcTemplate db, @Value("${GOOGLE_TTS_API_KEY:}") String key, @Value("${TTS_CHARS_PER_DAY:20000}") int perDay,
               @Value("${TTS_CHARS_PER_USER_DAY:4000}") int perUserDay, @Value("${GOOGLE_TTS_URL:https://texttospeech.googleapis.com}") String base) {
        this.db = db; this.key = key == null ? "" : key.strip(); this.perDay = perDay; this.perUserDay = perUserDay; this.base = base.replaceAll("/+$", "");
    }

    @PreDestroy void stop() { pool.shutdownNow(); }

    // S15P31E109-769: where a failure on Google's side is noted for the admin (null without Spring: unit tests record nothing)
    private ErrorReports reports;
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void reports(ErrorReports r) { this.reports = r; }

    // S15P31E109-549: voice=mine reads the lines in the person's own recorded voice (GPU worker); null without Spring
    private MyVoice mine;
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void mine(MyVoice m) { this.mine = m; }
    static final String MINE = "mine";

    boolean available() { return !key.isEmpty() && perDay > 0 && perUserDay > 0; }

    // ---------- 해설 만들기 ----------
    /**
     * script 는 칸마다 한 문장(비어 있으면 그 칸은 말 없음). 한도를 확인하고 모자란 것만 불러와 토막으로 돌려준다.
     * 어떤 경우에도 예외를 던지지 않는다.
     */
    Narration narrate(UUID user, String look, String requested, List<String> script) {
        if (MINE.equalsIgnoreCase(requested == null ? "" : requested.strip())) {
            Narration own = ownVoice(user, script);
            if (own != null) return own;
            requested = "";   // no recording, worker off or too slow: the style's own voice, so the short still talks
        }
        try {
            if (!available()) return Narration.none("off");
            String voice = resolve(requested, look);
            double rate = rate(look);
            String[] texts = new String[script.size()];
            // S15P31E109-558: each line's cache entry is read once, here, and the local is used from then on. The cache is a small LRU shared
            // by every request: a line found by containsKey could be pushed out by another request's insert before the later get(), and then
            // it was neither called for nor spoken (a missing take, counted as failed) although its characters were never reserved.
            Take[] cached = new Take[texts.length];
            int need = 0, asked = 0;
            for (int i = 0; i < texts.length; i++) {
                String t = script.get(i) == null ? "" : script.get(i).strip();
                texts[i] = t.length() > MAX_TEXT ? t.substring(0, MAX_TEXT) : t;
                if (texts[i].isEmpty()) continue;
                asked++;
                cached[i] = cache.get(cacheKey(voice, rate, texts[i]));
                if (cached[i] == null) need += texts[i].length();
            }
            if (asked == 0) return Narration.none("off");
            long id = need == 0 ? -1 : reserve(user, look, voice, need);
            if (need > 0 && id < 0) return Narration.none("limit");
            long t0 = System.nanoTime();
            AtomicReference<ProviderIssue.Issue> trouble = new AtomicReference<>();   // the first thing Google answered that is about the service, not the line
            List<Future<byte[]>> calls = new ArrayList<>();
            for (int i = 0; i < texts.length; i++) {
                String t = texts[i];
                calls.add(t.isEmpty() || cached[i] != null ? null : pool.submit(() -> synthesize(t, voice, rate, trouble)));
            }
            List<Take> takes = new ArrayList<>();
            int failed = 0, called = 0;
            for (int i = 0; i < texts.length; i++) {
                if (texts[i].isEmpty()) continue;
                String ck = cacheKey(voice, rate, texts[i]);
                Take hit = cached[i];
                if (hit == null && calls.get(i) != null) {
                    called++;
                    try {
                        byte[] wav = calls.get(i).get(45, TimeUnit.SECONDS);
                        hit = wav == null ? null : trim(i, wav);
                        if (hit != null) cache.put(ck, hit);
                    } catch (ExecutionException | java.util.concurrent.TimeoutException e) {
                        calls.get(i).cancel(true);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    }
                }
                if (hit == null) failed++; else takes.add(new Take(i, hit.wav(), hit.seconds()));
            }
            ProviderIssue.Issue issue = failed > 0 ? trouble.get() : null;
            if (id >= 0) finish(id, called, (int) ((System.nanoTime() - t0) / 1_000_000), failed == 0, failed == 0 ? "" : failed + " of " + called + " calls failed" + (issue == null ? "" : " (" + issue.kind() + ")"));
            String status = takes.isEmpty() ? "error" : failed > 0 ? "partial" : "ok";
            log.info("short voice {} {}: {} lines, {} chars asked, {} failed, {} ms{}", look, voice, asked, need, failed, (System.nanoTime() - t0) / 1_000_000,
                issue == null ? "" : " (google_tts " + issue.kind() + ")");
            // S15P31E109-769: the short is made without the voice either way; the admin's error list learns why (billing off, quota, key) once per kind
            if (issue != null && reports != null) reports.fromProvider(issue, "short", "ShortVoice.narrate");
            return new Narration(takes, status, voice, issue == null ? "" : issue.kind());
        } catch (Exception e) {
            log.warn("short voice failed: {}", e.getClass().getSimpleName());   // never the message: it could carry request details
            return Narration.none("error");
        }
    }

    /** 내 목소리 (S15P31E109-549): 작업기가 만든 문장들을 칸에 맞춘다. 하나도 없으면 null */
    Narration ownVoice(UUID user, List<String> script) {
        if (mine == null) return null;
        List<String> texts = new ArrayList<>();
        for (String s : script) { String t = s == null ? "" : s.strip(); texts.add(t.length() > MAX_TEXT ? t.substring(0, MAX_TEXT) : t); }
        if (texts.stream().allMatch(String::isEmpty)) return null;
        List<MyVoice.Line> lines = mine.narrate(user, texts);
        if (lines == null) return null;
        List<Take> takes = new ArrayList<>();
        for (MyVoice.Line l : lines) { Take t = trim(l.slot(), l.wav()); if (t != null) takes.add(t); }
        long asked = texts.stream().filter(t -> !t.isEmpty()).count();
        if (takes.isEmpty()) return null;
        return new Narration(takes, takes.size() < asked ? "partial" : "ok", MINE);
    }

    static String cacheKey(String voice, double rate, String text) { return voice + "|" + rate + "|p2|" + text; }   // p2: -950 pauses after the step number and between sentences (older takes had none)

    // -950 (QA 11/19: "~단계와 단계 내용 사이에 잠시라도 쉬고 말해라"): "3단계, 양파 볶기!" was read in one breath. Chirp3-HD takes markup with
    // pause tags; [pause short] measured about 0.58 s (plain text: no pause at the comma). Only the voice request changes; captions keep the comma.
    static final java.util.regex.Pattern STEP_HEAD = java.util.regex.Pattern.compile("^(\\d+단계),\\s*");
    // QA 11/19 ("완성과 파스타 맛있게 드세요가 겹쳐 들렸다"): "완성! 파스타 맛있게 드세요!" was also read in one breath, so a short pause follows
    // every sentence end inside a line too ("!", ".", "?" with more words after it).
    static final java.util.regex.Pattern MID_END = java.util.regex.Pattern.compile("([!?.])\\s+(?=\\S)");
    static Map<String, Object> input(String text) {
        if (text.indexOf('[') >= 0 || text.indexOf(']') >= 0) return Map.of("text", text);
        var m = STEP_HEAD.matcher(text);
        String head = "", rest = text;
        if (m.find()) { head = m.group(1) + " [pause short] "; rest = text.substring(m.end()); }
        String body = MID_END.matcher(rest).replaceAll("$1 [pause short] ");
        return head.isEmpty() && body.equals(rest) ? Map.of("text", text) : Map.of("markup", head + body);
    }

    // ---------- 한도와 사용량 기록 (tts_usage) ----------
    /** 하루 전체·사람당 한도 안이면 글자 수를 먼저 적어 두고(예약) 그 행의 id 를, 넘으면 -1 */
    long reserve(UUID user, String look, String voice, int chars) {
        if (db == null) return 0;   // unit tests without a database: no caps
        var ids = db.queryForList("""
            INSERT INTO app_service.tts_usage(user_id, style, voice, chars)
            SELECT ?, ?, ?, ?
             WHERE (SELECT coalesce(sum(chars), 0) FROM app_service.tts_usage WHERE created_at > date_trunc('day', now())) + ? <= ?
               AND (SELECT coalesce(sum(chars), 0) FROM app_service.tts_usage WHERE user_id = ? AND created_at > date_trunc('day', now())) + ? <= ?
            RETURNING id""", Long.class, user, look, voice, chars, chars, perDay, user, chars, perUserDay);
        return ids.isEmpty() ? -1 : ids.get(0);
    }

    void finish(long id, int calls, int ms, boolean ok, String error) {
        if (db == null || id < 0) return;
        db.update("UPDATE app_service.tts_usage SET calls = ?, ms = ?, ok = ?, error = ? WHERE id = ?", calls, ms, ok, error, id);
    }

    // ---------- Google 호출 ----------
    /** 한 문장 → LINEAR16 WAV (24 kHz), 실패하면 null. 429·5xx·연결 오류는 한 번 더 해 본다. */
    byte[] synthesize(String text, String voice, double rate) { return synthesize(text, voice, rate, new AtomicReference<>()); }

    /**
     * trouble: 실패가 이 문장만의 문제가 아니라 Google 서비스 쪽(결제·한도·키·서버)이면 처음 하나를 여기에 적는다(S15P31E109-769).
     * 글자 하나 때문에 나는 400 은 적지 않는다.
     */
    byte[] synthesize(String text, String voice, double rate, AtomicReference<ProviderIssue.Issue> trouble) {
        try {
            String body = json.writeValueAsString(Map.of("input", input(text),
                "voice", Map.of("languageCode", "ko-KR", "name", PREFIX + voice),
                "audioConfig", Map.of("audioEncoding", "LINEAR16", "speakingRate", rate)));
            for (int attempt = 0; attempt < 2; attempt++) {
                try {
                    HttpResponse<String> r = http.send(HttpRequest.newBuilder(URI.create(base + "/v1/text:synthesize")).timeout(Duration.ofSeconds(20))
                        .header("Content-Type", "application/json; charset=utf-8").header("X-Goog-Api-Key", key)
                        .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
                    int code = r.statusCode();
                    if (code / 100 == 2) {
                        JsonNode n = json.readTree(r.body());
                        String b64 = n.path("audioContent").asText("");
                        return b64.isEmpty() ? null : java.util.Base64.getDecoder().decode(b64);
                    }
                    log.warn("tts {} -> HTTP {}", voice, code);
                    ProviderIssue.Issue why = ProviderIssue.tts(code, r.body());
                    if (why != null) trouble.compareAndSet(null, why);
                    if (code != 429 && code / 100 != 5) return null;
                } catch (java.io.IOException e) {
                    log.warn("tts {} -> {}", voice, e.getClass().getSimpleName());
                    trouble.compareAndSet(null, ProviderIssue.tts(0, null));
                }
                Thread.sleep(400);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception e) {
            log.warn("tts {} -> {}", voice, e.getClass().getSimpleName());
        }
        return null;
    }

    // ---------- 소리 다듬기 ----------
    /**
     * Google 의 WAV 는 앞에 0.2~0.4 초의 조용한 구간이 있다. 말이 시작하는 곳부터(앞 40 ms 여유) 끝난 곳까지(뒤 100 ms 여유)만 남기고
     * 끝을 10 ms 부드럽게 줄여 딸깍 소리를 막는다. 형식이 16비트 모노 PCM 이 아니면 null.
     */
    static Take trim(int slot, byte[] wav) {
        try {
            ByteBuffer b = ByteBuffer.wrap(wav).order(ByteOrder.LITTLE_ENDIAN);
            if (wav.length < 44 || b.getInt(0) != 0x46464952 || b.getInt(8) != 0x45564157) return null;   // "RIFF" ... "WAVE"
            int rate = 0, channels = 0, bits = 0, dataAt = -1, dataLen = 0;
            for (int p = 12; p + 8 <= wav.length; ) {
                int id = b.getInt(p), len = b.getInt(p + 4);
                if (id == 0x20746d66) { channels = b.getShort(p + 10); rate = b.getInt(p + 12); bits = b.getShort(p + 22); }   // "fmt "
                else if (id == 0x61746164) { dataAt = p + 8; dataLen = Math.min(len < 0 ? Integer.MAX_VALUE : len, wav.length - dataAt); break; }   // "data"
                p += 8 + len + (len & 1);
            }
            if (dataAt < 0 || channels != 1 || bits != 16 || rate < 8000) return null;
            int n = dataLen / 2, th = 600;
            int first = -1, last = -1;
            for (int i = 0; i < n; i++) if (Math.abs(b.getShort(dataAt + 2 * i)) > th) { if (first < 0) first = i; last = i; }
            if (first < 0) return null;   // silence
            int from = Math.max(0, first - rate * 40 / 1000), to = Math.min(n, last + 1 + rate * 100 / 1000), m = to - from;
            ByteBuffer out = ByteBuffer.allocate(44 + 2 * m).order(ByteOrder.LITTLE_ENDIAN);
            out.putInt(0x46464952).putInt(36 + 2 * m).putInt(0x45564157).putInt(0x20746d66).putInt(16).putShort((short) 1).putShort((short) 1)
               .putInt(rate).putInt(rate * 2).putShort((short) 2).putShort((short) 16).putInt(0x61746164).putInt(2 * m);
            int fade = Math.max(1, rate / 100);
            for (int i = 0; i < m; i++) {
                double g = Math.min(1.0, Math.min(i + 1, m - i) / (double) fade);
                out.putShort((short) Math.round(b.getShort(dataAt + 2 * (from + i)) * g));
            }
            return new Take(slot, out.array(), m / (double) rate);
        } catch (RuntimeException e) {
            return null;
        }
    }

    /** 시험용: 사인파 WAV (24 kHz 모노 16비트) */
    static byte[] tone(double seconds, double hz, int leadingSilenceMs) {
        int rate = 24000, n = (int) (rate * seconds), lead = rate * leadingSilenceMs / 1000;
        ByteBuffer out = ByteBuffer.allocate(44 + 2 * (n + lead)).order(ByteOrder.LITTLE_ENDIAN);
        out.putInt(0x46464952).putInt(36 + 2 * (n + lead)).putInt(0x45564157).putInt(0x20746d66).putInt(16).putShort((short) 1).putShort((short) 1)
           .putInt(rate).putInt(rate * 2).putShort((short) 2).putShort((short) 16).putInt(0x61746164).putInt(2 * (n + lead));
        for (int i = 0; i < lead; i++) out.putShort((short) 0);
        for (int i = 0; i < n; i++) out.putShort((short) Math.round(12000 * Math.sin(2 * Math.PI * hz * i / rate)));
        return out.array();
    }

}
