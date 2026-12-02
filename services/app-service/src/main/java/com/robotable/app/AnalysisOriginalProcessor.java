package com.robotable.app;

import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Server-owned original-video reading. No public caller can supply sampled frames to this path. */
@RestController
class AnalysisOriginalProcessor {
    record ProcessIn(UUID request_id, String owner_id, String input_ref, String source_sha256, String record_client_id) {}
    @FunctionalInterface interface Reader {
        Map<String, Object> read(UUID user, String clientId, int seconds, List<Integer> times, List<MultipartFile> frames, int every) throws Exception;
    }
    private final JdbcTemplate db;
    private final VideoStore videos;
    private final TransactionTemplate tx;
    private final Reader reader;
    private final boolean enabled;
    private final String ffmpeg;
    private final String ffprobe;
    private final String requestBase, internalKey;
    private final int every, frameLimit;
    private final boolean adaptiveSampling, readerConfigured;
    private int coverLimit = 1000;   // app.cover.max-per-user, the same bound RecordCoverApi keeps
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final JsonMapper json = JsonMapper.builder().build();

    @Autowired
    AnalysisOriginalProcessor(JdbcTemplate db, VideoStore videos,
                              PlatformTransactionManager txm, StepReader stepReader,
                              @Value("${app.analysis-processing.enabled:false}") boolean enabled,
                              @Value("${app.analysis.ffmpeg:ffmpeg}") String ffmpeg,
                              @Value("${app.analysis.ffprobe:ffprobe}") String ffprobe,
                              @Value("${app.request-service-url:}") String requestBase,
                              @Value("${app.request-service-key:}") String internalKey,
                              @Value("${READ_BACKEND:anthropic}") String backend,
                              @Value("${READ_OPENAI_EVERY:1}") int openaiEvery,
                              @Value("${READ_OPENAI_MAX_FRAMES:3600}") int openaiLimit,
                              @Value("${READ_MAX_FRAMES:320}") int anthropicLimit,
                              @Value("${READ_ENABLED:false}") boolean readEnabled,
                              @Value("${ANTHROPIC_API_KEY:}") String anthropicKey,
                              @Value("${READ_BASE_URL:}") String readBase,
                              @Value("${READ_API_KEY:}") String readKey,
                              @Value("${READ_MODEL:}") String readModel,
                              @Value("${app.cover.max-per-user:1000}") int coverLimit) {
        this(db, videos, txm, stepReader, enabled, ffmpeg, ffprobe, requestBase, internalKey,
            readerSetup(backend, readEnabled, anthropicKey, readBase, readKey, readModel, openaiEvery, openaiLimit, anthropicLimit));
        this.coverLimit = coverLimit;
    }

    private AnalysisOriginalProcessor(JdbcTemplate db, VideoStore videos, PlatformTransactionManager txm, StepReader stepReader,
                                      boolean enabled, String ffmpeg, String ffprobe, String requestBase, String internalKey,
                                      ReaderSetup setup) {
        this(db, videos, txm, (user, client, seconds, times, frames, every) -> {
            stepReader.checkRequest(seconds, times, frames, every);
            return stepReader.readSteps(new StepReader.Who(user, null, null), client, seconds, times, frames, every);
        }, enabled, ffmpeg, ffprobe, requestBase, internalKey, setup.every(), setup.frameLimit(), setup.adaptive(), setup.configured());
    }

    /** how the server samples an original video for the reader it is configured with, and whether that reader is complete */
    record ReaderSetup(int every, int frameLimit, boolean adaptive, boolean configured) {}

    /**
     * S15P31E109-953: the original-video path used to run only for the 27B on the RunPod pod (READ_BACKEND=openai with a
     * Qwen3.5-27B model). When the pod is gone, READ_BACKEND=anthropic switches this path to Claude through the API: one photo
     * every 3 s, 6/9/12 s for longer videos (the same sampling StepReader accepts from the app), at most READ_MAX_FRAMES photos.
     * READ_MODEL must then be a Claude model or left out (StepReader's default); a leftover Qwen name keeps the path off instead of
     * sending a model Claude does not know. The openai case is unchanged.
     */
    static ReaderSetup readerSetup(String backend, boolean readEnabled, String anthropicKey, String readBase, String readKey,
                                   String readModel, int openaiEvery, int openaiLimit, int anthropicLimit) {
        if ("anthropic".equals(backend))
            return new ReaderSetup(StepReader.EVERY, anthropicLimit, true,
                readEnabled && !anthropicKey.isBlank() && (readModel.isBlank() || readModel.startsWith("claude-")));
        return new ReaderSetup(openaiEvery, openaiLimit, false,
            readEnabled && "openai".equals(backend) && readModel.contains("Qwen3.5-27B")
                && !readBase.isBlank() && !readKey.isBlank());
    }

