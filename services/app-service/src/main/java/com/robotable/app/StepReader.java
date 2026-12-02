package com.robotable.app;

import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.Timestamp;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import javax.imageio.ImageIO;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowCallbackHandler;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import com.anthropic.client.AnthropicClient;
import com.anthropic.client.okhttp.AnthropicOkHttpClient;
import com.anthropic.models.messages.Base64ImageSource;
import com.anthropic.models.messages.ContentBlockParam;
import com.anthropic.models.messages.Message;
import com.anthropic.models.messages.MessageCreateParams;
import com.anthropic.models.messages.OutputConfig;

/**
 * 판독 단계 서빙 (S15P31E109-457, 장효준 11-05 결정: Claude Sonnet 먼저). The app sends one frame every 3 seconds; the
 * server puts 12 frames on one sheet with their second written in yellow (the same sheets as the agy benchmark,
 * S15P31E109-432/433), attaches the sheets to Claude and asks, with the 402 prompts:
 * <ol><li>read: what each frame shows {t, verb, object, desc}</li>
 *     <li>recipe: group that log into recipe steps (skipped when the reading came back empty: the model would invent steps)</li>
 *     <li>ko: short Korean captions for the steps</li></ol>
 * The app's lib/readsteps.ts turns the answer into steps or falls back to the plain split.
 * Model ids: the agy benchmark asked for "claude-sonnet-5-5-medium"; here the API gets model "claude-sonnet-5-5" with
 * output_config.effort "medium". Off unless READ_ENABLED=true and an API key is set; every call's real usage goes to
 * read_usage, and per-user and total daily caps stop spending until the team sets a cost limit.
 * <p>S15P31E109-554 (진미리): someone who has not logged in can read a video too, under /read/guest/*. No account: the
 * reading is kept with guest_key (HMAC of the app's random device id) and guest_ip (HMAC of the client address nginx
 * puts in X-Real-IP), keyed with READ_GUEST_SALT. A guest gets READ_GUEST_PER_DAY readings a day per device,
 * READ_GUEST_PER_IP_DAY per address and READ_GUEST_TOTAL_DAY for all guests together, inside the service's
 * READ_TOTAL_DAY, counted inside the same reservation lock as members (558). A refused reading answers 429
 * {"error": code} so the app can say what to do (log in for more).
 */
@RestController
@RequestMapping("/api/app/v1/read")
class StepReader {
    private static final Logger log = LoggerFactory.getLogger(StepReader.class);
    static final int EVERY = 3, PER_SHEET = 12, TILE_W = 448;
    // S15P31E109-468: a video longer than 160 frames x 3 s is read with a wider gap (6, 9 or 12 s) so the frame count, and so
    // the cost, stays the same; cooking often takes longer than 8 minutes. S15P31E109-779: people film 20 to 60 minutes, so the
    // limit (READ_MAX_FRAMES) is 320 frames: at the widest gap, 12 s, that covers 64 minutes (the app asks for 12 s past 32 minutes).
    // The model sees 12 frames to a sheet, so 320 frames are 27 pictures in one request (the API takes 600; see LongVideoReadIntegrationTest).
    static final int MAX_EVERY = 12;

    /** one model call: the answer text and its usage; a test can stand in for Claude */
    interface Model {
        Answer ask(List<byte[]> images, String prompt) throws Exception;
    }
    /** model: the model that actually answered (the API's reply), not the one asked for; null when unknown */
    record Answer(String text, long input, long output, long cacheRead, String model) {
        Answer(String text, long input, long output, long cacheRead) { this(text, input, output, cacheRead, null); }
    }
    // S15P31E109-526: the prompt set by name, and the hash of the four files actually sent (changes when a file changes)
    static final String PROMPT_VERSION = "402-v4f-e3";
    /**
     * S15P31E109-938: the dish name a person types is shown in their records but never goes into a model prompt. A person may write a
     * different name on purpose, and the reading, the recipe lines and their Korean captions must come from the video alone. The Korean
     * caption prompt keeps its {DISH} slot (so its text and prompt_sha256 stay as they are) and always gets "unknown", as the original
     * upload path (AnalysisOriginalProcessor) already did.
     */
    static final String DISH_UNKNOWN = "unknown";
    // V25: the served model has no adapter. A model served with a trained add-on file names that file here, and build_id changes with it
    static final String ADAPTER = "none";

    private final JdbcTemplate db;
    private final AppApi app;
    private final TransactionTemplate tx;   // null without Spring (unit tests that never reach the reservation)
    private final JsonMapper json = JsonMapper.builder().build();
    // S15P31E109-900: when this process began; readings reserved before it were left by an earlier process (closeAbandoned)
    private final Timestamp startedAt = new Timestamp(System.currentTimeMillis());
    private final boolean enabled, openaiBackend;
    private final String model, effort, adapter;
    private final int maxFrames, sampleEvery, perUserDay, totalDay, guestPerDay, guestPerIpDay, guestTotalDay;
    private final byte[] guestSalt;
    private Model client;
    final String lean, read, recipe, ko, promptSha256, buildId;

