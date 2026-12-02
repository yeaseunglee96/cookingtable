package com.robotable.app;

import java.awt.Color;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

import javax.imageio.ImageIO;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import com.robotable.app.ShortCaptions.Facts;

/**
 * 휴대폰 앱의 숏폼 (S15P31E109-397, 움직이는 영상 S15P31E109-534).
 * 웹은 원본 영상을 재생하며 캔버스로 녹화하지만 폰에는 그런 녹화기가 없다. 폰이 영상 전체(수백 MB)를 올릴 수는 없으므로
 * 단계마다 영상의 한 대목에서 뽑은 짧은 장면 묶음(프레임 16장쯤, 0.125초 간격, 약 2초의 실제 움직임)과 단계 이름을 보내면,
 * 서버가 ffmpeg 로 그 장면 묶음을 단계별 클립으로 잇고 스타일 자막을 얹어 만든다:
 * 첫 장면(완성 장면 위 후킹 한 줄) → 단계마다 자막 → 마무리. 720x1280, 30 fps, 소리 없음.
 * 결과는 publish_media 에 두어(무작위 id 로 공개) 폰이 재생·저장하고 {@link GooglePublish} 가 YouTube 로 보낸다.
 *
 * <h3>올리는 규약 (POST /api/app/v1/publish/short, multipart/form-data)</h3>
 * <ul>
 *   <li>dish(1~40자), minutes, label(단계마다 하나, 1~10개), mark, style(retro·magazine·neon·counter·sticker·polaroid·timeline·wide, S15P31E109-747;
 *       옛 앱의 speed·vlog·diet·meme·info·story 도 받아 새 스타일로 바꾼다), hook, cta</li>
 *   <li>장면: {@code frame_0 … frame_9} — 단계 번호(0부터)가 이름에 들어간 부분을 단계마다 2~24개, 재생 순서대로.
 *       2장 이상이면 움직이는 클립, 1장이면 사진 한 장이 천천히 커지는 클립. JPEG/PNG, 한 장 5 MB 이하, 전체 240장·60 MB 이하.</li>
 *   <li>옛 앱: {@code image} 를 단계마다 하나(label 과 같은 수). 단계에 frame_i 가 없으면 이 사진을 쓴다.</li>
 *   <li>덧붙임(없어도 됨): level(난이도), serv(인분), date(YYYY-MM-DD), at(단계가 영상에서 시작하는 초, 단계마다 하나)</li>
 *   <li>voice: 비우거나 off 면 무음(옛 앱), on 이면 스타일 기본 목소리, Chirp3-HD 이름(Aoede, Puck …)이면 그 목소리로 자막과 같은 말을 읽는다.
 *       응답의 voice(참/거짓)·voice_status(ok·partial·limit·error·off)·voice_name 으로 실제로 들어갔는지 알 수 있다. 말이 안 들어가도 숏폼은 만들어진다.
 *       voice_notice(S15P31E109-769)는 사용자에게 그대로 보일 한국어 안내("목소리를 만들지 못해 소리 없이 만들었어요" 등)이고, 괜찮으면 ""이다.</li>
 * </ul>
 * hook 은 사람이 쓴 한 줄 소개이고 비어 있으면 스타일이 요리 이름·분으로 만든다(옛 앱은 늘 채워 보내며 그대로 쓴다).
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class ShortRender {
    private static final Logger log = LoggerFactory.getLogger(ShortRender.class);
    // -531: cards are drawn at 720x1280; the finished short goes out at 1080x1920 (platforms give full-HD uploads their better quality tier)
    static final int OUT_W = 1080, OUT_H = 1920;
    static final int W = 720, H = 1280, MAX_STEPS = 10, MAX_FRAMES = 24, MAX_FRAMES_TOTAL = 240;
    static final long MAX_FRAME_BYTES_TOTAL = 60L << 20;
    static final double TITLE = 2.0, STEP = 2.6, END = 2.0;
    private static final Semaphore RENDERS = new Semaphore(2);   // ffmpeg uses every core; two at a time is plenty

    /** render slots not taken right now (S15P31E109-558: a test checks that a failed request gives its slot back) */
    static int rendersFree() { return RENDERS.availablePermits(); }

    private final JdbcTemplate db;
    private final AppApi app;
    private final SecureRandom random = new SecureRandom();
    private final String ffmpeg;
    // -555: the x264 speed/size trade-off. Only how hard the encoder searches changes; the picture is still 1080x1920, crf 18.
    // Same 7-step, 168-frame input on 4 cores: medium 24.8 s / 10.5 MB, veryfast 12.3 s / 10.1 MB, SSIM 0.994 and PSNR 49 dB
    // against medium (ShortSpeedBenchTest). The server took 53 s with medium on 2026-11-10.
    String preset = "veryfast", crf = "18";
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void encoder(@org.springframework.beans.factory.annotation.Value("${SHORT_X264_PRESET:veryfast}") String preset,
                 @org.springframework.beans.factory.annotation.Value("${SHORT_X264_CRF:18}") String crf) {
        if (preset.matches("ultrafast|superfast|veryfast|faster|fast|medium|slow")) this.preset = preset;
        if (crf.matches("[0-9]{1,2}") && Integer.parseInt(crf) <= 30) this.crf = crf;
    }
    /** how long one ffmpeg run may take before it is killed; tests make it short */
    long ffmpegSeconds = Duration.ofMinutes(3).toSeconds();
    final ShortLooks looks;
    private ShortVoice voice;   // null without Spring (unit tests): always silent

    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void voice(ShortVoice v) { this.voice = v; }

    // ---------- S15P31E109-950: the steps cut from the original the server keeps (방식 1) ----------
    // QA 11/19: on the S22 about half the burst frames the phone took were blank (green) decoder pictures, so the short flashed green, and
    // left out it stuttered (6 different pictures a second). The server keeps the original the person sent for the AI split; when the
    // phone sends the record id and each step's key moment, every step is cut from that original at 30 fps around its moment. No
    // original (an older record): 404, and the phone sends its photos as before.
    private RecordOriginalApi originals;
    private VideoStore store;
    @Autowired(required = false)
    void originals(RecordOriginalApi o, VideoStore s) { this.originals = o; this.store = s; }

    /** per step, 30 fps JPEG frames around its key moment, cut from the record's original; null when the server has no original */
    List<List<MultipartFile>> fromOriginal(UUID user, String recordId, List<Double> keys, double seconds, Path dir) throws Exception {
        if (originals == null || store == null) return null;
        VideoStore.Upload original = null;
        for (UUID upload : originals.uploads(user, recordId)) {
            try { VideoStore.Upload u = store.describe(upload); if ("finalized".equals(u.state())) { original = u; break; } }
            catch (VideoStore.Gone e) { /* the next one */ }
        }
        if (original == null) return null;
        Path video = dir.resolve("original.mp4");
        try (var in = store.open(original.id())) { Files.copy(in, video); }
        // -962: the longest any slot of this look can get (pace); the opening and the closing slot show the last step's footage, so every step is cut that long. The render trims to the slot.
        double len = longestSlot(seconds) + 0.2;
        List<List<MultipartFile>> out = new ArrayList<>();
        for (int i = 0; i < keys.size(); i++) {
            double from = Math.max(0, keys.get(i) - seconds / 2);   // the slot's usual length is centred on the key moment
            String pattern = String.format("o%d_%%03d.jpg", i);
            Exec.Done d = run(List.of(ffmpeg, "-v", "error", "-y", "-ss", String.format(Locale.ROOT, "%.3f", from), "-i", video.toString(),
                "-t", String.format(Locale.ROOT, "%.3f", len), "-an", "-vf", "fps=30,scale=-2:" + H, "-q:v", "4", "-start_number", "0", pattern), dir);
            List<MultipartFile> frames = new ArrayList<>();
            for (int j = 0; ; j++) {
                Path f = dir.resolve(String.format("o%d_%03d.jpg", i, j));
                if (!Files.exists(f)) break;
                frames.add(new Frame(f.getFileName().toString(), Files.readAllBytes(f)));
                Files.delete(f);
            }
            if (frames.isEmpty()) throw new IllegalStateException("no frames cut for step " + i + " (" + d + ")");
            out.add(frames);
        }
        Files.deleteIfExists(video);
        return out;
    }

    /** a frame cut on the server, handed to the same steps as an uploaded one */
    record Frame(String name, byte[] bytes) implements MultipartFile {
        public String getName() { return name; }
        public String getOriginalFilename() { return name; }
        public String getContentType() { return "image/jpeg"; }
        public boolean isEmpty() { return bytes.length == 0; }
        public long getSize() { return bytes.length; }
        public byte[] getBytes() { return bytes; }
        public java.io.InputStream getInputStream() { return new ByteArrayInputStream(bytes); }
        public void transferTo(java.io.File dest) throws java.io.IOException { Files.write(dest.toPath(), bytes); }
    }

    ShortRender(JdbcTemplate db, AppApi app, @org.springframework.beans.factory.annotation.Value("${FFMPEG:ffmpeg}") String ffmpeg) throws Exception {
        this.db = db; this.app = app; this.ffmpeg = ffmpeg;
        this.looks = new ShortLooks(ShortFonts.shared());
    }

    /** the photo way (callers from before -950: tests) */
    Map<String, Object> render(String owner, String dish, int minutes, List<String> labels, List<MultipartFile> images, MultiValueMap<String, MultipartFile> parts,
                               boolean mark, String style, String hook, String cta, String level, String serv, String date, List<Integer> at, String voiceName) throws Exception {
        return render(owner, dish, minutes, labels, images, parts, mark, style, hook, cta, level, serv, date, at, voiceName, null, null);
    }

    @PostMapping(value = "/short", consumes = "multipart/form-data")
    Map<String, Object> render(@Caller.Owner String owner, @RequestParam String dish, @RequestParam(defaultValue = "1") int minutes,
                               @RequestParam(name = "label") List<String> labels,
                               @RequestParam(name = "image", required = false) List<MultipartFile> images,
                               @RequestParam MultiValueMap<String, MultipartFile> parts,
                               @RequestParam(defaultValue = "true") boolean mark,
                               @RequestParam(defaultValue = "retro") String style,
                               @RequestParam(defaultValue = "") String hook, @RequestParam(defaultValue = "") String cta,
                               @RequestParam(defaultValue = "") String level, @RequestParam(defaultValue = "") String serv,
                               @RequestParam(defaultValue = "") String date,
                               @RequestParam(name = "at", required = false) List<Integer> at,
                               @RequestParam(name = "voice", defaultValue = "") String voiceName,
                               @RequestParam(name = "record_id", required = false) String recordId,
                               @RequestParam(name = "key", required = false) List<Double> keys) throws Exception {
        Look look = Look.of(style);
        if (hook.length() > 40 || cta.length() > 40) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "hook and cta up to 40 characters");
        if (dish.isBlank() || dish.length() > 40) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "dish 1~40 characters");
        if (level.length() > 20 || serv.length() > 20 || date.length() > 20) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "level, serv and date up to 20 characters");
        int n = labels.size();
        if (n < 1 || n > MAX_STEPS) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "1~10 steps");
        if (images != null && !images.isEmpty() && images.size() != n) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "one photo per step");
        for (String k : parts.keySet()) {
            if (!k.startsWith("frame_")) continue;
            int idx = -1;
            try { idx = Integer.parseInt(k.substring(6)); } catch (NumberFormatException ignored) { /* stays -1 */ }
            if (idx < 0 || idx >= n) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "frames for a step that does not exist: " + k);
        }
        List<List<MultipartFile>> clips = new ArrayList<>();
        long bytes = 0; int frames = 0, moving = 0;
        // -950: from the original when the phone asks for it (record id and one key moment per step)
        boolean fromOriginal = recordId != null && !recordId.isBlank() && keys != null;
        Path cutDir = null;
        if (fromOriginal) {
            if (!recordId.matches("[A-Za-z0-9_-]{1,64}") || keys.size() != n || keys.stream().anyMatch(k -> k == null || !(k >= 0) || k > 6 * 3600))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "record_id and one key moment (seconds) per step");
            UUID who = app.userId(owner);
            if (!RENDERS.tryAcquire(60, TimeUnit.SECONDS)) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "busy, try again");
            try {
                cutDir = tempDir();
                long c0 = System.nanoTime();
                List<List<MultipartFile>> cut = fromOriginal(who, recordId, keys, look.step(), cutDir);
                if (cut == null) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no original on the server for this record");
                log.info("short from the original: {} steps cut in {} ms", n, (System.nanoTime() - c0) / 1_000_000);
                for (List<MultipartFile> c : cut) { clips.add(c); frames += c.size(); moving++; for (MultipartFile f : c) bytes += f.getSize(); }
            } finally {
                RENDERS.release();
                if (cutDir != null) try (var st = Files.walk(cutDir)) { st.sorted(Comparator.reverseOrder()).forEach(q -> q.toFile().delete()); } catch (Exception ignored) { }
            }
        }
        for (int i = 0; i < n && !fromOriginal; i++) {
            List<MultipartFile> fr = parts.get("frame_" + i);
            List<MultipartFile> use;
            if (fr != null && !fr.isEmpty()) use = fr;
            else if (images != null && images.size() == n) use = List.of(images.get(i));
            else throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "every step needs frames or a photo");
            if (use.size() > MAX_FRAMES) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "up to " + MAX_FRAMES + " frames per step");
            for (MultipartFile f : use) {
                if (f.isEmpty() || f.getSize() > GooglePublish.MAX_PHOTO_BYTES)
                    throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be images of 5 MB or less");
                PublishFiles.photo(f.getBytes());   // ffmpeg only ever sees real photos (S15P31E109-461)
                bytes += f.getSize(); frames++;
            }
            if (use.size() >= 2) moving++;
            clips.add(use);
        }
        if (!fromOriginal && (frames > MAX_FRAMES_TOTAL || bytes > MAX_FRAME_BYTES_TOTAL))
            throw new ResponseStatusException(HttpStatusCode.valueOf(413), "up to " + MAX_FRAMES_TOTAL + " frames and 60 MB in all");
        UUID user = app.userId(owner);
        // a step name that came empty gets the app's own default name, so no caption or spoken line is blank
        List<String> names = new ArrayList<>();
        for (int i = 0; i < n; i++) names.add(labels.get(i).isBlank() ? "단계 " + (i + 1) : labels.get(i).strip());
        var plan = new Plan(dish.strip(), Math.max(1, minutes), names, clips, mark, look, hook.strip(), cta.strip(), new Facts(level, serv, date, at));
        // S15P31E109-534: spoken lines (Google TTS) for the same words as the captions. Any trouble means a silent short, never a failed one.
        String want = voiceName.strip();
        boolean talk = !want.isEmpty() && !want.equalsIgnoreCase("off") && !want.equalsIgnoreCase("false");
        ShortVoice.Narration nar = ShortVoice.Narration.none("off");
        if (talk && voice != null) {
            String pick = want.equalsIgnoreCase("on") || want.equalsIgnoreCase("true") ? "" : want;
            nar = voice.narrate(user, look.persona(), pick, ShortCaptions.spoken(look.persona(), plan.dish(), plan.minutes(), plan.labels(), plan.hook(), plan.cta(), plan.facts()));
        }
        if (!RENDERS.tryAcquire(60, TimeUnit.SECONDS)) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "busy, try again");
        Path dir = null;
        try {
            // S15P31E109-558: made inside the try. Outside it, a temp folder that could not be made (disk full) took a render slot with it for good.
            dir = tempDir();
            long t0 = System.nanoTime();
            Outcome done = composeSafely(dir, plan, nar);
            Made made = done.made();
            nar = done.narration();
            byte[] mp4 = made.mp4();
            byte[] b = new byte[16]; random.nextBytes(b);
            String id = HexFormat.of().formatHex(b);
            db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?,?,?,?)", id, user, "video/mp4", mp4);
            // worker-side clock (monotonic): frames in, steps that move, picture out, time spent in ffmpeg and the card drawing
            log.info("short {}: {} steps ({} moving), {} frames {} KB in, {} KB out, voice {}, {} ms", look.key(), n, moving, frames, bytes / 1024, mp4.length / 1024, nar.status(), (System.nanoTime() - t0) / 1_000_000);
            return Map.of("media_id", id, "url", GooglePublish.MEDIA + id, "seconds", made.seconds(), "style", look.key(), "bytes", mp4.length, "moving", moving,
                "voice", nar.spoken(), "voice_status", talk ? (voice == null ? "off" : nar.status()) : "off", "voice_name", nar.voice(),
                // S15P31E109-769: said in words, so the app can tell the person why the short has no (or only some) voice; "" when nothing is wrong
                "voice_notice", talk ? ShortVoice.notice(voice == null ? "off" : nar.status()) : "");
        } finally {
            RENDERS.release();
            if (dir != null) {
                // best effort: a folder that cannot be listed must not turn a finished short (or the real error) into another failure
                try (var s = Files.walk(dir)) { s.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete()); }
                catch (java.io.IOException | RuntimeException e) { log.warn("short temp folder not removed: {}", e.getClass().getSimpleName()); }
            }
        }
    }

    /** the working folder of one render; tests make it fail */
    Path tempDir() throws java.io.IOException { return Files.createTempDirectory("short"); }

    // the web build records its short from the playing video in the browser; it draws these same cards on top,
    // so the web and the phone get one design (S15P31E109-398)
    record CardsIn(String dish, Integer minutes, List<String> labels, Boolean mark, String style, String hook, String cta,
                   String level, String serv, String date, List<Integer> at) {}

    @PostMapping("/short/cards")
    Map<String, Object> cards(@Caller.Owner String owner, @RequestBody CardsIn in) throws Exception {
        app.userId(owner);
        // S15P31E109-537: a null step name used to end in a 500 (NullPointerException); it is an empty name, like a blank one
        List<String> labels = in.labels() == null ? List.of() : in.labels().stream().map(l -> l == null ? "" : l.strip()).toList();
        String dish = in.dish() == null ? "" : in.dish().strip(), hook = in.hook() == null ? "" : in.hook().strip(), cta = in.cta() == null ? "" : in.cta().strip();
        if (dish.isBlank() || dish.length() > 40 || labels.isEmpty() || labels.size() > MAX_STEPS || hook.length() > 40 || cta.length() > 40)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "dish 1~40, 1~10 steps, hook and cta up to 40");
        Look look = Look.of(in.style() == null ? "retro" : in.style());
        List<String> urls = new ArrayList<>();
        var facts = new Facts(in.level(), in.serv(), in.date(), in.at());
        for (BufferedImage im : cards(dish, Math.max(1, in.minutes() == null ? 1 : in.minutes()), labels, !Boolean.FALSE.equals(in.mark()), look, hook, cta, facts)) {
            var bo = new java.io.ByteArrayOutputStream();
            ImageIO.write(im, "png", bo);
            urls.add("data:image/png;base64," + java.util.Base64.getEncoder().encodeToString(bo.toByteArray()));
        }
        var out = new java.util.LinkedHashMap<String, Object>();
        out.put("caption_facts_version", 1);
        out.put("style", look.key()); out.put("step", look.step()); out.put("title", TITLE); out.put("end", END); out.put("cards", urls);
        // S15P31E109-534: how the browser should place the footage and draw the progress bar for this look (older browsers ignore them)
        out.put("bar", look.bar() == null ? null : String.format("#%02X%02X%02X", look.bar().getRed(), look.bar().getGreen(), look.bar().getBlue()));
        out.put("bar_height", look.barH());
        out.put("box", look.box() == null ? null : Map.of("x", look.box().x(), "y", look.box().y(), "w", look.box().w(), "h", look.box().h()));
        return out;
    }

    static double total(int n, Look look) { return TITLE + look.step() * n + END; }

    /** 위치 (x, y) 와 크기 */
    record Box(int x, int y, int w, int h) {}

    /**
     * 숏폼 스타일 (S15P31E109-398 에서 시작, S15P31E109-747 에서 승인된 시안 8가지로 교체). 스타일마다 모양과 속도(step 초)가 다르다:
     * retro 레트로 예능, magazine 매거진 커버, neon 네온 야식, counter 큰 숫자 카운터, sticker 스티커 라벨, polaroid 폴라로이드(영상은 정사각형 칸에만),
     * timeline 진행 타임라인(점 수 = 단계 수), wide 와이드 스트레치. 진행 표시는 카드가 직접 그린다(retro 의 위쪽 막대, timeline 의 점)
     * 그래서 영상 위에 따로 덧그리는 막대(bar)는 없다. box = 장면을 놓는 자리(없으면 화면 전체).
     *
     * <p>persona = 자막 말(ShortCaptions.spoken)과 목소리(ShortVoice)가 따르는 옛 여섯 말투(speed·vlog·diet·meme·info·story) 중 하나.
     * 말과 목소리는 바꾸지 않는다: 새 스타일은 아래 PERSONA 표의 말투를 이어받고(앱 stylecore.ts 의 PERSONA 와 같다),
     * 옛 앱이 옛 이름(speed …)을 보내면 모양은 새 스타일로, 말투는 그 옛 이름 그대로 둔다.
     */
    record Look(String key, String persona, double step, Color accent, Color bar, int barH, Box box) {
        static final List<String> KEYS = List.of("retro", "magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide");
        /** 옛 앱의 여섯 이름 → 새 스타일 */
        static final Map<String, String> LEGACY = Map.of("speed", "retro", "vlog", "polaroid", "diet", "counter", "meme", "sticker", "info", "timeline", "story", "magazine");
        /** 새 스타일의 말투 */
        static final Map<String, String> PERSONA = Map.of("retro", "speed", "magazine", "story", "neon", "vlog", "counter", "info",
            "sticker", "meme", "polaroid", "vlog", "timeline", "info", "wide", "speed");

        /** 모르는 이름이거나 비었으면 retro(옛 기본 speed 의 자리) */
        static Look of(String key) {
            String k = key == null ? "" : key.strip();
            String design = LEGACY.containsKey(k) ? LEGACY.get(k) : KEYS.contains(k) ? k : "retro";
            String persona = LEGACY.containsKey(k) ? k : PERSONA.get(design);
            return switch (design) {
                case "magazine" -> new Look(design, persona, 3.0, Color.WHITE, null, 0, null);
                case "neon" -> new Look(design, persona, 2.8, ShortLooks.PINK, null, 0, null);
                case "counter" -> new Look(design, persona, 2.4, ShortLooks.ORANGE, null, 0, null);
                case "sticker" -> new Look(design, persona, 2.0, ShortLooks.STICKER_YELLOW, null, 0, null);
                case "polaroid" -> new Look(design, persona, 3.2, ShortLooks.RUST, null, 0, ShortLooks.PHOTO);
                case "timeline" -> new Look(design, persona, 2.6, ShortLooks.ORANGE, null, 0, null);
                case "wide" -> new Look(design, persona, 2.2, ShortLooks.YELLOW, null, 0, null);
                default -> new Look(design, persona, 1.8, ShortLooks.YELLOW, null, 0, null);
            };
        }
        Box area() { return box == null ? new Box(0, 0, W, H) : box; }
    }

    /** 한 숏폼을 만드는 데 필요한 것: 단계마다 장면 묶음(1장이면 사진), 이름, 스타일, 말 */
    record Plan(String dish, int minutes, List<String> labels, List<List<MultipartFile>> clips, boolean mark, Look look, String hook, String cta, Facts facts) {}

    /** 디스크에 풀어 놓은 단계 하나의 장면 묶음 */
    /** real: 30 fps footage cut from the original (-950), played at its own speed and trimmed to the slot instead of stretched to fill it */
    record Clip(String pattern, String first, int frames, boolean real) {}

    byte[] make(Path dir, String dish, int minutes, List<String> labels, List<MultipartFile> images, boolean mark) throws Exception {
        return make(dir, dish, minutes, labels, images, mark, Look.of("timeline"), "", "");
    }

    /** 옛 방식: 단계마다 사진 한 장 */
    byte[] make(Path dir, String dish, int minutes, List<String> labels, List<MultipartFile> images, boolean mark, Look look, String hook, String cta) throws Exception {
        List<List<MultipartFile>> clips = new ArrayList<>();
        for (MultipartFile m : images) clips.add(List.of(m));
        return make(dir, new Plan(dish, minutes, labels, clips, mark, look, hook, cta, Facts.NONE));
    }

    /** 소리 줄: 지금은 무음. 나중에 해설(TTS)을 붙일 때는 이 메서드만 {@code -i 해설.m4a} 로 바꾸면 된다(map 번호는 그대로). */
    List<String> audioInput(double seconds) {
        return List.of("-f", "lavfi", "-t", String.valueOf(seconds), "-i", "anullsrc=r=44100:cl=stereo");
    }

    static String rate(int frames, double seconds) {
        return Math.round(frames * 100.0) + "/" + Math.max(1, Math.round(seconds * 100.0));   // 정확한 분수 (16장 / 2.6초 = 1600/260)
    }

    /** 장면 묶음을 파일로 풀어 ffmpeg 가 이어 읽게 한다 (s{단계}_{번호}.jpg|png). 한 단계 안은 같은 종류·같은 크기여야 한다. */
    Clip store(Path dir, int step, List<MultipartFile> files) throws Exception {
        String ext = null; int[] size = null;
        // -950 (QA 11/18: the pasta short flashed green at its start and end): some phones hand back a frame the video decoder had not drawn yet,
        // an even green picture (all-zero YUV). Those frames are left out; when every frame of a step is like that they are all kept as before.
        List<byte[]> all = new ArrayList<>();
        for (MultipartFile f : files) all.add(f.getBytes());
        // QA 11/19: reading the phone's JPEGs with ImageIO took good frames for blank ones (the short stuttered at half its frames). A blank frame
        // is one colour, so its JPEG is tiny next to the real frames of the same burst: it is told by size, without decoding anything.
        long[] sizes = all.stream().mapToLong(b -> b.length).sorted().toArray();
        long median = sizes.length == 0 ? 0 : sizes[sizes.length / 2];
        List<byte[]> good = all.stream().filter(b -> !blankBySize(b.length, median)).toList();
        if (!good.isEmpty() && good.size() < all.size()) log.info("short step {}: left out {} blank (green) frames of {}", step, all.size() - good.size(), all.size());
        List<byte[]> use = good.isEmpty() ? all : good;
        for (int j = 0; j < use.size(); j++) {
            byte[] bytes = use.get(j);
            String mime = PublishFiles.photo(bytes);
            String e = switch (mime) { case "image/jpeg" -> "jpg"; case "image/png" -> "png"; default -> null; };
            if (e == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be JPEG or PNG files");
            int[] sz = size(bytes);
            if (sz == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo could not be read");
            if (ext == null) { ext = e; size = sz; }
            else if (!ext.equals(e) || size[0] != sz[0] || size[1] != sz[1])
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the frames of one step must be the same kind and size");
            Files.write(dir.resolve(String.format("s%d_%03d.%s", step, j, ext)), bytes);
        }
        return new Clip(String.format("s%d_%%03d.%s", step, ext), String.format("s%d_000.%s", step, ext), use.size(), !files.isEmpty() && files.get(0) instanceof Frame);
    }

    /** -950: a frame far smaller than the burst's usual frame is a one-colour (decoder-blank) picture */
    static boolean blankBySize(long bytes, long median) { return median > 0 && bytes * 4 < median; }

    /** -950: an even green picture, what an Android video decoder gives before it has drawn the frame (Y=U=V=0 → about RGB 0,135,0) */
    static boolean blankFrame(byte[] bytes) {
        try {
            java.awt.image.BufferedImage img = ImageIO.read(new ByteArrayInputStream(bytes));
            if (img == null) return false;
            // QA 11/19: a colour test alone also took out real frames (the short stuttered); a blank frame is ONE colour everywhere,
            // a real picture, even a dark pan, has texture. So: every sample green, and the samples (almost) all the same.
            int w = img.getWidth(), h = img.getHeight();
            int r0 = -1, g0 = -1, b0 = -1, spread = 0;
            for (int y = 0; y < 20; y++) for (int x = 0; x < 20; x++) {
                int rgb = img.getRGB((int) ((x + 0.5) * w / 20), (int) ((y + 0.5) * h / 20));
                int r = (rgb >> 16) & 255, g = (rgb >> 8) & 255, b = rgb & 255;
                if (r0 < 0) { r0 = r; g0 = g; b0 = b; }
                spread = Math.max(spread, Math.max(Math.abs(r - r0), Math.max(Math.abs(g - g0), Math.abs(b - b0))));
            }
            return spread <= 12;   // one colour everywhere (green as ffmpeg reads it; ImageIO may read the colour differently)
        } catch (Exception e) { return false; }
    }

    static int[] size(byte[] bytes) {
        try (var in = ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
            var readers = ImageIO.getImageReaders(in);
            if (!readers.hasNext()) return null;
            var r = readers.next();
            try { r.setInput(in); return new int[] {r.getWidth(0), r.getHeight(0)}; } finally { r.dispose(); }
        } catch (Exception e) { return null; }
    }

    record Seg(Clip clip, String card, double seconds, boolean reverse) {}

    /** 만든 숏폼: MP4, 길이(초), 칸(0 = 첫 장면, 1..n = 단계, n+1 = 마무리)마다의 길이(초) */
    record Made(byte[] mp4, double seconds, List<Double> slots) {}

    // 말이 들어갈 때: 칸 시작 0.10 초 뒤에 말하고 0.15 초 여유를 둔다. 말은 어느 스타일에서도 빨리 감지 않는다(S15P31E109-962):
    // 칸보다 길면 그 칸을 늘리고(최대 STRETCH), 마무리 칸은 마지막 말 뒤에 END_REST 만큼 더 쉰다.
    static final double LEAD = 0.10, TAIL = 0.15;
    /**
     * -950, every look since -962: how much longer a slot may get for its line, and the quiet kept after the last word of the closing slot.
     * The footage cut from the original covers both ({@link #longestSlot}); the phone's own frames are stretched over the slot.
     */
    static final double STRETCH = 1.5, END_REST = 0.5;

    /** -962: the longest any slot of a look (step seconds) can get. The opening and the closing slot show the last step's footage, so that footage must cover them too. */
    static double longestSlot(double step) { return Math.max(step + STRETCH, Math.max(TITLE + STRETCH, END + STRETCH + END_REST)); }

    /** slot: seconds of the slots (0 = opening, 1..n = steps, n+1 = closing); lineAt: second of the short at which the line of a slot starts, -1 for a slot without one */
    record Pace(double[] slot, double[] lineAt) {}

    /**
     * -962 (measured on a retro short, 11/20: lines at 1.2x and long ones sped up another 1.25x, the video ended 0.23 s after the last word):
     * how long every slot is and when its line starts.
     * Same for every look. A line is never sped up: one longer than its slot makes the slot longer, by at most {@link #STRETCH}; the closing slot keeps
     * {@link #END_REST} after the last word. A line that still does not fit (an extremely long step name) starts after the line before it ended
     * instead of talking over it. Pure arithmetic (no ffmpeg), so it is tested on its own.
     */
    static Pace pace(Look look, int n, Map<Integer, ShortVoice.Take> said) {
        double[] slot = new double[n + 2], lineAt = new double[n + 2];
        double begin = 0, free = 0;   // begin: where this slot starts; free: where the line before it ended
        for (int k = 0; k < slot.length; k++) {
            boolean closing = k == slot.length - 1;
            slot[k] = k == 0 ? TITLE : closing ? END : look.step();
            lineAt[k] = -1;
            ShortVoice.Take t = said.get(k);
            if (t != null) {
                double start = Math.max(begin + LEAD, free);
                double need = start + t.seconds() + (closing ? END_REST : TAIL) - begin;   // the slot that holds the line and what must follow it
                slot[k] = Math.max(slot[k], Math.min(slot[k] + STRETCH + (closing ? END_REST : 0), need));
                lineAt[k] = start;
                free = start + t.seconds();
            }
            begin += slot[k];
        }
        return new Pace(slot, lineAt);
    }

    byte[] make(Path dir, Plan p) throws Exception { return compose(dir, p, ShortVoice.Narration.none("off")).mp4(); }

    /** ffmpeg 에 넘길 명령(작업 폴더에서 실행), 숏폼의 길이(초), 칸마다의 길이(초) */
    record Prepared(List<String> cmd, double seconds, List<Double> slots) {}

    /** ffmpeg 가 0 이 아닌 값으로 끝났다(그림·소리 그래프를 못 만듦). 사진·요청이 잘못된 경우(415·422)와 구별해서 소리 없이 다시 해 볼 수 있게 한다. */
    static final class FfmpegFailed extends ResponseStatusException {
        FfmpegFailed() { super(HttpStatus.UNPROCESSABLE_CONTENT, "could not make the short from these frames"); }
    }

    /** 만든 숏폼과, 실제로 쓴 해설(소리 섞기가 실패해 무음으로 다시 만들었으면 상태 "error", 말 없음) */
    record Outcome(Made made, ShortVoice.Narration narration) {}

    /**
     * 말을 넣어 만들다가 ffmpeg 가 실패하면(말 소리 그래프가 그 ffmpeg 버전에서 안 돌 때 등) 말 없이 한 번 더 만든다: 숏폼은 늘 나와야 한다.
     * 시간 초과는 다시 하지 않는다(3분을 또 기다리지 않게).
     */
    Outcome composeSafely(Path dir, Plan p, ShortVoice.Narration nar) throws Exception {
        try {
            return new Outcome(compose(dir, p, nar), nar);
        } catch (FfmpegFailed e) {
            if (!nar.spoken()) throw e;
            log.warn("short render with the voice failed; making it silent");
            var quiet = ShortVoice.Narration.none("error");
            return new Outcome(compose(dir, p, quiet), quiet);
        }
    }

    /** 만들고 ffmpeg 로 돌린다. 시간 제한 3분. */
    Made compose(Path dir, Plan p, ShortVoice.Narration nar) throws Exception {
        Prepared pr = prepare(dir, p, nar);
        // S15P31E109-558: ffmpeg's output goes to a file and only the wait has the time limit. Reading its pipe to the end first made a
        // hung ffmpeg block this thread (and its render slot) forever, so the 3 minutes were never looked at.
        Exec.Done ran = run(pr.cmd(), dir);
        if (ran.timedOut()) throw new IllegalStateException("ffmpeg timed out");
        if (ran.exit() != 0) {
            String out = ran.tail();
            log.warn("short render failed: {}", out.length() > 800 ? out.substring(out.length() - 800) : out);
            throw new FfmpegFailed();
        }
        return new Made(Files.readAllBytes(dir.resolve("out.mp4")), pr.seconds(), pr.slots());
    }

    /** one run of the prepared command in the render's folder (its output goes to ffmpeg.log there); tests replace it with a program that hangs */
    Exec.Done run(List<String> cmd, Path dir) throws Exception {
        return Exec.run(cmd, dir, dir.resolve("ffmpeg.log"), ffmpegSeconds);
    }

    /**
     * 첫 장면(마지막 단계의 장면 위) → 단계마다 → 마무리(마지막 단계 장면을 거꾸로). 칸(0 = 첫 장면, 1..n = 단계, n+1 = 마무리)마다
     * 스타일의 속도로 정해진 길이가 있고, 그 칸의 말이 더 길면 말이 끝날 때까지 칸을 늘린다(말을 빠르게 하지 않는다, {@link #pace}).
     * 소리는 무음 바탕에 말을 칸 시작에 맞춰 얹는다.
     * 장면·카드·말 파일을 dir 에 쓰고 명령만 돌려준다(돌리는 일은 compose).
     */
    Prepared prepare(Path dir, Plan p, ShortVoice.Narration nar) throws Exception {
        int n = p.labels().size();
        Look look = p.look();
        List<Clip> clips = new ArrayList<>();
        for (int i = 0; i < n; i++) clips.add(store(dir, i, p.clips().get(i)));
        ImageIO.write(titleCard(p.dish(), n, p.minutes(), look, p.hook(), p.labels(), p.facts(), p.mark()), "png", dir.resolve("c_title.png").toFile());
        for (int i = 0; i < n; i++) ImageIO.write(stepCard(i, p.labels(), look, p.minutes(), p.dish(), p.facts(), p.mark()), "png", dir.resolve("c" + i + ".png").toFile());
        ImageIO.write(endCard(p.dish(), p.mark(), look, p.cta(), n, p.minutes(), p.facts()), "png", dir.resolve("c_end.png").toFile());

        java.util.Map<Integer, ShortVoice.Take> said = new java.util.HashMap<>();
        for (ShortVoice.Take t : nar.takes()) if (t.slot() >= 0 && t.slot() < n + 2) said.put(t.slot(), t);
        // -962: the lengths and line starts come from pace(): the same for every look, no line is ever sped up (-950's sticker rule had slipped back into
        // the old speed-up for the steps in the middle, see ShortPaceTest)
        Pace pace = pace(look, n, said);
        double[] slot = pace.slot();
        double tot = 0;
        for (double v : slot) tot += v;
        // frames of every slot: the end of each slot is the running time rounded to a whole frame, so the picture never drifts from the
        // spoken lines (which start at the slot starts) and the progress bar, however many steps there are
        long[] frames = new long[slot.length];
        double upto = 0; long done = 0;
        for (int k = 0; k < slot.length; k++) { upto += slot[k]; frames[k] = Math.max(1, Math.round(upto * 30) - done); done += frames[k]; }

        List<Seg> segs = new ArrayList<>();
        segs.add(new Seg(clips.get(n - 1), "c_title.png", slot[0], false));
        for (int i = 0; i < n; i++) segs.add(new Seg(clips.get(i), "c" + i + ".png", slot[i + 1], false));
        segs.add(new Seg(clips.get(n - 1), "c_end.png", slot[n + 1], true));
        Box box = look.area();

        List<String> cmd = new ArrayList<>(List.of(ffmpeg, "-v", "error", "-y"));
        StringBuilder fc = new StringBuilder();
        for (int k = 0; k < segs.size(); k++) {
            Seg sg = segs.get(k);
            String d = String.format(Locale.ROOT, "%.3f", sg.seconds());
            boolean moving = sg.clip().frames() >= 2;
            if (moving) cmd.addAll(List.of("-framerate", sg.clip().real() ? "30" : rate(sg.clip().frames(), sg.seconds()), "-start_number", "0", "-i", sg.clip().pattern()));
            else cmd.addAll(List.of("-loop", "1", "-framerate", "30", "-t", d, "-i", sg.clip().first()));
            cmd.addAll(List.of("-loop", "1", "-framerate", "30", "-t", d, "-i", sg.card()));
            int pi = 2 * k, ci = 2 * k + 1;
            String fit = "scale=" + box.w() + ":" + box.h() + ":force_original_aspect_ratio=increase,crop=" + box.w() + ":" + box.h();
            fc.append("[").append(pi).append(":v]").append(fit);
            if (moving) {
                // 단계 장면: 프레임 사이를 섞어(blend) 30 fps 로 부드럽게. 마무리는 거꾸로 틀어 첫 장면과 같은 움직임이 반복되지 않게.
                if (sg.reverse()) fc.append(",reverse");
                fc.append(",setsar=1,fps=30");   // -531: real frames only (repeated to 30 fps); blending sparse frames left a see-through double of every moving thing
            } else {
                // 사진 한 장: 천천히 6 % 커진다 (옛 앱, 장면을 못 뽑은 단계)
                fc.append(",zoompan=z='1+0.06*on/").append(Math.round(sg.seconds() * 30)).append("':d=1:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s=")
                  .append(box.w()).append("x").append(box.h()).append(":fps=30,setsar=1");
            }
            if (look.box() != null) fc.append(",pad=").append(W).append(":").append(H).append(":").append(box.x()).append(":").append(box.y()).append(":color=black");
            fc.append("[fg").append(k).append("];");
            fc.append("[fg").append(k).append("][").append(ci).append(":v]overlay=0:0,fps=30,format=yuv420p,setsar=1")
              .append(",tpad=stop_mode=clone:stop_duration=0.3,trim=end_frame=").append(frames[k]).append(",setpts=PTS-STARTPTS[v").append(k).append("];");
        }
        for (int k = 0; k < segs.size(); k++) fc.append("[v").append(k).append("]");
        // the JPEG frames are full range (0..255); the picture goes out in the usual TV range (16..235) so every player shows the same colours
        // -531: up to 1080x1920 with a sharp (lanczos) scaler and a light unsharp, so detail survives the platforms' own re-encode
        fc.append("concat=n=").append(segs.size()).append(":v=1:a=0,scale=").append(OUT_W).append(":").append(OUT_H)
          .append(":flags=lanczos,unsharp=5:5:0.5:5:5:0,scale=in_range=full:out_range=tv,format=yuv420p");
        if (look.bar() != null) {
            int bh = look.barH() * OUT_H / H;   // the bar is drawn after the scale-up (-531)
            fc.append(",drawbox=x=0:y=0:w=iw:h=").append(bh).append(":color=white@0.3:t=fill")
              .append(",drawbox=x=0:y=0:w='iw*t/").append(String.format(Locale.ROOT, "%.3f", tot)).append("':h=").append(bh)
              .append(":color=0x").append(String.format("%02X%02X%02X", look.bar().getRed(), look.bar().getGreen(), look.bar().getBlue())).append(":t=fill");
        }
        fc.append("[v];");

        // sound: the silent bed, plus each spoken line delayed to its start (pace) and mixed in (no mixing gain: the lines never overlap).
        // -962: there is no atempo here on purpose; a line plays at the pace it was spoken, the slot is what gives way
        int audioAt = 2 * segs.size();
        cmd.addAll(audioInput(tot));
        StringBuilder mix = new StringBuilder();
        int voices = 0;
        for (int k = 0; k < slot.length; k++) {
            ShortVoice.Take t = said.get(k);
            if (t != null) {
                Files.write(dir.resolve("v" + k + ".wav"), t.wav());
                cmd.addAll(List.of("-i", "v" + k + ".wav"));
                fc.append("[").append(audioAt + 1 + voices).append(":a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo")
                  .append(",adelay=").append(Math.round(pace.lineAt()[k] * 1000)).append(":all=1[av").append(k).append("];");
                mix.append("[av").append(k).append("]");
                voices++;
            }
        }
        String audioMap;
        if (voices == 0) audioMap = audioAt + ":a";
        else {
            fc.append("[").append(audioAt).append(":a]").append(mix).append("amix=inputs=").append(voices + 1)
              .append(":duration=first:normalize=0:dropout_transition=0,alimiter=limit=0.97[aout];");
            audioMap = "[aout]";
        }
        String graph = fc.toString();
        if (graph.endsWith(";")) graph = graph.substring(0, graph.length() - 1);
        cmd.addAll(List.of("-filter_complex", graph, "-map", "[v]", "-map", audioMap,
            "-c:v", "libx264", "-preset", preset, "-crf", crf, "-profile:v", "high", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", voices == 0 ? "64k" : "96k",
            "-shortest", "-movflags", "+faststart", "out.mp4"));
        return new Prepared(cmd, tot, java.util.Arrays.stream(slot).boxed().toList());
    }

    // ---------- cards (720x1280, transparent, drawn over the footage or the playing video) ----------

    // the shorter signatures (no mark flag, no facts) draw the cards without the 쿠킹테이블 brand text, the way the Instagram story card asks for them
    BufferedImage titleCard(String dish, int n, int minutes, Look look, String hook, List<String> labels) { return titleCard(dish, n, minutes, look, hook, labels, Facts.NONE, false); }
    BufferedImage titleCard(String dish, int n, int minutes, Look look, String hook, List<String> labels, Facts f) { return titleCard(dish, n, minutes, look, hook, labels, f, false); }
    BufferedImage titleCard(String dish, int n, int minutes, Look look, String hook, List<String> labels, Facts f, boolean mark) {
        return looks.title(look, dish, n, minutes, hook == null ? "" : hook, labels, f, mark);
    }

    BufferedImage stepCard(int i, List<String> labels, Look look, int minutes) { return stepCard(i, labels, look, minutes, "", Facts.NONE, false); }
    BufferedImage stepCard(int i, List<String> labels, Look look, int minutes, String dish, Facts f) { return stepCard(i, labels, look, minutes, dish, f, false); }
    BufferedImage stepCard(int i, List<String> labels, Look look, int minutes, String dish, Facts f, boolean mark) { return looks.step(look, i, labels, minutes, f, dish, mark); }

    BufferedImage endCard(String dish, boolean mark, Look look, String cta) { return endCard(dish, mark, look, cta, 1, 1, Facts.NONE); }
    BufferedImage endCard(String dish, boolean mark, Look look, String cta, int n, int minutes, Facts f) { return looks.end(look, dish, mark, cta, n, minutes, f); }

    // every card for one short, in play order: opening, each step, ending
    List<BufferedImage> cards(String dish, int minutes, List<String> labels, boolean mark, Look look, String hook, String cta) {
        return cards(dish, minutes, labels, mark, look, hook, cta, Facts.NONE);
    }
    List<BufferedImage> cards(String dish, int minutes, List<String> labels, boolean mark, Look look, String hook, String cta, Facts f) {
        List<BufferedImage> out = new ArrayList<>();
        out.add(titleCard(dish, labels.size(), minutes, look, hook, labels, f, mark));
        for (int i = 0; i < labels.size(); i++) out.add(stepCard(i, labels, look, minutes, dish, f, mark));
        out.add(endCard(dish, mark, look, cta, labels.size(), minutes, f));
        return out;
    }

    // -531: a one-letter word stays with the word before it ("4분 컷", not "4분" / "컷")
    static List<String> words(String text) {
        List<String> out = new ArrayList<>();
        for (String w : text.trim().split(" +")) {
            if (w.isEmpty()) continue;
            if (w.codePointCount(0, w.length()) == 1 && !out.isEmpty()) out.set(out.size() - 1, out.get(out.size() - 1) + " " + w);
            else out.add(w);
        }
        return out;
    }
    static List<String> wrap(FontMetrics fm, String text, int maxW) {
        List<String> lines = new ArrayList<>();
        String line = "";
        for (String w : words(text)) {
            String t = line.isEmpty() ? w : line + " " + w;
            if (fm.stringWidth(t) > maxW && !line.isEmpty()) { lines.add(line); line = w; } else line = t;
        }
        if (!line.isEmpty()) lines.add(line);
        return lines;
    }
    static List<String> lines(Graphics2D g, String text, int maxW, int max) {
        List<String> l = wrap(g.getFontMetrics(), text, maxW);
        return l.subList(0, Math.min(max, l.size()));
    }
}