    AnalysisOriginalProcessor(JdbcTemplate db, VideoStore videos, PlatformTransactionManager txm,
                              Reader reader, boolean enabled, String ffmpeg, String ffprobe, String requestBase, String internalKey,
                              int every, int frameLimit) {
        this(db, videos, txm, reader, enabled, ffmpeg, ffprobe, requestBase, internalKey,
            every, frameLimit, every == 3, true);
    }

    AnalysisOriginalProcessor(JdbcTemplate db, VideoStore videos, PlatformTransactionManager txm,
                              Reader reader, boolean enabled, String ffmpeg, String ffprobe, String requestBase, String internalKey,
                              int every, int frameLimit, boolean adaptiveSampling, boolean readerConfigured) {
        this.db = db; this.videos = videos; this.tx = new TransactionTemplate(txm);
        this.reader = reader; this.enabled = enabled; this.ffmpeg = ffmpeg; this.ffprobe = ffprobe;
        this.requestBase = requestBase.replaceAll("/+$", ""); this.internalKey = internalKey;
        this.every = every; this.frameLimit = frameLimit;
        this.adaptiveSampling = adaptiveSampling; this.readerConfigured = readerConfigured;
    }

    private void authorize(String key, HttpServletRequest request) {
        if (internalKey.isBlank() || requestBase.isBlank() || !videos.configured())
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if (!"127.0.0.1".equals(request.getRemoteAddr()) && !"::1".equals(request.getRemoteAddr())
                && !"0:0:0:0:0:0:0:1".equals(request.getRemoteAddr()))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        if (key == null || !MessageDigest.isEqual(VideoStore.sha256().digest(internalKey.getBytes(StandardCharsets.UTF_8)),
                VideoStore.sha256().digest(key.getBytes(StandardCharsets.UTF_8))))
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
    }

    @GetMapping("/internal/v1/analysis/capabilities")
    Map<String, Object> capabilities(@RequestHeader(value="X-Internal-Key", required=false) String key,
                                     HttpServletRequest request) {
        authorize(key, request);
        int maxDuration = Math.min(3600, frameLimit * (adaptiveSampling ? 12 : every));
        return Map.of("available", enabled && readerConfigured, "max_duration_s", maxDuration,
            "sample_every_s", every, "max_frames", frameLimit, "adaptive_sampling", adaptiveSampling,
            "original_verified", true, "verified_600s_model", false);
    }