    /** the reader without guest reading (tests that only need the prompts and parsing) */
    StepReader(JdbcTemplate db, AppApi app, PlatformTransactionManager txm, boolean enabled, String key, String model, String effort,
               int maxFrames, int perUserDay, int totalDay) throws Exception {
        this(db, app, txm, enabled, key, model, effort, maxFrames, perUserDay, totalDay, 0, 0, 0, "");
    }

    StepReader(JdbcTemplate db, AppApi app, PlatformTransactionManager txm,
               @Value("${READ_ENABLED:false}") boolean enabled, @Value("${ANTHROPIC_API_KEY:}") String key,
               @Value("${READ_MODEL:claude-sonnet-5-5}") String model, @Value("${READ_EFFORT:medium}") String effort,
               @Value("${READ_MAX_FRAMES:320}") int maxFrames, @Value("${READ_PER_USER_DAY:1000000}") int perUserDay,
               @Value("${READ_TOTAL_DAY:1000000}") int totalDay,
               @Value("${READ_GUEST_PER_DAY:1}") int guestPerDay, @Value("${READ_GUEST_PER_IP_DAY:3}") int guestPerIpDay,
               @Value("${READ_GUEST_TOTAL_DAY:5}") int guestTotalDay, @Value("${READ_GUEST_SALT:}") String guestSalt) throws Exception {
        this(db, app, txm, enabled, key, model, effort, maxFrames, perUserDay, totalDay, guestPerDay, guestPerIpDay, guestTotalDay, guestSalt, "anthropic", "", "", "none", 1, 192);
    }

    StepReader(JdbcTemplate db, AppApi app, PlatformTransactionManager txm,
               @Value("${READ_ENABLED:false}") boolean enabled, @Value("${ANTHROPIC_API_KEY:}") String key,
               @Value("${READ_MODEL:claude-sonnet-5-5}") String model, @Value("${READ_EFFORT:medium}") String effort,
               @Value("${READ_MAX_FRAMES:320}") int maxFrames, @Value("${READ_PER_USER_DAY:1000000}") int perUserDay,
               @Value("${READ_TOTAL_DAY:1000000}") int totalDay, @Value("${READ_GUEST_PER_DAY:1}") int guestPerDay,
               @Value("${READ_GUEST_PER_IP_DAY:3}") int guestPerIpDay, @Value("${READ_GUEST_TOTAL_DAY:5}") int guestTotalDay,
               @Value("${READ_GUEST_SALT:}") String guestSalt, @Value("${READ_BACKEND:anthropic}") String backend,
               @Value("${READ_BASE_URL:}") String baseUrl, @Value("${READ_API_KEY:}") String openaiKey,
               @Value("${READ_ADAPTER:none}") String adapter, @Value("${READ_OPENAI_EVERY:1}") int openaiEvery,
               @Value("${READ_OPENAI_MAX_FRAMES:3600}") int openaiMaxFrames) throws Exception {
        this(db, app, txm, enabled, key, model, effort, maxFrames, perUserDay, totalDay, guestPerDay, guestPerIpDay, guestTotalDay,
            guestSalt, backend, baseUrl, openaiKey, adapter, openaiEvery, openaiMaxFrames, 1800, 48000);
    }

