package com.robotable.app;

import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 둘러보기 피드의 채우기·변환·정리 (S15P31E109-912, 설계 5.3절). 1분마다:
 * <ol>
 *   <li>팀 영상 9편 등록: classpath {@code feed/team-seed.json}의 항목 중 {@code <app.feed.root>/team/<file>.mp4·.jpg}가 둘 다 있고
 *       아직 없는 것을 'ready'로 넣는다(파일을 서버에 복사하면 재시작 없이 1분 안에 보인다). card_key는 앱이 쓰던 키 그대로라 따라 한 수가 이어진다.</li>
 *   <li>후보 등록: 서버 원본 분석이 성공한 기록(analysis_result_binding, 기록마다 최신 것)에 피드 항목이 없으면 'pending'으로 넣는다.</li>
 *   <li>정리: 기록 삭제·계정 삭제된 항목은 removed로 적고 360p 사본·표지 파일을 지운다(목록에서는 이미 조회 조건으로 빠져 있다).
 *       본인 숨김·관리자 숨김은 되돌릴 수 있게 파일을 남긴다.</li>
 *   <li>변환: 'pending' 1편을 전용 스레드 하나에서 변환한다(한 번에 1편, {@code nice -n 10}, ffmpeg {@code -threads 2}).
 *       request-service 내부 API로 원본을 임시 파일에 받고 sha256을 확인한 뒤 360p mp4와 540p 표지를 만들고 원자 이동한다.
 *       표지는 마지막 단계의 대표 장면이다(S15P31E109-971, {@link #coverSecond}). 앞쪽 1초는 대개 빈 팬이라 쓰지 않는다.
 *       실패는 3회까지 다시 하고 그 뒤 'failed'로 멈춘다. 원본이 지워졌으면 removed/source_purged.</li>
 * </ol>
 * 스케줄 스레드(다른 작업과 공유)는 등록·정리만 하고, 오래 걸리는 변환은 따로 둔 스레드에서 돈다.
 */
@Component
class FeedMediaWorker {
    private static final Logger log = LoggerFactory.getLogger(FeedMediaWorker.class);

    /** 원본 영상을 어디서 받는지. 운영은 VideoStore(request-service), 시험은 바꿔 끼운다. */
    interface Source {
        boolean configured();
        VideoStore.Upload describe(UUID id);
        String download(UUID id, Path target, long size) throws IOException;
    }

    private final JdbcTemplate db;
    private final FeedApi feed;
    private final JsonMapper json = JsonMapper.builder().build();
    private final String ffmpeg, ffprobe;
    private final boolean nice, worker;
    private final long timeoutSeconds;
    private final int maxAttempts;
    private final ExecutorService one = Executors.newSingleThreadExecutor(r -> { Thread t = new Thread(r, "feed-transcode"); t.setDaemon(true); t.setPriority(Thread.MIN_PRIORITY); return t; });
    private final AtomicBoolean busy = new AtomicBoolean();
    private volatile Source source;

    FeedMediaWorker(JdbcTemplate db, FeedApi feed, VideoStore store,
                    @Value("${app.feed.ffmpeg:ffmpeg}") String ffmpeg, @Value("${app.feed.ffprobe:ffprobe}") String ffprobe,
                    @Value("${app.feed.nice:true}") boolean nice, @Value("${app.feed.worker:true}") boolean worker,
                    @Value("${app.feed.transcode-timeout-s:3600}") long timeoutSeconds, @Value("${app.feed.max-attempts:3}") int maxAttempts) {
        this.db = db; this.feed = feed; this.ffmpeg = ffmpeg; this.ffprobe = ffprobe; this.nice = nice; this.worker = worker;
        this.timeoutSeconds = timeoutSeconds; this.maxAttempts = maxAttempts;
        this.source = new Source() {
            public boolean configured() { return store.configured(); }
            public VideoStore.Upload describe(UUID id) { return store.describe(id); }
            public String download(UUID id, Path target, long size) throws IOException { return store.download(id, target, size); }
        };
    }

    void useSource(Source s) { this.source = s; }

    @PreDestroy
    void stop() { one.shutdownNow(); }

    @Scheduled(initialDelayString = "${app.feed.initial-delay-ms:30000}", fixedDelayString = "${app.feed.tick-ms:60000}")
    void tick() {
        if (!worker) return;
        try {
            seedTeam();
            register();
            cleanup();
        } catch (RuntimeException e) {
            log.warn("feed sweep failed, next try in a minute: {}", e.toString());
        }
        // converts only when the feed folder exists (the deploy step makes it), so a run without it never writes copies anywhere
        if (source.configured() && Files.isDirectory(feed.root()) && busy.compareAndSet(false, true)) {
            try {
                one.submit(() -> { try { transcodeNext(); } catch (RuntimeException e) { log.warn("feed transcode failed: {}", e.toString()); } finally { busy.set(false); } });
            } catch (RuntimeException e) {
                busy.set(false);
            }
        }
    }

    // ---------- 1. 팀 영상 ----------
    int seedTeam() {
        Path dir = feed.root().resolve("team");
        if (!Files.isDirectory(dir)) return 0;
        JsonNode list;
        try (InputStream in = FeedMediaWorker.class.getResourceAsStream("/feed/team-seed.json")) {
            if (in == null) return 0;
            list = json.readTree(in);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        int added = 0, i = 0;
        // 팀 영상은 참여자 영상보다 아래(올린 순)에 오도록 고정된 지난 시각을 쓴다
        OffsetDateTime base = OffsetDateTime.parse("2026-11-01T00:00:00+09:00");
        for (JsonNode t : list) {
            i++;
            String key = t.path("key").asText(), file = t.path("file").asText();
            if (!key.equals("f" + file) || !Files.isRegularFile(dir.resolve(file + ".mp4")) || !Files.isRegularFile(dir.resolve(file + ".jpg"))) continue;
            long bytes;
            try { bytes = Files.size(dir.resolve(file + ".mp4")); } catch (IOException e) { continue; }
            added += db.update("""
                INSERT INTO app_service.feed_item(id, card_key, source, team_by, team_steps, dish, duration_s, portrait, letterbox,
                                                  media_state, video_bytes, published_at, ready_at)
                VALUES (?,?,'team',?,?::jsonb,?,?,?,?,'ready',?,?,clock_timestamp()) ON CONFLICT (card_key) DO NOTHING""",
                UUID.randomUUID(), key, t.path("by").asText(), t.path("steps").toString(), t.path("dish").asText(),
                new BigDecimal(t.path("duration").asText()), t.path("portrait").asBoolean(), t.path("letterbox").asBoolean(), bytes, base.minusMinutes(i));
        }
        if (added > 0) log.info("feed: {} team videos added", added);
        return added;
    }

    // ---------- 2. 후보 등록 ----------
    int register() {
        List<Map<String, Object>> rows = db.queryForList("""
            SELECT DISTINCT ON (b.record_id) b.record_id, b.source_upload_id, b.source_sha256, r.user_id, r.client_id, r.dish, r.duration_s
            FROM app_service.analysis_result_binding b
            JOIN app_service.record r ON r.id = b.record_id
            JOIN app_service.app_user u ON u.id = r.user_id
            WHERE u.owner_id NOT LIKE 'deleted:%'
              AND NOT EXISTS (SELECT 1 FROM app_service.owner_tombstone ot WHERE ot.owner_id = u.owner_id)
              AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = r.user_id AND t.client_id = r.client_id)
              AND NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id = r.id)
              AND NOT EXISTS (SELECT 1 FROM app_service.feed_item f WHERE f.record_id = r.id)
            ORDER BY b.record_id, b.created_at DESC""");
        int added = 0;
        for (Map<String, Object> r : rows) {
            for (int attempt = 0; attempt < 5; attempt++) {
                UUID id = UUID.randomUUID();
                String key = "u" + id.toString().replace("-", "").substring(0, 12);
                try {
                    added += db.update("""
                        INSERT INTO app_service.feed_item(id, card_key, source, record_id, user_id, client_id, source_upload_id, source_sha256, dish, duration_s)
                        VALUES (?,?,'record',?,?,?,?,?,?,?) ON CONFLICT (record_id) WHERE removed_at IS NULL DO NOTHING""",
                        id, key, r.get("record_id"), r.get("user_id"), r.get("client_id"), r.get("source_upload_id"),
                        r.get("source_sha256"), r.get("dish"), r.get("duration_s"));
                    break;
                } catch (DuplicateKeyException e) {
                    // card_key collided with another item: make a new one
                }
            }
        }
        if (added > 0) log.info("feed: {} records waiting for their 360p copy", added);
        return added;
    }

    // ---------- 3. 정리 ----------
    int cleanup() {
        int marked = db.update("""
            UPDATE app_service.feed_item f SET removed_at = clock_timestamp(), media_state = 'removed',
                   remove_reason = CASE WHEN u.id IS NULL OR u.owner_id LIKE 'deleted:%'
                                          OR EXISTS (SELECT 1 FROM app_service.owner_tombstone ot WHERE ot.owner_id = u.owner_id)
                                        THEN 'account_deleted' ELSE 'record_deleted' END
            FROM app_service.feed_item f2
            LEFT JOIN app_service.record r ON r.id = f2.record_id
            LEFT JOIN app_service.app_user u ON u.id = f2.user_id
            WHERE f.id = f2.id AND f.source = 'record' AND f.removed_at IS NULL
              AND (r.id IS NULL OR r.user_id <> f2.user_id OR r.client_id <> f2.client_id OR u.id IS NULL OR u.owner_id LIKE 'deleted:%'
                   OR EXISTS (SELECT 1 FROM app_service.owner_tombstone ot WHERE ot.owner_id = u.owner_id)
                   OR EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = f2.user_id AND t.client_id = f2.client_id))""");
        // files of every removed item (also ones removed by an earlier sweep whose delete failed); a few dozen rows at most
        for (Map<String, Object> r : db.queryForList("SELECT id FROM app_service.feed_item WHERE source = 'record' AND removed_at IS NOT NULL"))
            deleteFiles((UUID) r.get("id"));
        if (marked > 0) log.info("feed: {} items removed after record or account deletion", marked);
        return marked;
    }

    /** only "<uuid>.mp4|.jpg" directly in the feed folder (the name comes from the uuid, so it cannot point anywhere else) */
    void deleteFiles(UUID id) {
        for (String kind : List.of("mp4", "jpg")) {
            try { Files.deleteIfExists(feed.root().resolve(id + "." + kind)); }
            catch (IOException e) { log.warn("feed: could not delete the copy of {}: {}", id, e.toString()); }
        }
    }

    // ---------- 4. 변환 ----------
    /** converts the oldest waiting item (whose owner has not hidden it); false when there was none */
    boolean transcodeNext() {
        // S15P31E109-971: also the steps the list shows (the record's latest step_revision, a team video's team_steps) and the length, for the cover's second
        List<Map<String, Object>> rows = db.queryForList("""
            SELECT f.id, f.source_upload_id, f.source_sha256, coalesce(r.duration_s, f.duration_s) AS duration_s,
                   coalesce((SELECT sr.steps::text FROM app_service.step_revision sr WHERE sr.record_id = f.record_id ORDER BY sr.revision DESC LIMIT 1),
                            f.team_steps::text) AS steps_text
            FROM app_service.feed_item f
            LEFT JOIN app_service.record r ON r.id = f.record_id
            WHERE f.media_state = 'pending' AND f.removed_at IS NULL AND f.attempts < ?
              AND coalesce((SELECT v.visible FROM app_service.feed_visibility_event v WHERE v.user_id = f.user_id AND v.client_id = f.client_id
                            ORDER BY v.seq DESC LIMIT 1), true)
            ORDER BY f.attempts, f.published_at LIMIT 1""", maxAttempts);
        if (rows.isEmpty()) return false;
        UUID id = (UUID) rows.get(0).get("id"), upload = (UUID) rows.get(0).get("source_upload_id");
        String sha = (String) rows.get(0).get("source_sha256");
        double coverAt = coverAt(rows.get(0));
        int attempt = db.queryForObject("UPDATE app_service.feed_item SET attempts = attempts + 1 WHERE id = ? RETURNING attempts", Integer.class, id);
        Path work = feed.root().resolve(".work");
        Path src = work.resolve(id + ".src"), mp4 = work.resolve(id + ".mp4"), jpg = work.resolve(id + ".jpg"), logf = work.resolve(id + ".log");
        long started = System.nanoTime();
        try {
            Files.createDirectories(work);
            for (Path p : List.of(src, mp4, jpg)) Files.deleteIfExists(p);
            VideoStore.Upload u = source.describe(upload);
            if (!"finalized".equals(u.state())) {
                if ("purged".equals(u.state())) { gone(id, "source_purged"); return true; }
                throw new IOException("the original is not finalized (" + u.state() + ")");
            }
            if (sha != null && !sha.equals(u.sha256())) throw new IOException("the original's sha256 differs from the analysed one");
            String got = source.download(upload, src, u.size());
            if (!got.equals(u.sha256())) throw new IOException("downloaded bytes do not match the registered sha256");
            run(List.of(ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-threads", "2", "-i", src.toString(),
                "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-map_metadata", "-1",
                "-vf", "scale='if(gt(iw,ih),-2,360)':'if(gt(iw,ih),360,-2)',format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-threads", "2",
                "-c:a", "aac", "-b:a", "64k", "-ac", "2", "-movflags", "+faststart", "-f", "mp4", mp4.toString()), logf, timeoutSeconds);
            String coverUsed = cover(src, jpg, logf, coverAt);
            int[] size = probe(mp4, logf);
            fsync(mp4); fsync(jpg);
            Path finalMp4 = feed.root().resolve(id + ".mp4"), finalJpg = feed.root().resolve(id + ".jpg");
            Files.move(jpg, finalJpg, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            Files.move(mp4, finalMp4, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            int n = db.update("""
                UPDATE app_service.feed_item SET media_state = 'ready', media_error = NULL, portrait = ?, video_bytes = ?, ready_at = clock_timestamp()
                WHERE id = ? AND removed_at IS NULL""", size[1] > size[0], Files.size(finalMp4), id);
            if (n == 0) deleteFiles(id);   // deleted while it was being converted
            log.info("feed: {} ready ({}x{}, {} bytes, {} s, cover at {} s)", id, size[0], size[1], Files.size(finalMp4), (System.nanoTime() - started) / 1_000_000_000L, coverUsed);
        } catch (VideoStore.Gone e) {
            gone(id, "source_purged");
        } catch (Exception e) {
            if (e instanceof InterruptedException) Thread.currentThread().interrupt();
            String why = e.getMessage() == null ? e.toString() : e.getMessage();
            why = why.length() > 480 ? why.substring(0, 480) : why;
            db.update("UPDATE app_service.feed_item SET media_error = ?, media_state = CASE WHEN attempts >= ? THEN 'failed' ELSE media_state END WHERE id = ? AND media_state = 'pending'",
                why, maxAttempts, id);
            log.warn("feed: converting {} failed (try {} of {}): {}", id, attempt, maxAttempts, why);
        } finally {
            for (Path p : List.of(src, mp4, jpg, logf)) { try { Files.deleteIfExists(p); } catch (IOException ignored) { } }
        }
        return true;
    }

    private void gone(UUID id, String reason) {
        db.update("UPDATE app_service.feed_item SET media_state = 'removed', removed_at = clock_timestamp(), remove_reason = ? WHERE id = ? AND removed_at IS NULL", reason, id);
        deleteFiles(id);
    }

    // ---------- 표지 (S15P31E109-971) ----------
    /** where in a step its picture is taken: 60 % of the way through it (the app's keyTime, AnalysisOriginalProcessor.coverFrame) */
    static final double KEY_AT = 0.6;
    /** the second the cover is taken at when the steps do not tell: the rule before S15P31E109-971 */
    static final double FALLBACK_COVER_S = 1.0;

    /**
     * The second of the original the cover is taken at. The first second is mostly an empty pan, so the cover is the key moment of the LAST step, the
     * finished dish (S15P31E109-950 did the same for the recipe card's cover). The key moment is the app's keyTime: a {@code key} inside the step when it
     * has one (the server keeps none today), else 60 % of the way through it. A step's times are {@code start_s, end_s} (the record's step_revision) or
     * {@code start, end} (a team video's team_steps), the way FeedApi.item reads them.
     * 1 s, the old rule, when there are no steps, the last step has no usable times, or its moment is not inside the video
     * ({@code videoSeconds} 0 or less means the length is not known: no such check, ffmpeg's own answer decides). Never throws: the cover is a bonus.
     */
    static double coverSecond(JsonNode steps, double videoSeconds) {
        if (steps == null || !steps.isArray() || steps.size() == 0) return FALLBACK_COVER_S;
        JsonNode last = steps.get(steps.size() - 1);
        double start = number(last, "start_s", "start"), end = number(last, "end_s", "end");
        if (!(start >= 0) || !(end > start)) return FALLBACK_COVER_S;   // also when a time is missing (NaN)
        double at = start + (end - start) * KEY_AT, key = number(last, "key");
        if (key >= start && key < end) at = key;
        return videoSeconds > 0 && at >= videoSeconds ? FALLBACK_COVER_S : at;
    }

    /** the first of these fields that is a finite number, else NaN */
    private static double number(JsonNode step, String... names) {
        for (String n : names) {
            JsonNode v = step.path(n);
            if (v.isNumber() && Double.isFinite(v.doubleValue())) return v.doubleValue();
        }
        return Double.NaN;
    }

    /** the cover's second for the item in this row (see the SELECT in transcodeNext); 1 s when its steps or length cannot be read */
    private double coverAt(Map<String, Object> row) {
        try {
            String text = (String) row.get("steps_text");
            return coverSecond(text == null ? null : json.readTree(text), ((Number) row.get("duration_s")).doubleValue());
        } catch (RuntimeException e) {
            return FALLBACK_COVER_S;
        }
    }

    /** the seconds to try, in order, each once: the chosen one, the old 1 s, and last the first frame (a video shorter than 1 s) */
    static List<String> coverTries(double second) {
        List<String> out = new ArrayList<>();
        if (Double.isFinite(second) && second >= 0) out.add(seconds(second));
        for (String s : List.of("1", "0")) if (!out.contains(s)) out.add(s);
        return out;
    }

    /** a finite second as ffmpeg's -ss reads it: milliseconds in plain digits ("22", "110.4", never an exponent) */
    static String seconds(double s) {
        return BigDecimal.valueOf(s).setScale(3, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString();
    }

    /** one try: a single still at {@code at} seconds (-ss before -i, so ffmpeg jumps there), shorter side 540 px */
    static List<String> coverCommand(String ffmpeg, String at, Path src, Path jpg) {
        return List.of(ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-threads", "2", "-ss", at, "-i", src.toString(),
            "-frames:v", "1", "-vf", "scale='if(gt(iw,ih),-2,540)':'if(gt(iw,ih),540,-2)'", "-q:v", "4", "-f", "image2", jpg.toString());
    }

    /**
     * A still of the original, shorter side 540 px, at {@code second} (see coverSecond); returns the second it really came from.
     * A second with no picture (the video is shorter than the steps say) is not a failure. ffmpeg 9.0.2 answers it with an error exit (FeedIntegrationTest),
     * another version may just write no picture; either way the next second is tried. Only the last try, the first frame, may fail the conversion.
     */
    private String cover(Path src, Path jpg, Path logf, double second) throws IOException, InterruptedException {
        List<String> tries = coverTries(second);
        for (int i = 0; i < tries.size(); i++) {
            String at = tries.get(i);
            Files.deleteIfExists(jpg);
            try {
                run(coverCommand(ffmpeg, at, src, jpg), logf, 300);
            } catch (IOException e) {
                if (i == tries.size() - 1) throw e;
                log.info("feed: no cover picture at {} s, trying the next second", at);
                continue;
            }
            if (Files.isRegularFile(jpg) && Files.size(jpg) > 0) return at;
        }
        throw new IOException("no cover frame");
    }

    /** width and height of the converted video */
    private int[] probe(Path mp4, Path logf) throws IOException, InterruptedException {
        run(List.of(ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", mp4.toString()), logf, 120);
        String out = Exec.tail(logf).strip();
        String[] wh = out.split("\\R")[0].strip().split("x");
        try { return new int[] { Integer.parseInt(wh[0]), Integer.parseInt(wh[1]) }; }
        catch (RuntimeException e) { throw new IOException("ffprobe answered: " + out); }
    }

    private void run(List<String> cmd, Path logf, long seconds) throws IOException, InterruptedException {
        List<String> full = new ArrayList<>();
        if (nice) { full.add("nice"); full.add("-n"); full.add("10"); }
        full.addAll(cmd);
        Exec.Done d = Exec.run(full, null, logf, seconds);
        if (d.timedOut()) throw new IOException(cmd.get(0) + " ran longer than " + seconds + " s");
        if (d.exit() != 0) throw new IOException(cmd.get(0) + " exit " + d.exit() + ": " + d.tail().strip());
    }

    private static void fsync(Path p) throws IOException {
        try (FileChannel ch = FileChannel.open(p, StandardOpenOption.WRITE)) { ch.force(true); }
    }
}