    @PostMapping("/internal/v1/analysis/process")
    Map<String, Object> process(@RequestHeader(value="X-Internal-Key", required=false) String key,
                                HttpServletRequest request, @RequestBody ProcessIn in) throws Exception {
        authorize(key, request);
        if (!enabled || !readerConfigured) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if (in == null || in.request_id() == null || in.owner_id() == null || !in.owner_id().matches("[A-Za-z0-9_.@-]{1,128}")
                || in.record_client_id() == null || !in.record_client_id().matches("[A-Za-z0-9_-]{1,64}")
                || in.source_sha256() == null || !in.source_sha256().matches("[0-9a-f]{64}")
                || in.input_ref() == null || !in.input_ref().matches("media:[0-9a-fA-F-]{36}"))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT);
        UUID upload;
        try { upload = UUID.fromString(in.input_ref().substring(6)); }
        catch (IllegalArgumentException e) { throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT); }
        String jobState = verifyJob(in);
        var records = db.queryForList("""
            SELECT r.id, r.request_id, r.duration_s, u.id AS user_id
              FROM app_service.record r JOIN app_service.app_user u ON u.id=r.user_id
             WHERE u.owner_id=? AND r.client_id=?
            """, in.owner_id(), in.record_client_id());
        if (records.size() != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "record_not_ready");
        var record = records.get(0);
        UUID recordId = (UUID) record.get("id"), user = (UUID) record.get("user_id");
        UUID linkedJob = (UUID) record.get("request_id");
        if (linkedJob != null && !linkedJob.equals(in.request_id())) throw new ResponseStatusException(HttpStatus.CONFLICT, "record_bound_to_other_request");
        VideoStore.Upload source = videos.describe(upload);
        if (!source.owner().equals(in.owner_id()) || !source.sha256().equals(in.source_sha256())
                || !"finalized".equals(source.state()) || source.size() <= 0)
            throw new ResponseStatusException(HttpStatus.CONFLICT, "original_video_mismatch");
        if ("succeeded".equals(jobState)) return previous(in);
        Path temp = Files.createTempDirectory("analysis-original-");
        try {
            Path original = temp.resolve("original.mp4");
            String downloaded = videos.download(upload, original, source.size());
            if (!downloaded.equals(source.sha256())) throw new ResponseStatusException(HttpStatus.CONFLICT, "download_sha_mismatch");
            BigDecimal originalDuration = probeDuration(original);
            if (originalDuration.signum() <= 0 || originalDuration.compareTo(BigDecimal.valueOf(3600)) > 0)
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "video_too_long");
            BigDecimal recordedDuration = (BigDecimal) record.get("duration_s");
            if (originalDuration.subtract(recordedDuration).abs().compareTo(BigDecimal.ONE) > 0)
                throw new ResponseStatusException(HttpStatus.CONFLICT, "record_duration_mismatch");
            // Container duration may include an audio tail after the last video frame. Sampling
            // that tail would demand a frame the video stream cannot contain (e.g. 205.013 vs 205 s).
            BigDecimal videoDuration = probeVideoDuration(original, originalDuration);
            if (videoDuration.signum() <= 0 || videoDuration.compareTo(BigDecimal.valueOf(3600)) > 0)
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "video_too_long");
            int seconds = videoDuration.setScale(0, java.math.RoundingMode.CEILING).intValueExact();
            int sampleEvery = samplingInterval(seconds);
            var frames = extract(original, temp, seconds, sampleEvery);
            var times = new ArrayList<Integer>();
            for (int i = 0; i < frames.size(); i++) times.add(i * sampleEvery);
            Integer reserved = tx.execute(status -> {
                int inserted = db.update("""
                    INSERT INTO app_service.analysis_processing_attempt(request_id,owner_id,input_ref,source_sha256,record_client_id)
                    VALUES (?,?,?,?,?) ON CONFLICT (request_id) DO NOTHING
                    """, in.request_id(), in.owner_id(), in.input_ref(), in.source_sha256(), in.record_client_id());
                if (inserted == 1) {
                    // Commit both claims before calling the paid reader. A failed claim leaves no attempt.
                    int claimed = db.update("UPDATE app_service.record SET request_id=? WHERE id=? AND (request_id IS NULL OR request_id=?)",
                        in.request_id(), recordId, in.request_id());
                    if (claimed != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "record_bound_to_other_request");
                }
                return inserted;
            });
            if (reserved == 0) return previous(in);
            try {
                return readAndPublish(in, upload, source, recordId, user, recordedDuration, seconds, times, frames, sampleEvery);
            } catch (Exception e) {
                failed(in.request_id(), e);
                throw e;
            }
        } finally {
            try (var files = Files.walk(temp)) {
                files.sorted(Comparator.reverseOrder()).forEach(path -> { try { Files.deleteIfExists(path); } catch (IOException ignored) { } });
            }
        }
    }

    /**
     * S15P31E109-930: 판독을 시작한 뒤 결과를 남기지 못하고 끝나면 까닭을 시도 행에 적는다. 같은 요청은 다시 판독하지 않으므로(previous → uncertain)
     * 이 시도는 여기서 끝난 것이다. 결과가 이미 저장됐으면(게시만 실패, 다시 부르면 그 결과로 게시) 적지 않는다.
     * 모집 리워드 화면이 "요리 영상 아님"과 "판독 실패"를 "판독 중"과 나눠 센다. 적다가 실패해도 원래 오류를 가리지 않는다.
     */
    void failed(UUID requestId, Exception e) {
        String reason = e instanceof NotCooking ? "not_cooking"
            : e instanceof ResponseStatusException r && r.getReason() != null && !r.getReason().isBlank() ? r.getReason() : e.getClass().getSimpleName();
        if (reason.length() > 80) reason = reason.substring(0, 80);
        try {
            db.update("UPDATE app_service.analysis_processing_attempt SET failed_reason=?, failed_at=clock_timestamp() WHERE request_id=? AND artifact_bytes IS NULL AND failed_reason IS NULL",
                reason, requestId);
        } catch (RuntimeException ignored) { }
    }

    private Map<String, Object> readAndPublish(ProcessIn in, UUID upload, VideoStore.Upload source, UUID recordId, UUID user, BigDecimal recordedDuration,
                                               int seconds, List<Integer> times, List<MultipartFile> frames, int sampleEvery) throws Exception {
        Map<String, Object> reading = reader.read(user, in.record_client_id(), seconds, times, frames, sampleEvery);
        if (!Boolean.TRUE.equals(reading.get("ok"))) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "reading_has_no_steps");
        // S15P31E109-880: the app's own reading path asked "is this a cooking video at all?" (readsteps.ts judgeReading, -467); the
        // whole-original path did not, so a beach walk was saved as a one-step recipe (QA 11/16 "파도 향해 걷기"). Same rule here.
        if (notCooking(reading.get("readings"), times.size())) throw new NotCooking();
        UUID readId = (UUID) reading.get("read_id");
        String model = (String) reading.get("model");
        if (readId == null || model == null || model.isBlank()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "reading_identity_missing");
        verifySavedLabels(readId, times);
        List<Map<String, Object>> steps = steps(reading, seconds, recordedDuration);
        String analyzer = "read:" + model;
        var artifact = new LinkedHashMap<String, Object>();
        artifact.put("schema_version", "robotable.recipe-steps.v1");
        artifact.put("kind", "recipe-steps-v1");
        artifact.put("source_request_id", in.request_id());
        artifact.put("input_ref", in.input_ref());
        artifact.put("source_sha256", source.sha256());
        artifact.put("record_id", recordId);
        artifact.put("read_id", readId);
        artifact.put("analyzer", analyzer);
        artifact.put("steps", steps);
        byte[] bytes = json.writeValueAsBytes(artifact);
        String artifactSha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        String draftJson = json.writeValueAsString(steps);
        String draftSha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(draftJson.getBytes(StandardCharsets.UTF_8)));
        // Preserve the exact result before final publication. A publication failure can replay these bytes.
        int staged = db.update("UPDATE app_service.analysis_processing_attempt SET artifact_bytes=?,finished_at=clock_timestamp() WHERE request_id=? AND artifact_bytes IS NULL",
            bytes, in.request_id());
        if (staged != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_outcome_uncertain");
        publish(in, upload, recordId, readId, analyzer, draftJson, draftSha, artifactSha);
        firstStepCover(user, in.record_client_id(), steps, frames, sampleEvery);
        var out = new LinkedHashMap<String, Object>();
        out.put("request_id", in.request_id()); out.put("owner_id", in.owner_id()); out.put("input_ref", in.input_ref());
        out.put("source_sha256", source.sha256()); out.put("record_id", recordId); out.put("read_id", readId);
        out.put("artifact_sha256", artifactSha); out.put("analyzer", analyzer); out.put("steps", steps);
        out.put("artifact_base64", Base64.getEncoder().encodeToString(bytes));
        return out;
    }

    void publish(ProcessIn in, UUID upload, UUID recordId, UUID readId, String analyzer,
                         String draftJson, String draftSha, String artifactSha) {
        tx.executeWithoutResult(status -> {
                var current = db.queryForMap("SELECT request_id FROM app_service.record WHERE id=? FOR UPDATE", recordId);
                if (current.get("request_id") != null && !in.request_id().equals(current.get("request_id")))
                    throw new ResponseStatusException(HttpStatus.CONFLICT, "record_bound_to_other_request");
                // Recheck under the record lock: concurrent replays may both have observed no binding.
                var existing = db.queryForList("""
                    SELECT source_upload_id,owner_id,source_sha256,record_id,read_id,artifact_sha256
                      FROM app_service.analysis_result_binding WHERE request_id=?
                    """, in.request_id());
                if (!existing.isEmpty()) {
                    if (existing.size() != 1 || !upload.equals(existing.get(0).get("source_upload_id"))
                            || !in.owner_id().equals(existing.get(0).get("owner_id"))
                            || !in.source_sha256().equals(existing.get(0).get("source_sha256"))
                            || !recordId.equals(existing.get(0).get("record_id"))
                            || !readId.equals(existing.get(0).get("read_id"))
                            || !artifactSha.equals(existing.get(0).get("artifact_sha256")))
                        throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_binding_mismatch");
                    return;
                }
                int n = db.update("UPDATE app_service.record SET request_id=? WHERE id=? AND (request_id IS NULL OR request_id=?)",
                    in.request_id(), recordId, in.request_id());
                if (n != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "record_bound_to_other_request");
                Integer revisions = db.queryForObject("SELECT count(*) FROM app_service.step_revision WHERE record_id=?", Integer.class, recordId);
                if (revisions == null || revisions != 0) throw new ResponseStatusException(HttpStatus.CONFLICT, "record_already_has_steps");
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",
                    readId, draftJson, draftSha, "server-original-v1", in.record_client_id());
                db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,request_id,artifact_id,read_id) VALUES (?,1,?,?::jsonb,0,?,?,?)",
                    recordId, analyzer, draftJson, in.request_id(), artifactSha, readId);
                db.update("INSERT INTO app_service.analysis_result_binding(request_id,source_upload_id,owner_id,source_sha256,record_id,read_id,artifact_sha256) VALUES (?,?,?,?,?,?,?)",
                    in.request_id(), upload, in.owner_id(), in.source_sha256(), recordId, readId, artifactSha);
            });
    }

    /**
     * S15P31E109-938 (장효준 11/17): 레시피 카드 표지의 기본값은 AI가 나눈 첫 단계의 사진이다. 휴대폰은 기록을 올린 뒤 표지 JPEG을 따로 올리지만
     * (PUT /records/{id}/cover, RecordCoverApi), 그 전이나 사진 없이 되살린 휴대폰에서는 카드에 표지가 없었다. 그래서 서버 판독이 단계를 저장한 뒤,
     * 이미 뽑아 둔 프레임 가운데 첫 단계의 대표 장면(앱의 keyTime과 같이 단계의 60% 지점)을 480px 폭 JPEG(300 KB 이하)로 record_cover에 넣는다.
     * <ul>
     *   <li>이미 표지가 있으면(휴대폰이 올렸거나 앨범 사진) 건드리지 않는다(ON CONFLICT DO NOTHING). 휴대폰이 나중에 올리면 그쪽이 덮어쓴다(RecordCoverApi의 DO UPDATE).</li>
     *   <li>지운 기록(record_tombstone)과 한 사람 표지 수 한도(app.cover.max-per-user)는 RecordCoverApi와 같게 지킨다.</li>
     *   <li>표지는 덤이다: 만들거나 넣다가 실패해도 판독 결과는 그대로 돌려준다.</li>
     * </ul>
     */
    void firstStepCover(UUID user, String clientId, List<Map<String, Object>> steps, List<MultipartFile> frames, int sampleEvery) {
        try {
            if (steps.isEmpty() || frames.isEmpty()) return;
            int i = coverFrame(steps.get(steps.size() - 1), sampleEvery, frames.size());   // -950: the last step (the finished dish), not the first (an empty pan)
            byte[] jpeg = coverJpeg(frames.get(i).getBytes());
            if (jpeg == null) return;
            db.update("""
                INSERT INTO app_service.record_cover(user_id, client_id, jpeg)
                SELECT ?, ?, ?
                 WHERE EXISTS (SELECT 1 FROM app_service.record WHERE user_id = ? AND client_id = ?)
                   AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone WHERE user_id = ? AND client_id = ?)
                   AND (SELECT count(*) FROM app_service.record_cover WHERE user_id = ?) < ?
                ON CONFLICT (user_id, client_id) DO NOTHING
                """, user, clientId, jpeg, user, clientId, user, clientId, user, coverLimit);
        } catch (Exception ignored) { }
    }

    /** the frame for a step: the one at 60% of it (the app's keyTime), frame i being the picture at i * sampleEvery seconds */
    static int coverFrame(Map<String, Object> step, int sampleEvery, int frameCount) {
        double start = ((Number) step.get("start_s")).doubleValue(), end = ((Number) step.get("end_s")).doubleValue();
        double t = start + (end - start) * 0.6;
        int i = (int) Math.floor(t / sampleEvery);
        return Math.max(0, Math.min(frameCount - 1, i));
    }

    /** the app's cover (lib/cover.ts COVER): at most 480 px wide, JPEG quality 0.7, then 0.5 and 0.35 until it is at most 300 KB; null if it cannot be made */
    static byte[] coverJpeg(byte[] frame) throws IOException {
        java.awt.image.BufferedImage src = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(frame));
        if (src == null) return null;
        int w = Math.min(480, src.getWidth()), h = Math.max(1, (int) Math.round(src.getHeight() * (double) w / src.getWidth()));
        var img = new java.awt.image.BufferedImage(w, h, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var g = img.createGraphics();
        try {
            g.setRenderingHint(java.awt.RenderingHints.KEY_INTERPOLATION, java.awt.RenderingHints.VALUE_INTERPOLATION_BILINEAR);
            g.setRenderingHint(java.awt.RenderingHints.KEY_RENDERING, java.awt.RenderingHints.VALUE_RENDER_QUALITY);
            g.drawImage(src, 0, 0, w, h, null);
        } finally { g.dispose(); }
        for (float q : new float[] {0.7f, 0.5f, 0.35f}) {
            var writer = javax.imageio.ImageIO.getImageWritersByFormatName("jpeg").next();
            var out = new java.io.ByteArrayOutputStream();
            try (var ios = javax.imageio.ImageIO.createImageOutputStream(out)) {
                writer.setOutput(ios);
                var param = writer.getDefaultWriteParam();
                param.setCompressionMode(javax.imageio.ImageWriteParam.MODE_EXPLICIT);
                param.setCompressionQuality(q);
                writer.write(null, new javax.imageio.IIOImage(img, null, null), param);
            } finally { writer.dispose(); }
            byte[] b = out.toByteArray();
            if (b.length <= RecordCoverApi.MAX_BYTES && RecordCoverApi.isJpeg(b)) return b;
        }
        return null;
    }

    Map<String, Object> previous(ProcessIn in) {
        var rows = db.queryForList("""
            SELECT owner_id,input_ref,source_sha256,record_client_id,artifact_bytes
              FROM app_service.analysis_processing_attempt WHERE request_id=?
            """, in.request_id());
        if (rows.size() != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_already_processing");
        var row = rows.get(0);
        if (!in.owner_id().equals(row.get("owner_id")) || !in.input_ref().equals(row.get("input_ref"))
                || !in.source_sha256().equals(row.get("source_sha256"))
                || !in.record_client_id().equals(row.get("record_client_id")))
            throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_job_identity_changed");
        byte[] bytes = (byte[]) row.get("artifact_bytes");
        if (bytes == null) throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_outcome_uncertain");
        JsonNode artifact = json.readTree(bytes);
        UUID recordId = UUID.fromString(artifact.path("record_id").asText());
        UUID readId = UUID.fromString(artifact.path("read_id").asText());
        String artifactSha = HexFormat.of().formatHex(VideoStore.sha256().digest(bytes));
        var bindings = db.queryForList("SELECT artifact_sha256 FROM app_service.analysis_result_binding WHERE request_id=?", in.request_id());
        if (bindings.isEmpty()) {
            String draftJson = json.writeValueAsString(artifact.path("steps"));
            String draftSha = HexFormat.of().formatHex(VideoStore.sha256().digest(draftJson.getBytes(StandardCharsets.UTF_8)));
            publish(in, UUID.fromString(in.input_ref().substring(6)), recordId, readId,
                artifact.path("analyzer").asText(), draftJson, draftSha, artifactSha);
        } else if (bindings.size() != 1 || !artifactSha.equals(bindings.get(0).get("artifact_sha256"))) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "analysis_binding_mismatch");
        }
        var out = new LinkedHashMap<String, Object>();
        out.put("request_id", in.request_id()); out.put("owner_id", in.owner_id()); out.put("input_ref", in.input_ref());
        out.put("source_sha256", in.source_sha256());
        out.put("record_id", recordId);
        out.put("read_id", readId);
        out.put("analyzer", artifact.path("analyzer").asText()); out.put("steps", artifact.path("steps"));
        out.put("artifact_sha256", artifactSha);
        out.put("artifact_base64", Base64.getEncoder().encodeToString(bytes));
        return out;
    }

    private String verifyJob(ProcessIn in) throws Exception {
        HttpRequest req = HttpRequest.newBuilder(URI.create(requestBase + "/internal/v1/delivery/jobs/" + in.request_id()))
            .timeout(Duration.ofSeconds(10)).header("X-Internal-Key", internalKey).GET().build();
        HttpResponse<String> reply = http.send(req, HttpResponse.BodyHandlers.ofString());
        if (reply.statusCode() != 200) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "job_proof_unavailable");
        JsonNode job = json.readTree(reply.body());
        if (!in.request_id().toString().equals(job.path("request_id").asText())
                || !in.owner_id().equals(job.path("owner_id").asText())
                || !in.input_ref().equals(job.path("input_ref").asText())
                || !in.source_sha256().equals(job.path("source_sha256").asText())
                || !in.record_client_id().equals(job.path("record_client_id").asText())
                || !"recipe-steps-v1".equals(job.path("result_kind").asText())
                || !("running".equals(job.path("state").asText()) || "succeeded".equals(job.path("state").asText())))
            throw new ResponseStatusException(HttpStatus.CONFLICT, "job_proof_mismatch");
        return job.path("state").asText();
    }

    /**
     * 판독 결과를 저장할 단계로 바꾼다. 1초 1장 판독의 마지막 단계는 "마지막 초 + 1"에서 끝나므로(120.0초 영상이면 121)
     * 별점·확인 완료가 쓰는 기록의 영상 길이(recordedDuration)로 끝을 자른다 (S15P31E109-841, QA 1-6).
     * 자른 뒤 길이가 0 이하인 단계(통째로 영상 밖)는 빼고, 남는 단계가 없으면 거절한다.
     */
    static List<Map<String, Object>> steps(Map<String, Object> reading, int seconds, BigDecimal recordedDuration) {
        JsonNode recipe = JsonMapper.builder().build().valueToTree(reading.get("recipe"));
        JsonNode ko = JsonMapper.builder().build().valueToTree(reading.get("ko"));
        if (!recipe.isArray() || recipe.isEmpty() || recipe.size() > 100) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "invalid_recipe");
        var out = new ArrayList<Map<String, Object>>();
        BigDecimal last = BigDecimal.ZERO;
        for (int i = 0; i < recipe.size(); i++) {
            JsonNode item = recipe.get(i);
            if (!item.path("start").isNumber() || !item.path("end").isNumber()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "invalid_recipe");
            BigDecimal start = item.path("start").decimalValue(), end = item.path("end").decimalValue();
            String label = ko.isArray() && ko.size() == recipe.size() ? ko.path(i).asText("") : item.path("step").asText("");
            if (start.compareTo(last) < 0 || end.compareTo(start) <= 0 || end.compareTo(BigDecimal.valueOf(seconds + 1L)) > 0
                    || label.isBlank() || label.length() > 60) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "invalid_recipe");
            last = end;
            BigDecimal clipped = end.min(recordedDuration);
            if (clipped.compareTo(start) <= 0) continue;
            out.add(Map.of("label", label, "start_s", start, "end_s", clipped));
        }
        if (out.isEmpty()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "invalid_recipe");
        return out;
    }

    /** -880: answered to request-service, which records it as recipe_not_cooking (the app then says so instead of "분석에 실패했어요") */
    static final class NotCooking extends ResponseStatusException {
        NotCooking() { super(HttpStatus.UNPROCESSABLE_CONTENT, "not_cooking"); }
        @Override public org.springframework.http.HttpHeaders getHeaders() {
            var h = new org.springframework.http.HttpHeaders(); h.add("X-Recipe-Reason", "not_cooking"); return h;
        }
    }
    // readsteps.ts: FOOD verbs plus the stove, lids, tap and washing up; MIN_COOKING 0.1 of the seen frames, judged only when at least half
    // of the frames were read (117 real cooking videos: median 0.50, 1st percentile 0.25)
    static final java.util.Set<String> KITCHEN = java.util.Set.of("cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food",
        "flip", "coat", "season", "add", "pour", "wash_food", "soak", "drain", "transfer", "arrange",
        "heat", "lid", "faucet", "wash_tool", "discard", "wipe", "inspect");
    static final double MIN_COOKING = 0.1, MIN_READ = 0.5;
    private static final java.util.regex.Pattern UNSEEN_VERB = java.util.regex.Pattern.compile("^(unknown|unlabeled|unlabelled|not visible|unseen|n/a|unavailable)$", java.util.regex.Pattern.CASE_INSENSITIVE);
    static boolean notCooking(Object readings, int frames) {
        if (!(readings instanceof Iterable<?> rows) || frames <= 0) return false;
        int seen = 0, kitchen = 0;
        for (Object o : rows) {
            String verb = o instanceof JsonNode n ? n.path("verb").asText("") : o instanceof Map<?, ?> m && m.get("verb") != null ? String.valueOf(m.get("verb")) : "";
            verb = verb.trim();
            if (verb.isEmpty() || UNSEEN_VERB.matcher(verb).matches()) continue;
            seen++;
            if (KITCHEN.contains(verb)) kitchen++;
        }
        return seen >= MIN_READ * frames && (double) kitchen / seen < MIN_COOKING;
    }

    void verifySavedLabels(UUID readId, List<Integer> times) {
        var saved = db.queryForList("SELECT seconds::text AS labels FROM app_service.step_read_log WHERE read_id=?", readId);
        if (saved.size() != 1) throw new ResponseStatusException(HttpStatus.CONFLICT, "one_fps_labels_not_saved");
        JsonNode labels = json.readTree((String) saved.get(0).get("labels"));
        if (!labels.isArray() || labels.size() != times.size())
            throw new ResponseStatusException(HttpStatus.CONFLICT, "one_fps_labels_incomplete");
        for (int i = 0; i < times.size(); i++) {
            if (!labels.get(i).path("t").isIntegralNumber() || labels.get(i).path("t").asInt() != times.get(i))
                throw new ResponseStatusException(HttpStatus.CONFLICT, "one_fps_labels_incomplete");
        }
    }

    int samplingInterval(int seconds) {
        if (!adaptiveSampling) return every; // OpenAI accepts only its configured exact interval.
        int needed = (seconds + frameLimit - 1) / frameLimit;
        return Math.max(3, ((needed + 2) / 3) * 3);
    }

    BigDecimal probeDuration(Path original) throws Exception {
        Process process = new ProcessBuilder(ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", original.toString()).redirectErrorStream(true).start();
        if (!process.waitFor(30, TimeUnit.SECONDS)) { process.destroyForcibly(); throw new IOException("video duration probe timed out"); }
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip();
        if (process.exitValue() != 0 || !output.matches("[0-9]+(?:\\.[0-9]+)?"))
            throw new IOException("video duration probe failed");
        return new BigDecimal(output);
    }

    BigDecimal probeVideoDuration(Path original, BigDecimal containerDuration) throws Exception {
        Process process = new ProcessBuilder(ffprobe, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=duration", "-of", "default=noprint_wrappers=1:nokey=1", original.toString())
            .redirectErrorStream(true).start();
        if (!process.waitFor(30, TimeUnit.SECONDS)) { process.destroyForcibly(); throw new IOException("video stream duration probe timed out"); }
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip();
        if (process.exitValue() != 0) throw new IOException("video stream duration probe failed");
        // Some containers do not report a stream duration; keep the old container bound there.
        return output.matches("[0-9]+(?:\\.[0-9]+)?") ? new BigDecimal(output) : containerDuration;
    }

    List<MultipartFile> extract(Path original, Path dir, int seconds, int sampleEvery) throws Exception {
        if (sampleEvery < 1 || sampleEvery > 12 || (seconds - 1) / sampleEvery + 1 > frameLimit)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "too_many_frames");
        Path pattern = dir.resolve("frame-%04d.jpg");
        Process process = new ProcessBuilder(ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", original.toString(),
            "-vf", "fps=1/" + sampleEvery + ":round=up:start_time=0", "-frames:v", Integer.toString(frameLimit), "-q:v", "3", pattern.toString())
            .redirectError(dir.resolve("ffmpeg-error.txt").toFile()).start();
        if (!process.waitFor(10, TimeUnit.MINUTES)) { process.destroyForcibly(); throw new IOException("frame extraction timed out"); }
        if (process.exitValue() != 0) throw new IOException("frame extraction failed");
        List<Path> paths;
        try (var stream = Files.list(dir)) { paths = stream.filter(p -> p.getFileName().toString().matches("frame-[0-9]{4}\\.jpg")).sorted().toList(); }
        int expected = (seconds - 1) / sampleEvery + 1;
        if (paths.size() != expected || paths.size() > frameLimit)
            throw new IOException("incomplete extracted frame coverage");
        var frames = new ArrayList<MultipartFile>();
        for (Path path : paths) frames.add(new Frame(path));
        return frames;
    }

    private record Frame(Path path) implements MultipartFile {
        public String getName() { return "image"; }
        public String getOriginalFilename() { return path.getFileName().toString(); }
        public String getContentType() { return "image/jpeg"; }
        public boolean isEmpty() { return getSize() == 0; }
        public long getSize() { try { return Files.size(path); } catch (IOException e) { throw new IllegalStateException(e); } }
        public byte[] getBytes() throws IOException { return Files.readAllBytes(path); }
        public InputStream getInputStream() throws IOException { return Files.newInputStream(path); }
        public void transferTo(java.io.File dest) throws IOException { Files.copy(path, dest.toPath()); }
    }
}