    @org.springframework.beans.factory.annotation.Autowired
    StepReader(JdbcTemplate db, AppApi app, PlatformTransactionManager txm,
               @Value("${READ_ENABLED:false}") boolean enabled, @Value("${ANTHROPIC_API_KEY:}") String key,
               @Value("${READ_MODEL:claude-sonnet-5-5}") String model, @Value("${READ_EFFORT:medium}") String effort,
               @Value("${READ_MAX_FRAMES:320}") int maxFrames, @Value("${READ_PER_USER_DAY:1000000}") int perUserDay,
               @Value("${READ_TOTAL_DAY:1000000}") int totalDay, @Value("${READ_GUEST_PER_DAY:1}") int guestPerDay,
               @Value("${READ_GUEST_PER_IP_DAY:3}") int guestPerIpDay, @Value("${READ_GUEST_TOTAL_DAY:5}") int guestTotalDay,
               @Value("${READ_GUEST_SALT:}") String guestSalt, @Value("${READ_BACKEND:anthropic}") String backend,
               @Value("${READ_BASE_URL:}") String baseUrl, @Value("${READ_API_KEY:}") String openaiKey,
               @Value("${READ_ADAPTER:none}") String adapter, @Value("${READ_OPENAI_EVERY:1}") int openaiEvery,
               @Value("${READ_OPENAI_MAX_FRAMES:3600}") int openaiMaxFrames,
               @Value("${READ_OPENAI_TIMEOUT_S:1800}") int openaiTimeoutSeconds,
               @Value("${READ_OPENAI_MAX_TOKENS:48000}") int openaiMaxTokens) throws Exception {
        if (!backend.equals("anthropic") && !backend.equals("openai")) throw new IllegalArgumentException("READ_BACKEND는 anthropic 또는 openai여야 합니다");
        this.db = db; this.app = app; this.model = model; this.effort = effort;
        this.openaiBackend = backend.equals("openai");
        this.adapter = openaiBackend ? (adapter.equals("none") ? "unknown" : adapter) : ADAPTER;
        this.tx = txm == null ? null : new TransactionTemplate(txm);
        if (!List.of(1, 3, 6, 9, 12).contains(openaiEvery) || openaiMaxFrames < 1 || openaiMaxFrames > 3600) throw new IllegalArgumentException("포드 사진 간격은 1·3·6·9·12초, 최대 사진 수는 1~3600장이어야 합니다");
        OpenAiCompatModel.validateSettings(java.time.Duration.ofSeconds(openaiTimeoutSeconds), openaiMaxTokens);
        this.sampleEvery = backend.equals("openai") ? openaiEvery : EVERY;
        this.maxFrames = backend.equals("openai") ? openaiMaxFrames : maxFrames; this.perUserDay = perUserDay; this.totalDay = totalDay;
        this.guestPerDay = guestPerDay; this.guestPerIpDay = guestPerIpDay; this.guestTotalDay = guestTotalDay;
        this.enabled = enabled && (backend.equals("openai") ? !baseUrl.isBlank() && !openaiKey.isBlank() && !model.isBlank() : !key.isBlank());
        if (guestSalt.isBlank()) {
            // no salt set: a fresh one per start. The hashes still cannot be turned back into an address, but the guest
            // counts start again after a restart. Set READ_GUEST_SALT on the server to keep them.
            byte[] r = new byte[32];
            new java.security.SecureRandom().nextBytes(r);
            this.guestSalt = r;
            if (this.enabled && guestPerDay > 0) log.warn("READ_GUEST_SALT is not set; guest reading counts reset when the service restarts");
        } else this.guestSalt = guestSalt.getBytes(StandardCharsets.UTF_8);
        lean = res("lean_instructions.txt").strip(); read = res("prompt_v4f_e3.txt"); recipe = res("prompt_recipe.txt"); ko = res("prompt_ko.txt");
        promptSha256 = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
            .digest(String.join("\u0000", lean, read, recipe, ko).getBytes(StandardCharsets.UTF_8)));
        // V25: one value for "which build made this": changes when the model, effort, adapter, prompts or picture size change
        buildId = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
            .digest((String.join("\u0000", model, effort, this.adapter, promptSha256, String.valueOf(TILE_W)) + (backend.equals("openai") ? "\u0000openai" : "")).getBytes(StandardCharsets.UTF_8))).substring(0, 16);
        if (this.enabled) {
            if (backend.equals("openai")) client = new OpenAiCompatModel(baseUrl, openaiKey, model, java.time.Duration.ofSeconds(openaiTimeoutSeconds), openaiMaxTokens);
            else {
                AnthropicClient c = AnthropicOkHttpClient.builder().apiKey(key).build();
                client = (images, prompt) -> claude(c, images, prompt);
            }
        }
    }

    static Model openai(String baseUrl, String key, String model) {
        return new OpenAiCompatModel(baseUrl, key, model);
    }

    static String res(String name) throws Exception {
        try (InputStream in = StepReader.class.getResourceAsStream("/read/" + name)) { return new String(in.readAllBytes(), StandardCharsets.UTF_8); }
    }

    void useModel(Model m) { this.client = m; }   // tests

    Answer claude(AnthropicClient c, List<byte[]> images, String prompt) {
        List<ContentBlockParam> blocks = new ArrayList<>();
        for (byte[] im : images)
            blocks.add(ContentBlockParam.ofImage(Base64ImageSource.builder().data(Base64.getEncoder().encodeToString(im)).mediaType(Base64ImageSource.MediaType.IMAGE_JPEG).build()));
        blocks.add(ContentBlockParam.ofText(prompt));
        MessageCreateParams p = MessageCreateParams.builder().model(model).maxTokens(32000L)
            .outputConfig(OutputConfig.builder().effort(OutputConfig.Effort.of(effort)).build())
            .addUserMessageOfContentBlockParams(blocks).build();
        Message m = c.messages().create(p);
        StringBuilder text = new StringBuilder();
        m.content().forEach(b -> b.text().ifPresent(t -> text.append(t.text())));
        if (m.stopReason().map(r -> r.toString().equals("refusal")).orElse(false)) text.setLength(0);
        return new Answer(text.toString(), m.usage().inputTokens(), m.usage().outputTokens(), m.usage().cacheReadInputTokens().orElse(0L), m.model().asString());
    }

    /** a refused reading: 429 with a code the app turns into words (-554) */
    static class Limit extends RuntimeException {
        final String code;
        Limit(String code) { super(code, null, false, false); this.code = code; }
    }
    @ExceptionHandler(Limit.class)
    ResponseEntity<Map<String, Object>> limited(Limit l) {
        return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS).body(Map.of("error", l.code, "member_per_day", perUserDay, "guest_per_day", guestPerDay));
    }

    /** whose reading it is: a member (user) or a guest (keyed hashes of the device id and address) */
    record Who(UUID user, String guestKey, String guestIp) {
        boolean guest() { return user == null; }
    }

    @GetMapping("/status")
    Map<String, Object> status(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        return Map.of("available", enabled && client != null, "left_today", Math.max(0, Math.min(perUserDay - usedToday(user), totalDay - usedAll())),
            "model", model, "per_day", perUserDay, "sample_every", sampleEvery, "max_frames", maxFrames);
    }

    int usedToday(UUID user) { return count("user_id = ?", user); }
    int usedAll() { return count("TRUE"); }
    private int count(String where, Object... args) {
        Integer n = db.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE " + where
            + " AND stage = 'read' AND created_at > date_trunc('day', now())", Integer.class, args);
        return n == null ? 0 : n;
    }

    /** 429 when this person (or guest), or the whole service, has used today's readings. A reading counts from the moment it is accepted (see reserve). */
    void checkLimits(Who who) {
        if (!who.guest() && usedToday(who.user()) >= perUserDay) throw new Limit("user_daily_limit");
        if (usedAll() >= totalDay) throw new Limit("service_daily_limit");
        if (who.guest() && guestLeft(who.guestKey(), who.guestIp()) <= 0) throw new Limit("guest_daily_limit");
    }

    // ---------- guests (-554) ----------
    /** who the guest is: the keyed hash of the app's device id (16-64 of [A-Za-z0-9-]); no id = 400 */
    String guestKey(String id) {
        if (id == null || !id.matches("[A-Za-z0-9-]{16,64}")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "X-Guest-Id is 16-64 letters, digits or -");
        return salted("g:" + id);
    }
    String guestIp(String ip) { return ip == null || ip.isBlank() ? null : salted("ip:" + ip.strip()); }
    String salted(String v) {
        try {
            javax.crypto.Mac m = javax.crypto.Mac.getInstance("HmacSHA256");
            m.init(new javax.crypto.spec.SecretKeySpec(guestSalt, "HmacSHA256"));
            return HexFormat.of().formatHex(m.doFinal(v.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) { throw new IllegalStateException(e); }
    }
    /** readings left today for this guest: the smallest of device, address, all guests and the whole service */
    int guestLeft(String key, String ip) {
        int left = Math.min(guestPerDay - count("guest_key = ?", key), guestTotalDay - count("guest_key IS NOT NULL"));
        if (ip != null) left = Math.min(left, guestPerIpDay - count("guest_ip = ?", ip));
        return Math.max(0, Math.min(left, totalDay - usedAll()));
    }

    @GetMapping("/guest/status")
    Map<String, Object> guestStatus(@RequestHeader(name = "X-Guest-Id", required = false) String id,
                                    @RequestHeader(name = "X-Real-IP", required = false) String ip) {
        return Map.of("available", enabled && client != null && guestPerDay > 0, "left_today", guestLeft(guestKey(id), guestIp(ip)),
            "model", model, "per_day", guestPerDay, "member_per_day", perUserDay, "sample_every", sampleEvery, "max_frames", maxFrames);
    }

    @PostMapping(value = "/guest/steps", consumes = "multipart/form-data")
    Map<String, Object> guestSteps(@RequestHeader(name = "X-Guest-Id", required = false) String id,
                                   @RequestHeader(name = "X-Real-IP", required = false) String ip,
                                   @RequestParam int seconds, @RequestParam(defaultValue = "") String dish,
                                   @RequestParam(name = "t") List<Integer> times, @RequestParam(name = "image") List<MultipartFile> frames,
                                   @RequestParam(defaultValue = "3") int every) throws Exception {
        Who who = new Who(null, guestKey(id), guestIp(ip));
        checkRequest(seconds, times, frames, every);
        if (guestPerDay <= 0) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "guest reading is off");
        // a guest has no record on the server: record_id stays empty. `dish` is still accepted from older apps but not read (S15P31E109-938)
        return readSteps(who, null, seconds, times, frames, every);
    }

    void checkRequest(int seconds, List<Integer> times, List<MultipartFile> frames, int every) {
        if (!enabled || client == null) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "step reading is off");
        if (every < sampleEvery || every > MAX_EVERY || every % sampleEvery != 0 || (openaiBackend && every != sampleEvery))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "invalid frame sampling interval");
        if (times.isEmpty() || times.size() != frames.size() || frames.size() > maxFrames || seconds < 1 || seconds > maxFrames * every + every)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "one frame every " + every + " s, at most " + maxFrames + " frames");
    }

    /** the reading row and the usage row already taken for its first ("read") model call */
    record Held(UUID readId, long usageId) {}

    private static final long RESERVE_LOCK = 0x52454144L;   // "READ": a database lock key, taken only for the length of reserve()

    /**
     * S15P31E109-558: counts today's readings and takes a place in them in one short transaction, so requests that arrive together
     * cannot all pass the same count. Before, the usage row was written after Claude answered (a minute or more later): ten requests
     * from one person at once all saw "2 of 3 used" and all paid for a reading. The place is a read_usage row written now
     * (ok = false, error = 'reserved') that call() fills in with the real usage; a crash before that leaves it counted, which is the
     * safe side for a paid call (the same way the voice characters are reserved before the calls in ShortVoice).
     * The lock is one for everybody, not one per person, because the service-wide limit is a count over every person's rows.
     */
    Held reserve(Who who, String recordId, int seconds, int frames, int every) {
        return tx.execute(status -> {
            db.query("SELECT pg_advisory_xact_lock(?)", (RowCallbackHandler) rs -> { }, RESERVE_LOCK);   // released at commit or rollback
            checkLimits(who);   // inside the lock: the rows of the readings accepted a moment ago are visible now
            UUID readId = UUID.randomUUID();
            db.update("INSERT INTO app_service.step_read(id, user_id, guest_key, record_client_id, requested_model, effort, prompt_version, prompt_sha256, seconds, frames, every_s, adapter, frame_width_px, build_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                readId, who.user(), who.guestKey(), recordId, model, effort, PROMPT_VERSION, promptSha256, seconds, frames, every, adapter, TILE_W, buildId);
            Long usage = db.queryForObject("""
                INSERT INTO app_service.read_usage(user_id, guest_key, guest_ip, record_id, stage, model, effort, ok, error, read_id)
                VALUES (?, ?, ?, ?, 'read', ?, ?, false, 'reserved', ?) RETURNING id""", Long.class, who.user(), who.guestKey(), who.guestIp(), recordId, model, effort, readId);
            return new Held(readId, usage);
        });
    }

    @PostMapping(value = "/steps", consumes = "multipart/form-data")
    Map<String, Object> steps(@Caller.Owner String owner, @RequestParam int seconds, @RequestParam(defaultValue = "") String dish,
                              @RequestParam(name = "record_id", required = false) String recordId,
                              @RequestParam(name = "t") List<Integer> times, @RequestParam(name = "image") List<MultipartFile> frames,
                              @RequestParam(defaultValue = "3") int every) throws Exception {
        checkRequest(seconds, times, frames, every);
        // S15P31E109-938: `dish` is still accepted from older apps but not read; the name a person types never steers the reading
        return readSteps(new Who(app.userId(owner), null, null), recordId, seconds, times, frames, every);
    }

    /** the reading itself, for a member or a guest (-554): limits, photos, the reservation, then the three model calls */
    Map<String, Object> readSteps(Who who, String recordId, int seconds, List<Integer> times, List<MultipartFile> frames, int every) throws Exception {
        // a first look, so a person who is already at a limit is refused before any photo is decoded. It binds nothing: reserve() below is the
        // check that counts, because requests that arrive together all pass this one (S15P31E109-558)
        checkLimits(who);

        // S15P31E109-558: the photos are checked before any row is written. Checked after the reading row, a frame that could not be read
        // (415) left that row in "running" for good.
        // The Pod accepts at most sixteen sheet images in one request. Keep the
        // per-second timeline intact while reading long originals in bounded pieces.
        // S15P31E109-558 still holds for the pieces: every piece's photos are made into sheets before any row is written, so a frame that cannot
        // be read is refused (415) without leaving a reading row in "running".
        int chunkSize = openaiBackend ? PER_SHEET * 16 : frames.size();
        List<List<byte[]>> pieces = new ArrayList<>();
        for (int from = 0; from < frames.size(); from += chunkSize) {
            int to = Math.min(frames.size(), from + chunkSize);
            pieces.add(sheets(times.subList(from, to), frames.subList(from, to)));
        }
        // S15P31E109-526: one read_id for this reading, kept even when it fails; usage rows point at it.
        // S15P31E109-558: the reading row and the first usage row are written together, before the model is asked
        Held held = reserve(who, recordId, seconds, times.size(), every);
        // S15P31E109-900: from here the reading row is "running". Anything that ends the reading other than finish() (an interrupted
        // parallel piece, a database error while keeping the log, a bug) used to leave it "running" for good, and the dashboard showed it
        // as a reading in progress. It is now closed as unread before the error goes on to the caller.
        try {
            return readHeld(who, recordId, seconds, times, frames, every, pieces, chunkSize, held);
        } catch (Exception | Error e) {
            abandon(held.readId());
            throw e;
        }
    }

    /** the reading after its row is reserved; readSteps() closes the row if this ends with an error */
    Map<String, Object> readHeld(Who who, String recordId, int seconds, List<Integer> times, List<MultipartFile> frames, int every,
                                 List<List<byte[]>> pieces, int chunkSize, Held held) throws Exception {
        UUID readId = held.readId();
        String[] answered = new String[1];
        List<JsonNode> rows = new ArrayList<>();
        // S15P31E109-807: with READ_OPENAI_PARALLEL > 1 the pieces of a long original go to the Pod together. vLLM answers them side by
        // side, so a 21-minute video no longer waits for seven 6-minute answers one after another (request 81fe9044: 42 min 50 s). The
        // pieces then cannot see each other's rows, so the "earlier observations" context is left out; the rows are still joined in time order
        // and a piece that misses any of its seconds ends the reading as unread, exactly as the one-by-one loop does.
        int parallel = openaiBackend ? Math.min(openaiParallel, pieces.size()) : 1;
        List<JsonNode> labs = new ArrayList<>();
        if (parallel > 1) {
            java.util.concurrent.ExecutorService pool = java.util.concurrent.Executors.newFixedThreadPool(parallel);
            try {
                List<java.util.concurrent.Future<JsonNode>> answers = new ArrayList<>();
                for (int from = 0; from < frames.size(); from += chunkSize) {
                    int to = Math.min(frames.size(), from + chunkSize), at = from;
                    String prompt = chunkPrompt(times.subList(from, to), pieces.get(from / chunkSize).size(), "", every);
                    answers.add(pool.submit(() -> call(who, recordId, readId, answered, at == 0 ? "read" : "read_chunk",
                        pieces.get(at / chunkSize), prompt, at == 0 ? held.usageId() : null)));
                }
                for (var f : answers) labs.add(f.get());
            } finally { pool.shutdownNow(); }
        }
        for (int from = 0; from < frames.size(); from += chunkSize) {
            int to = Math.min(frames.size(), from + chunkSize);
            List<Integer> chunkTimes = times.subList(from, to);
            JsonNode lab;
            if (parallel > 1) lab = labs.get(from / chunkSize);
            else {
                String context = rows.isEmpty() ? "" : "Earlier observations from this same video, for continuity:\n"
                    + logText(rows.subList(Math.max(0, rows.size() - 48), rows.size()), seconds, every) + "\n\n";
                lab = call(who, recordId, readId, answered, from == 0 ? "read" : "read_chunk", pieces.get(from / chunkSize),
                    chunkPrompt(chunkTimes, pieces.get(from / chunkSize).size(), context, every), from == 0 ? held.usageId() : null);
            }
            java.util.Map<Integer, JsonNode> chunkRows = new java.util.HashMap<>();
            if (lab != null) lab.path("seconds").forEach(r -> {
                if (r.path("t").isIntegralNumber()) chunkRows.putIfAbsent(r.path("t").asInt(), r);
            });
            if (openaiBackend && !chunkTimes.stream().allMatch(chunkRows::containsKey)) {
                keepLog(who, readId, rows, List.of(), List.of());
                return finish(readId, "unread", answered[0], rows, List.of(), List.of());
            }
            chunkTimes.forEach(t -> { if (chunkRows.containsKey(t)) rows.add(chunkRows.get(t)); });
        }
        if (rows.size() < times.size() / 2) { keepLog(who, readId, rows, List.of(), List.of()); return finish(readId, "unread", answered[0], rows, List.of(), List.of()); }

        JsonNode st = call(who, recordId, readId, answered, "recipe", List.of(), lean + "\n\n" + recipe.replace("{LOG}", logText(rows, seconds, every)).replace("{N}", String.valueOf(seconds)));
        List<JsonNode> steps = new ArrayList<>();
        if (st != null) st.path("steps").forEach(steps::add);
        List<String> names = new ArrayList<>();
        if (!steps.isEmpty()) {
            StringBuilder lines = new StringBuilder();
            for (int i = 0; i < steps.size(); i++) lines.append(i + 1).append(". ").append(steps.get(i).path("step").asText("")).append('\n');
            JsonNode k = call(who, recordId, readId, answered, "ko", List.of(), lean + "\n\n" + ko.replace("{DISH}", DISH_UNKNOWN).replace("{LINES}", lines.toString().strip()));
            if (k != null && k.path("ko").size() == steps.size()) k.path("ko").forEach(x -> names.add(x.asText("")));
        }
        keepLog(who, readId, rows, steps, names);
        return finish(readId, steps.isEmpty() ? "empty" : "ok", answered[0], rows, steps, names);
    }

    // V25: the per-second reading and the steps were answered to the app and then lost; keep them for a member's reading. A guest has
    // no record to give training consent on, so nothing is kept. Keeping is a record of the answer, so a failure here never fails the reading.
    void keepLog(Who who, UUID readId, List<JsonNode> rows, List<JsonNode> steps, List<String> names) {
        if (who.user() == null) return;
        try {
            db.update("INSERT INTO app_service.step_read_log(read_id, seconds, recipe, ko) VALUES (?,?::jsonb,?::jsonb,?::jsonb)",
                readId, json.writeValueAsString(rows), json.writeValueAsString(steps), json.writeValueAsString(names));
        } catch (Exception e) { log.warn("keeping the reading log failed: {}", e.getClass().getSimpleName()); }
    }

    /** S15P31E109-900: closes a reading that ended with an error as unread; a reading finish() already closed is left as it is */
    void abandon(UUID readId) {
        try {
            db.update("UPDATE app_service.step_read SET state = 'unread', finished_at = clock_timestamp() WHERE id = ? AND state = 'running'", readId);
        } catch (Exception e) { log.warn("closing an abandoned reading failed: {}", e.getClass().getSimpleName()); }
    }

    /**
     * S15P31E109-900: a restart kills the readings in progress without running finish() (2026-11-16 20:16 KST: the 886 deployment stopped
     * reading a2cfe25f after the 30 s graceful wait; its row stayed "running" and the dashboard counted it as in progress for 8 hours).
     * There is one app-service process, so a row still "running" from before this process started has no reader left: close it as unread.
     * Only rows reserved before this bean was made are touched, so a reading that starts while the service is coming up is not closed.
     */
    @org.springframework.context.event.EventListener(org.springframework.boot.context.event.ApplicationReadyEvent.class)
    void closeAbandoned() { closeRunningBefore(startedAt); }

    int closeRunningBefore(Timestamp before) {
        if (db == null) return 0;
        try {
            int n = db.update("UPDATE app_service.step_read SET state = 'unread', finished_at = clock_timestamp() WHERE state = 'running' AND read_at < ?", before);
            if (n > 0) log.warn("closed {} reading(s) left running by an earlier process", n);
            return n;
        } catch (Exception e) {
            // the service must still start; the dashboard's age limit keeps such a row out of "in progress"
            log.warn("closing readings left running failed: {}", e.getClass().getSimpleName());
            return 0;
        }
    }

    // closes the reading row and answers the app. model = the model that actually answered (null if none did);
    // requested_model = the configured one (S15P31E109-526)
    Map<String, Object> finish(UUID readId, String state, String answered, List<JsonNode> rows, List<JsonNode> steps, List<String> names) {
        Timestamp at = db.queryForObject(
            "UPDATE app_service.step_read SET state = ?, model = ?, finished_at = clock_timestamp() WHERE id = ? RETURNING read_at",
            Timestamp.class, state, answered, readId);
        var out = new LinkedHashMap<String, Object>();
        out.put("read_id", readId);
        out.put("ok", state.equals("ok"));
        out.put("reason", state.equals("ok") ? "" : state);
        out.put("readings", rows);
        if (!state.equals("unread")) { out.put("recipe", steps); out.put("ko", names); }
        out.put("model", answered);
        out.put("requested_model", model);
        out.put("effort", effort);
        out.put("prompt_version", PROMPT_VERSION);
        out.put("prompt_sha256", promptSha256);
        out.put("read_at", at.toInstant().toString());
        // S15P31E109-769: Claude itself said no (credit, key, 429, 529, outage): call() left "provider_<kind>:<Exception>" in that call's read_usage row.
        // A reading that still came out (a refusal that only cost the Korean names) says nothing; the answer stays 200 with ok:false.
        if (!state.equals("ok")) {
            var codes = db.queryForList("SELECT error FROM app_service.read_usage WHERE read_id = ? AND error LIKE 'provider\\_%' ORDER BY id LIMIT 1", String.class, readId);
            ProviderIssue.Issue issue = codes.isEmpty() ? null : ProviderIssue.anthropicByCode(codes.get(0));
            if (issue != null) out.put("provider_error", Map.of("provider", issue.provider(), "kind", issue.kind(), "code", issue.code(), "message", issue.notice()));
        }
        return out;
    }

    // S15P31E109-769: where a refusal by the service is noted for the admin (null without Spring: unit tests record nothing)
    /** the read prompt of one piece: the same text the one-by-one loop always sent; context is "" for the first piece and for parallel pieces */
    String chunkPrompt(List<Integer> chunkTimes, int sheetCount, String context, int every) {
        String head = "The " + chunkTimes.size() + " frames are in the " + sheetCount + " attached images. Each image is a grid of " + PER_SHEET
            + " frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n";
        return lean + "\n\n" + context + head + read.replace("{N}", String.valueOf(chunkTimes.size())).replace("{EVERY}", String.valueOf(every))
            .replace("{TIMESTAMPS}", String.join(", ", chunkTimes.stream().map(String::valueOf).toList()));
    }

    // S15P31E109-807: how many pieces of one long original the Pod is asked at once (27B only). 1 keeps the one-by-one loop with the
    // earlier rows as context; set READ_OPENAI_PARALLEL on the server after measuring the Pod.
    private int openaiParallel = 1;
    @org.springframework.beans.factory.annotation.Autowired
    void openaiParallel(@Value("${READ_OPENAI_PARALLEL:1}") int n) {
        if (n < 1 || n > 16) throw new IllegalArgumentException("READ_OPENAI_PARALLEL은 1~16이어야 합니다");
        this.openaiParallel = n;
    }

    private ErrorReports reports;
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    void reports(ErrorReports r) { this.reports = r; }

    JsonNode call(Who who, String recordId, UUID readId, String[] answered, String stage, List<byte[]> images, String prompt) {
        return call(who, recordId, readId, answered, stage, images, prompt, null);
    }

    /** usageId: the row reserve() already wrote for this call (the real usage goes into it); null writes a new row, as the recipe and ko calls do */
    JsonNode call(Who who, String recordId, UUID readId, String[] answered, String stage, List<byte[]> images, String prompt, Long usageId) {
        long t0 = System.currentTimeMillis();
        try {
            Answer a = client.ask(images, prompt);
            if (a.model() != null) answered[0] = a.model();
            JsonNode v = lastJson(a.text());
            String used = a.model() != null ? a.model() : model;
            int ms = (int) (System.currentTimeMillis() - t0);
            if (usageId != null)
                db.update("UPDATE app_service.read_usage SET model = ?, input_tokens = ?, output_tokens = ?, cache_read = ?, ms = ?, ok = ?, error = '' WHERE id = ?",
                    used, a.input(), a.output(), a.cacheRead(), ms, v != null, usageId);
            else
                db.update("INSERT INTO app_service.read_usage(user_id, guest_key, guest_ip, record_id, stage, model, effort, input_tokens, output_tokens, cache_read, ms, ok, read_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    who.user(), who.guestKey(), who.guestIp(), recordId, stage, used, effort, a.input(), a.output(), a.cacheRead(), ms, v != null, readId);
            return v;
        } catch (Exception e) {
            String why = e.getClass().getSimpleName();
            log.warn("step reading {} failed: {}", stage, why);
            int ms = (int) (System.currentTimeMillis() - t0);
            // S15P31E109-769: Claude said no (credit, key, 429, 529, outage): the row's error says which ("provider_billing:BadRequestException") so finish() can
            // tell the app, and the admin's error list gets one line per kind. Anything that is not an answer from Claude (our own bug) stays as it was.
            ProviderIssue.Issue issue = ProviderIssue.anthropic(e);
            String error = issue == null ? why : issue.code() + ":" + why;
            if (usageId != null) db.update("UPDATE app_service.read_usage SET ms = ?, ok = false, error = ? WHERE id = ?", ms, error, usageId);
            else db.update("INSERT INTO app_service.read_usage(user_id, guest_key, guest_ip, record_id, stage, model, effort, ms, ok, error, read_id) VALUES (?,?,?,?,?,?,?,?,false,?,?)",
                who.user(), who.guestKey(), who.guestIp(), recordId, stage, model, effort, ms, error, readId);
            if (issue != null && reports != null) reports.fromProvider(issue, "read", "StepReader.call");
            return null;
        }
    }

    /** the last JSON object in a reply (a model may answer, then correct itself) */
    JsonNode lastJson(String text) {
        JsonNode out = null;
        for (int i = text.indexOf('{'); i >= 0; i = text.indexOf('{', i + 1)) {
            int depth = 0; boolean str = false;
            for (int j = i; j < text.length(); j++) {
                char c = text.charAt(j);
                if (str) { if (c == '\\') j++; else if (c == '"') str = false; continue; }
                if (c == '"') str = true; else if (c == '{') depth++;
                else if (c == '}' && --depth == 0) {
                    try { JsonNode n = json.readTree(text.substring(i, j + 1)); if (n.isObject()) { out = n; i = j; } } catch (Exception ignored) { }
                    break;
                }
            }
        }
        return out;
    }

    /** 402 dense.log_text: runs of the same verb+object become one line "s-e | verb object | desc" */
    static String logText(List<JsonNode> rows, int n) { return logText(rows, n, EVERY); }

    static String logText(List<JsonNode> rows, int n, int every) {
        List<String> lines = new ArrayList<>();
        String key = null; int s = 0, e = 0; String desc = "";
        for (JsonNode r : rows) {
            int t = r.path("t").asInt();
            String k = r.path("verb").asText("") + " " + r.path("object").asText("").toLowerCase().strip();
            if (k.equals(key) && t == e) { e = Math.min(n, t + every); continue; }
            if (key != null) lines.add(s + "-" + e + " | " + key + " | " + desc);
            key = k; s = t; e = Math.min(n, t + every); desc = r.path("desc").asText("");
        }
        if (key != null) lines.add(s + "-" + e + " | " + key + " | " + desc);
        return String.join("\n", lines);
    }

    /** the benchmark sheets: 448-wide tiles, 4 x 3, the second in yellow on black at the top-left */
    static List<byte[]> sheets(List<Integer> times, List<MultipartFile> frames) throws Exception {
        List<byte[]> out = new ArrayList<>();
        Font font = new Font(Font.SANS_SERIF, Font.BOLD, 26);
        for (int k = 0; k < frames.size(); k += PER_SHEET) {
            List<BufferedImage> tiles = new ArrayList<>();
            for (int i = k; i < Math.min(frames.size(), k + PER_SHEET); i++) {
                BufferedImage src = ImageIO.read(new ByteArrayInputStream(frames.get(i).getBytes()));
                if (src == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a frame could not be read");
                int h = Math.max(1, Math.round((float) TILE_W * src.getHeight() / src.getWidth()));
                BufferedImage t = new BufferedImage(TILE_W, h, BufferedImage.TYPE_INT_RGB);
                Graphics2D g = t.createGraphics();
                g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
                g.drawImage(src, 0, 0, TILE_W, h, null); g.dispose();
                tiles.add(t);
            }
            int h = tiles.get(0).getHeight();
            BufferedImage sheet = new BufferedImage(4 * TILE_W, 3 * h, BufferedImage.TYPE_INT_RGB);
            Graphics2D g = sheet.createGraphics();
            g.setColor(Color.WHITE); g.fillRect(0, 0, sheet.getWidth(), sheet.getHeight());
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
            g.setFont(font);
            for (int i = 0; i < tiles.size(); i++) {
                int x = (i % 4) * TILE_W, y = (i / 4) * h;
                g.drawImage(tiles.get(i), x, y, TILE_W, h, null);
                g.setColor(Color.BLACK); g.fillRect(x, y, 96, 34);
                g.setColor(Color.YELLOW); g.drawString(times.get(k + i) + "s", x + 6, y + 27);
            }
            g.dispose();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            ImageIO.write(sheet, "jpg", bo);
            out.add(bo.toByteArray());
        }
        return out;
    }
}
