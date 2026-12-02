package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.*;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.math.BigDecimal;
import java.util.Base64;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.transaction.PlatformTransactionManager;

class AnalysisOriginalProcessorTest {
    @Test void samplingCoversWholeOldBackendAndRejectsPartialNewBackend() throws Exception {
        var old = processor("ffmpeg", 3, 160);
        assertEquals(3, old.samplingInterval(300));
        assertEquals(9, old.samplingInterval(1200));
        assertEquals(12, old.samplingInterval(1920));
        var current = processor("ffmpeg", 1, 192);
        assertEquals(1, current.samplingInterval(1200));
        Path dir = Files.createTempDirectory("analysis-limit-test-");
        try {
            assertThrows(org.springframework.web.server.ResponseStatusException.class,
                () -> current.extract(dir.resolve("missing.mp4"), dir, 1200, current.samplingInterval(1200)));
        } finally { Files.deleteIfExists(dir); }
    }

    @Test void readerSetupKeepsPodPathAndAddsClaudeApiSwitch() {
        // the pod configuration in production: unchanged (1 s photos, 3600 at most, no adaptive gap)
        assertEquals(new AnalysisOriginalProcessor.ReaderSetup(1, 3600, false, true),
            AnalysisOriginalProcessor.readerSetup("openai", true, "", "https://pod.example/v1", "pod-key", "Qwen/Qwen3.5-27B-FP8", 1, 3600, 320));
        // openai without the 27B stays off, as before
        assertFalse(AnalysisOriginalProcessor.readerSetup("openai", true, "", "https://pod.example/v1", "pod-key", "other-model", 1, 3600, 320).configured());
        // S15P31E109-953: the API switch. 3 s photos widened to 12 s for long videos, READ_MAX_FRAMES at most
        assertEquals(new AnalysisOriginalProcessor.ReaderSetup(3, 320, true, true),
            AnalysisOriginalProcessor.readerSetup("anthropic", true, "api-key", "", "", "", 1, 3600, 320));
        assertTrue(AnalysisOriginalProcessor.readerSetup("anthropic", true, "api-key", "https://pod.example/v1", "pod-key", "claude-sonnet-5-5", 1, 3600, 320).configured());
        // incomplete switch: no key, reading off, or the pod's model name left behind
        assertFalse(AnalysisOriginalProcessor.readerSetup("anthropic", true, "", "", "", "", 1, 3600, 320).configured());
        assertFalse(AnalysisOriginalProcessor.readerSetup("anthropic", false, "api-key", "", "", "", 1, 3600, 320).configured());
        assertFalse(AnalysisOriginalProcessor.readerSetup("anthropic", true, "api-key", "", "", "Qwen/Qwen3.5-27B-FP8", 1, 3600, 320).configured());
    }

    @Test void claudeApiSetupReportsAnHourWithAdaptiveGap() {
        var videos = mock(VideoStore.class);
        when(videos.configured()).thenReturn(true);
        var s = AnalysisOriginalProcessor.readerSetup("anthropic", true, "api-key", "", "", "", 1, 3600, 320);
        var processor = new AnalysisOriginalProcessor(mock(JdbcTemplate.class), videos,
            mock(PlatformTransactionManager.class), (user, client, seconds, times, frames, gap) -> Map.of(),
            true, "ffmpeg", "ffprobe", "http://127.0.0.1:1", "fixture-key", s.every(), s.frameLimit(), s.adaptive(), s.configured());
        var request = new MockHttpServletRequest(); request.setRemoteAddr("127.0.0.1");
        var caps = processor.capabilities("fixture-key", request);
        assertEquals(true, caps.get("available"));
        assertEquals(3600, caps.get("max_duration_s"));
        assertEquals(3, caps.get("sample_every_s"));
        assertEquals(3, processor.samplingInterval(600));
        assertEquals(12, processor.samplingInterval(3600));
    }

    @Test void capabilitiesReportConfiguredFrameLimitWithoutPromisingSixHundredSeconds() {
        var videos = mock(VideoStore.class);
        when(videos.configured()).thenReturn(true);
        var processor = new AnalysisOriginalProcessor(mock(JdbcTemplate.class), videos,
            mock(PlatformTransactionManager.class), (user, client, seconds, times, frames, gap) -> Map.of(),
            true, "ffmpeg", "ffprobe", "http://127.0.0.1:1", "fixture-key", 1, 192, false, true);
        var request = new MockHttpServletRequest(); request.setRemoteAddr("127.0.0.1");
        var caps = processor.capabilities("fixture-key", request);
        assertEquals(192, caps.get("max_duration_s"));
        assertEquals(false, caps.get("verified_600s_model"));
        assertEquals(1, processor.samplingInterval(600));
    }

    @Test void interruptedAttemptWithUnknownModelOutcomeStopsAutomaticRetry() {
        var db = mock(JdbcTemplate.class);
        UUID job = UUID.randomUUID(), upload = UUID.randomUUID();
        String sha = "a".repeat(64);
        when(db.queryForList(anyString(), eq(job))).thenReturn(List.of(Map.of(
            "owner_id", "alice", "input_ref", "media:" + upload, "source_sha256", sha,
            "record_client_id", "recipeqa1")));
        var processor = new AnalysisOriginalProcessor(db, mock(VideoStore.class), mock(PlatformTransactionManager.class),
            (user, client, seconds, times, frames, gap) -> { fail("재호출에서 모델을 다시 쓰면 안 된다"); return Map.of(); },
            true, "ffmpeg", "ffprobe", "http://127.0.0.1:1", "fixture-key", 3, 160);
        var input = new AnalysisOriginalProcessor.ProcessIn(job, "alice", "media:" + upload, sha, "recipeqa1");
        var failure = assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> processor.previous(input));
        assertEquals(org.springframework.http.HttpStatus.CONFLICT, failure.getStatusCode());
        assertEquals("analysis_outcome_uncertain", failure.getReason());
    }

    // S15P31E109-930 후속: 판독이 결과 없이 끝나면 까닭을 시도 행에 남긴다(모집 리워드가 "요리 영상 아님"·"판독 실패"를 "판독 중"과 나눠 센다)
    @Test void aReadingThatEndsWithoutAResultKeepsWhy() {
        var db = mock(JdbcTemplate.class);
        var processor = new AnalysisOriginalProcessor(db, mock(VideoStore.class), mock(PlatformTransactionManager.class),
            (user, client, seconds, times, frames, gap) -> Map.of(), true, "ffmpeg", "ffprobe", "http://127.0.0.1:1", "fixture-key", 1, 3600);
        UUID job = UUID.randomUUID();
        processor.failed(job, new AnalysisOriginalProcessor.NotCooking());
        processor.failed(job, new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.UNPROCESSABLE_CONTENT, "reading_has_no_steps"));
        processor.failed(job, new IllegalStateException("x"));
        verify(db).update(contains("WHERE request_id=? AND artifact_bytes IS NULL AND failed_reason IS NULL"), eq("not_cooking"), eq(job));
        verify(db).update(contains("WHERE request_id=? AND artifact_bytes IS NULL AND failed_reason IS NULL"), eq("reading_has_no_steps"), eq(job));
        verify(db).update(contains("WHERE request_id=? AND artifact_bytes IS NULL AND failed_reason IS NULL"), eq("IllegalStateException"), eq(job));
        when(db.update(anyString(), any(), any())).thenThrow(new org.springframework.dao.DataAccessResourceFailureException("db down"));
        assertDoesNotThrow(() -> processor.failed(job, new IllegalStateException("x")), "적다가 실패해도 원래 오류를 가리지 않는다");
    }

    @Test void syntheticMp4ProducesActualJpegsAtConfiguredInterval() throws Exception {
        String ffmpeg = System.getProperty("ffmpeg.test.exe", "ffmpeg");
        Path executable = Path.of(ffmpeg);
        Assumptions.assumeTrue(Files.isRegularFile(executable) || executable.toString().equals("ffmpeg"));
        Path dir = Files.createTempDirectory("analysis-frames-test-");
        try {
            Path video = dir.resolve("synthetic.mp4");
            Process make = new ProcessBuilder(ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                "testsrc=size=160x90:rate=3", "-t", "7", "-pix_fmt", "yuv420p", video.toString())
                .redirectErrorStream(true).start();
            assertTrue(make.waitFor(30, TimeUnit.SECONDS));
            assertEquals(0, make.exitValue());
            var processor = processor(ffmpeg, 3, 160);
            var frames = processor.extract(video, dir, 7, 3);
            assertEquals(3, frames.size());
            for (var frame : frames) {
                assertEquals("image/jpeg", frame.getContentType());
                assertTrue(frame.getSize() > 100);
                assertEquals(0xff, frame.getBytes()[0] & 0xff);
                assertEquals(0xd8, frame.getBytes()[1] & 0xff);
            }
        } finally {
            try (var stream = Files.walk(dir)) {
                stream.sorted(Comparator.reverseOrder()).forEach(path -> { try { Files.deleteIfExists(path); } catch (Exception ignored) { } });
            }
        }
    }

    @Test void audioTailDoesNotRequireAnExtraOneFpsVideoFrame() throws Exception {
        String ffmpeg = System.getProperty("ffmpeg.test.exe", "ffmpeg");
        Assumptions.assumeTrue(Files.isRegularFile(Path.of(ffmpeg)) || ffmpeg.equals("ffmpeg"));
        Path dir = Files.createTempDirectory("analysis-audio-tail-test-");
        try {
            Path video = dir.resolve("audio-tail.mp4");
            Process make = new ProcessBuilder(ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                "testsrc=duration=7:size=160x90:rate=3", "-f", "lavfi", "-i",
                "anullsrc=r=48000:cl=mono:d=7.013", "-c:v", "mpeg4", "-q:v", "4", "-c:a", "aac", video.toString())
                .redirectErrorStream(true).start();
            assertTrue(make.waitFor(30, TimeUnit.SECONDS));
            assertEquals(0, make.exitValue());
            var processor = processor(ffmpeg, 1, 3600);
            BigDecimal container = processor.probeDuration(video);
            BigDecimal picture = processor.probeVideoDuration(video, container);
            assertTrue(container.compareTo(BigDecimal.valueOf(7)) > 0);
            assertEquals(0, picture.compareTo(BigDecimal.valueOf(7)));
            assertEquals(8, thisSeconds(container));
            assertEquals(7, thisSeconds(picture));
            assertEquals(7, processor.extract(video, dir, thisSeconds(picture), 1).size());
        } finally {
            try (var stream = Files.walk(dir)) {
                stream.sorted(Comparator.reverseOrder()).forEach(path -> { try { Files.deleteIfExists(path); } catch (Exception ignored) { } });
            }
        }
    }

    @Test void invalidRecipeCannotBecomeFinalSteps() {
        var valid = Map.<String, Object>of("recipe", List.of(
            Map.of("start", 0, "end", 3, "step", "준비"), Map.of("start", 3, "end", 7, "step", "조리")),
            "ko", List.of("준비", "조리"));
        assertEquals(2, AnalysisOriginalProcessor.steps(valid, 7, BigDecimal.valueOf(7)).size());
        var outside = Map.<String, Object>of("recipe", List.of(Map.of("start", 0, "end", 99, "step", "조리")));
        assertThrows(org.springframework.web.server.ResponseStatusException.class,
            () -> AnalysisOriginalProcessor.steps(outside, 7, BigDecimal.valueOf(7)));
    }

    @Test void originalVideoIsReadSavedBoundAndReplayedWithoutSecondModelCall() throws Exception {
        String ffmpeg = System.getProperty("ffmpeg.test.exe", "ffmpeg");
        Assumptions.assumeTrue(Files.isRegularFile(Path.of(ffmpeg)) || ffmpeg.equals("ffmpeg"));
        Path dir = Files.createTempDirectory("analysis-original-integration-");
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE analysis_original_fixture");
            String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/analysis_original_fixture";
            Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").load().migrate();
            var ds = new DriverManagerDataSource(url, "postgres", "");
            var db = new JdbcTemplate(ds);
            var txm = new DataSourceTransactionManager(ds);
            UUID user = UUID.randomUUID(), record = UUID.randomUUID(), job = UUID.randomUUID(), upload = UUID.randomUUID(), read = UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "fixture-owner", "합성원본");
            Path video = dir.resolve("synthetic.mp4");
            String supplied = System.getProperty("analysis.test.video", "");
            if (supplied.isBlank()) {
                Process make = new ProcessBuilder(ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=160x90:rate=3", "-t", "7", "-pix_fmt", "yuv420p", video.toString())
                    .redirectErrorStream(true).start();
                assertTrue(make.waitFor(30, TimeUnit.SECONDS)); assertEquals(0, make.exitValue());
            } else Files.copy(Path.of(supplied), video);
            String ffprobe = System.getProperty("ffprobe.test.exe", "");
            BigDecimal duration = supplied.isBlank() ? new BigDecimal("7") : actualDuration(ffprobe, video);
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,?,?)",
                record, user, "fixture-record", "합성 요리", LocalDate.now(), duration);
            byte[] original = Files.readAllBytes(video);
            String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(original));
            HttpServer jobs = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            jobs.createContext("/internal/v1/delivery/jobs/", exchange -> {
                byte[] body = ("{\"request_id\":\"" + job + "\",\"owner_id\":\"fixture-owner\",\"input_ref\":\"media:" + upload
                    + "\",\"source_sha256\":\"" + sha + "\",\"record_client_id\":\"fixture-record\",\"result_kind\":\"recipe-steps-v1\",\"state\":\"running\"}")
                    .getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                try (var stream = exchange.getResponseBody()) { stream.write(body); }
            });
            jobs.createContext("/internal/v1/delivery/uploads/", exchange -> {
                assertEquals("fixture-key", exchange.getRequestHeaders().getFirst("X-Internal-Key"));
                byte[] body;
                if (exchange.getRequestURI().getPath().endsWith("/content")) body = original;
                else body = ("{\"upload_id\":\"" + upload + "\",\"owner_id\":\"fixture-owner\",\"state\":\"finalized\",\"size_bytes\":"
                    + original.length + ",\"sha256\":\"" + sha + "\"}").getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                try (var stream = exchange.getResponseBody()) { stream.write(body); }
            });
            jobs.start();
            try {
                var videos = new VideoStore("http://127.0.0.1:" + jobs.getAddress().getPort(), "fixture-key");
                int[] reads = {0};
                AnalysisOriginalProcessor.Reader fake = (readerUser, client, seconds, times, frames, every) -> {
                    reads[0]++;
                    assertEquals(user, readerUser); assertEquals("fixture-record", client);
                    assertEquals(AnalysisOriginalProcessorTest.thisSeconds(duration), seconds);
                    assertEquals((seconds - 1) / every + 1, times.size());
                    assertEquals(times.size(), frames.size()); assertEquals(1, every);
                    db.update("""
                        INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,
                          seconds,frames,every_s,state,finished_at)
                        VALUES (?,?,?,'synthetic','synthetic','medium','fixture',?,?,?,1,'ok',clock_timestamp())
                        """, read, user, client, "c".repeat(64), seconds, frames.size());
                    String labels = tools.jackson.databind.json.JsonMapper.builder().build().writeValueAsString(
                        times.stream().map(t -> Map.of("t", t, "verb", "fixture", "object", "fixture", "desc", "fixture")).toList());
                    db.update("INSERT INTO app_service.step_read_log(read_id,seconds) VALUES (?,?::jsonb)", read, labels);
                    return Map.of("ok", true, "read_id", read, "model", "synthetic", "recipe", List.of(
                        Map.of("start", 0, "end", 3, "step", "준비"), Map.of("start", 3, "end", seconds, "step", "조리")),
                        "ko", List.of("준비", "조리"));
                };
                boolean[] rejectPublicationOnce = {true};
                var processor = new AnalysisOriginalProcessor(db, videos, txm, fake, true, ffmpeg, ffprobe.isBlank() ? "ffprobe" : ffprobe,
                    "http://127.0.0.1:" + jobs.getAddress().getPort(), "fixture-key", 1, 3600) {
                    @Override BigDecimal probeDuration(Path source) throws Exception {
                        assertArrayEquals(original, Files.readAllBytes(source));
                        return ffprobe.isBlank() ? duration : super.probeDuration(source);
                    }
                    @Override void publish(ProcessIn input, UUID sourceUpload, UUID recordId, UUID readId, String analyzer,
                                           String draftJson, String draftSha, String artifactSha) {
                        if (rejectPublicationOnce[0]) {
                            rejectPublicationOnce[0] = false;
                            throw new IllegalStateException("합성 게시 장애");
                        }
                        super.publish(input, sourceUpload, recordId, readId, analyzer, draftJson, draftSha, artifactSha);
                    }
                };
                var request = new MockHttpServletRequest(); request.setRemoteAddr("127.0.0.1");
                var input = new AnalysisOriginalProcessor.ProcessIn(job, "fixture-owner", "media:" + upload, sha, "fixture-record");
                db.update("UPDATE app_service.record SET duration_s=? WHERE id=?", duration.add(BigDecimal.valueOf(2)), record);
                assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> processor.process("fixture-key", request, input));
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.analysis_processing_attempt WHERE request_id=?", Integer.class, job));
                db.update("UPDATE app_service.record SET duration_s=? WHERE id=?", duration, record);
                assertThrows(IllegalStateException.class, () -> processor.process("fixture-key", request, input));
                assertEquals(1, reads[0]);
                assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.analysis_processing_attempt WHERE request_id=? AND artifact_bytes IS NOT NULL", Integer.class, job));
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.analysis_result_binding WHERE request_id=?", Integer.class, job));
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.analysis_processing_attempt WHERE request_id=? AND failed_reason IS NOT NULL", Integer.class, job),
                    "a stored result whose publication failed is replayed, not a failed reading");
                var restarted = new AnalysisOriginalProcessor(db, videos, txm,
                    (readerUser, client, seconds, times, frames, gap) -> { fail("재시작 뒤 유료 판독 재호출 금지"); return Map.of(); },
                    true, ffmpeg, ffprobe.isBlank() ? "ffprobe" : ffprobe,
                    "http://127.0.0.1:" + jobs.getAddress().getPort(), "fixture-key", 1, 3600) {
                    @Override BigDecimal probeDuration(Path source) { return duration; }
                };
                var first = restarted.process("fixture-key", request, input);
                // A second replay can pass the earlier no-binding check before the first commits.
                var draft = db.queryForMap("SELECT steps::text AS steps,steps_sha256 FROM app_service.step_read_draft WHERE read_id=?", read);
                restarted.publish(input, upload, record, read, (String) first.get("analyzer"),
                    (String) draft.get("steps"), (String) draft.get("steps_sha256"), (String) first.get("artifact_sha256"));
                var again = restarted.process("fixture-key", request, input);
                assertEquals(1, reads[0]);
                assertEquals(first.get("artifact_base64"), again.get("artifact_base64"));
                byte[] artifact = Base64.getDecoder().decode((String) first.get("artifact_base64"));
                assertEquals(first.get("artifact_sha256"), HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(artifact)));
                assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.analysis_result_binding WHERE request_id=?", Integer.class, job));
                assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.step_read_draft WHERE read_id=?", Integer.class, read));
                // S15P31E109-938: a result published on a replay has no frames left to make a cover from; the phone's cover is the one then
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id=?", Integer.class, user));
                var verifier = new AnalysisResultVerificationApi(db, videos, true, "fixture-key");
                var verified = verifier.verify("fixture-key", request,
                    new AnalysisResultVerificationApi.VerifyIn(job, "fixture-owner", "media:" + upload, sha, record, read, (String) first.get("artifact_sha256")));
                assertEquals(true, verified.get("verified"));
            } finally { jobs.stop(0); }
        } finally {
            try (var stream = Files.walk(dir)) {
                stream.sorted(Comparator.reverseOrder()).forEach(path -> { try { Files.deleteIfExists(path); } catch (Exception ignored) { } });
            }
        }
    }

    // S15P31E109-842: the whole path with a real picture whose length is not a whole number of seconds. The stand-in model answers as the
    // real one did on 2026-11-16: its last step ends at the rounded-up second. The registered draft, its first revision and the artifact
    // the request service verifies all end at the recorded length, and the check a rating runs on a saved draft passes.
    @Test void aLastEndOnTheRoundedUpSecondIsCutBeforeTheDraftIsRegistered() throws Exception {
        String ffmpeg = System.getProperty("ffmpeg.test.exe", "ffmpeg");
        Assumptions.assumeTrue(Files.isRegularFile(Path.of(ffmpeg)) || ffmpeg.equals("ffmpeg"));
        Path dir = Files.createTempDirectory("analysis-clamp-integration-");
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE analysis_clamp_fixture");
            String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/analysis_clamp_fixture";
            Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").load().migrate();
            var ds = new DriverManagerDataSource(url, "postgres", "");
            var db = new JdbcTemplate(ds);
            var txm = new DataSourceTransactionManager(ds);
            UUID user = UUID.randomUUID(), record = UUID.randomUUID(), job = UUID.randomUUID(), upload = UUID.randomUUID(), read = UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "fixture-owner", "합성원본");
            Path video = dir.resolve("clamp.mp4");
            Process make = new ProcessBuilder(ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                "testsrc=size=160x90:rate=3", "-t", "7.2", "-pix_fmt", "yuv420p", video.toString()).redirectErrorStream(true).start();
            assertTrue(make.waitFor(30, TimeUnit.SECONDS)); assertEquals(0, make.exitValue());
            var probing = processor(ffmpeg, 1, 3600);
            BigDecimal picture = probing.probeVideoDuration(video, probing.probeDuration(video));
            int seconds = thisSeconds(picture);
            BigDecimal recorded = picture.setScale(3, java.math.RoundingMode.DOWN);   // what the app reports for the same file
            assertTrue(recorded.compareTo(BigDecimal.valueOf(seconds)) < 0 && recorded.compareTo(BigDecimal.valueOf(seconds - 1)) > 0,
                "a picture of a whole number of seconds could not show the cut: " + picture);
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,?,?)",
                record, user, "fixture-record", "합성 요리", LocalDate.now(), recorded);
            byte[] original = Files.readAllBytes(video);
            String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(original));
            HttpServer jobs = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            jobs.createContext("/internal/v1/delivery/jobs/", exchange -> {
                byte[] body = ("{\"request_id\":\"" + job + "\",\"owner_id\":\"fixture-owner\",\"input_ref\":\"media:" + upload
                    + "\",\"source_sha256\":\"" + sha + "\",\"record_client_id\":\"fixture-record\",\"result_kind\":\"recipe-steps-v1\",\"state\":\"running\"}")
                    .getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                try (var stream = exchange.getResponseBody()) { stream.write(body); }
            });
            jobs.createContext("/internal/v1/delivery/uploads/", exchange -> {
                byte[] body;
                if (exchange.getRequestURI().getPath().endsWith("/content")) body = original;
                else body = ("{\"upload_id\":\"" + upload + "\",\"owner_id\":\"fixture-owner\",\"state\":\"finalized\",\"size_bytes\":"
                    + original.length + ",\"sha256\":\"" + sha + "\"}").getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                try (var stream = exchange.getResponseBody()) { stream.write(body); }
            });
            jobs.start();
            try {
                String serviceUrl = "http://127.0.0.1:" + jobs.getAddress().getPort();
                var videos = new VideoStore(serviceUrl, "fixture-key");
                AnalysisOriginalProcessor.Reader model = (readerUser, client, secs, times, frames, every) -> {
                    assertEquals(seconds, secs);
                    db.update("""
                        INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,
                          seconds,frames,every_s,state,finished_at)
                        VALUES (?,?,?,'synthetic','synthetic','medium','fixture',?,?,?,1,'ok',clock_timestamp())
                        """, read, user, client, "c".repeat(64), secs, frames.size());
                    String labels = tools.jackson.databind.json.JsonMapper.builder().build().writeValueAsString(
                        times.stream().map(t -> Map.of("t", t, "verb", "fixture", "object", "fixture", "desc", "fixture")).toList());
                    db.update("INSERT INTO app_service.step_read_log(read_id,seconds) VALUES (?,?::jsonb)", read, labels);
                    // the model counts whole seconds: its last picture stands for [secs-1, secs), so its last step ends at secs
                    return Map.of("ok", true, "read_id", read, "model", "synthetic", "recipe", List.of(
                        Map.of("start", 0, "end", 3, "step", "준비"), Map.of("start", 3, "end", secs, "step", "조리")),
                        "ko", List.of("준비", "조리"));
                };
                var processor = new AnalysisOriginalProcessor(db, videos, txm, model, true, ffmpeg, "ffprobe", serviceUrl, "fixture-key", 1, 3600);
                var request = new MockHttpServletRequest(); request.setRemoteAddr("127.0.0.1");
                var input = new AnalysisOriginalProcessor.ProcessIn(job, "fixture-owner", "media:" + upload, sha, "fixture-record");
                var out = processor.process("fixture-key", request, input);

                BigDecimal lastEnd = db.queryForObject("SELECT (steps->-1->>'end_s')::numeric FROM app_service.step_read_draft WHERE read_id=?", BigDecimal.class, read);
                assertEquals(0, recorded.compareTo(lastEnd), "the registered draft ends where the recorded video ends, not at " + seconds + ": " + lastEnd);
                assertEquals(0, new BigDecimal("3").compareTo(db.queryForObject("SELECT (steps->0->>'end_s')::numeric FROM app_service.step_read_draft WHERE read_id=?", BigDecimal.class, read)));
                assertEquals("server-original-v1", db.queryForObject("SELECT postprocess_version FROM app_service.step_read_draft WHERE read_id=?", String.class, read));
                assertEquals(Boolean.TRUE, db.queryForObject("""
                    SELECT r.steps = d.steps FROM app_service.step_revision r JOIN app_service.step_read_draft d ON d.read_id=r.read_id WHERE r.record_id=? AND r.revision=1
                    """, Boolean.class, record), "the first revision is the draft");
                var mapper = tools.jackson.databind.json.JsonMapper.builder().build();
                var artifact = mapper.readTree(Base64.getDecoder().decode((String) out.get("artifact_base64")));
                assertEquals(0, recorded.compareTo(artifact.get("steps").get(1).get("end_s").decimalValue()), "the artifact the app opens ends there too");
                // the request service publishes only when the artifact's steps equal the ones the app service verifies
                var verifier = new AnalysisResultVerificationApi(db, videos, true, "fixture-key");
                var verified = verifier.verify("fixture-key", request, new AnalysisResultVerificationApi.VerifyIn(job, "fixture-owner",
                    "media:" + upload, sha, record, read, (String) out.get("artifact_sha256")));
                assertEquals(artifact.get("steps"), verified.get("steps"), "the cut numbers read back as the same JSON numbers");
                // what a rating runs on the saved draft
                var saved = mapper.readValue(db.queryForObject("SELECT steps::text FROM app_service.step_read_draft WHERE read_id=?", String.class, read),
                    new tools.jackson.core.type.TypeReference<List<Map<String, Object>>>() { });
                RatingApi.checkDraft(saved, recorded.doubleValue());

                // S15P31E109-938: the first step (0-3 s) gave the record its cover, the frame at 60% of it (1.8 s -> frame 1), 480 px wide at most
                byte[] cover = db.queryForObject("SELECT jpeg FROM app_service.record_cover WHERE user_id=? AND client_id=?", byte[].class, user, "fixture-record");
                assertTrue(RecordCoverApi.isJpeg(cover) && cover.length <= RecordCoverApi.MAX_BYTES);
                var coverImage = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(cover));
                assertEquals(160, coverImage.getWidth(), "a frame narrower than 480 px keeps its width");
                // a cover that is already there (the phone's, or an album photo) is not replaced by the server's
                byte[] phone = coverFixture(320, 180, java.awt.Color.RED);
                db.update("UPDATE app_service.record_cover SET jpeg=? WHERE user_id=? AND client_id=?", phone, user, "fixture-record");
                Path again = Files.createTempDirectory(dir, "frames-");
                var frames = processor.extract(video, again, seconds, 1);
                processor.firstStepCover(user, "fixture-record", artifactSteps(artifact), frames, 1);
                assertArrayEquals(phone, db.queryForObject("SELECT jpeg FROM app_service.record_cover WHERE user_id=? AND client_id=?", byte[].class, user, "fixture-record"));
                // a record with no cover gets one; a deleted record does not
                db.update("DELETE FROM app_service.record_cover WHERE user_id=?", user);
                db.update("INSERT INTO app_service.record_tombstone(user_id,client_id) VALUES (?,?)", user, "fixture-record");
                processor.firstStepCover(user, "fixture-record", artifactSteps(artifact), frames, 1);
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id=?", Integer.class, user), "no cover for a deleted record");
                db.update("DELETE FROM app_service.record_tombstone WHERE user_id=?", user);
                processor.firstStepCover(user, "fixture-record", artifactSteps(artifact), frames, 1);
                assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id=?", Integer.class, user));
                // GET /records reports it, so a phone with no picture asks for it (has_cover)
                assertEquals(Boolean.TRUE, db.queryForObject(
                    "SELECT EXISTS (SELECT 1 FROM app_service.record_cover c JOIN app_service.record r ON c.user_id=r.user_id AND c.client_id=r.client_id WHERE r.id=?)", Boolean.class, record));
            } finally { jobs.stop(0); }
        } finally {
            try (var stream = Files.walk(dir)) {
                stream.sorted(Comparator.reverseOrder()).forEach(path -> { try { Files.deleteIfExists(path); } catch (Exception ignored) { } });
            }
        }
    }

    // S15P31E109-938: which frame stands for the first step, and the JPEG made of it
    @Test void theFirstStepsCoverIsTheFrameAtSixtyPercentOfIt() {
        assertEquals(6, AnalysisOriginalProcessor.coverFrame(Map.of("start_s", 0, "end_s", 10), 1, 100));
        assertEquals(2, AnalysisOriginalProcessor.coverFrame(Map.of("start_s", new BigDecimal("0"), "end_s", new BigDecimal("10")), 3, 100), "6 s with a frame every 3 s");
        assertEquals(4, AnalysisOriginalProcessor.coverFrame(Map.of("start_s", 0, "end_s", 10), 1, 5), "never past the last frame");
    }

    @Test void aCoverIsAtMost480WideAndAJpegTheCoverApiTakes() throws Exception {
        byte[] wide = AnalysisOriginalProcessor.coverJpeg(coverFixture(1920, 1080, java.awt.Color.ORANGE));
        assertTrue(RecordCoverApi.isJpeg(wide) && wide.length <= RecordCoverApi.MAX_BYTES);
        var img = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(wide));
        assertEquals(480, img.getWidth()); assertEquals(270, img.getHeight());
        var tall = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(AnalysisOriginalProcessor.coverJpeg(coverFixture(1080, 1920, java.awt.Color.GREEN))));
        assertEquals(480, tall.getWidth()); assertEquals(853, tall.getHeight());
        assertNull(AnalysisOriginalProcessor.coverJpeg("not a picture".getBytes(StandardCharsets.UTF_8)));
    }

    private static byte[] coverFixture(int w, int h, java.awt.Color color) {
        try {
            var img = new java.awt.image.BufferedImage(w, h, java.awt.image.BufferedImage.TYPE_INT_RGB);
            var g = img.createGraphics(); g.setColor(color); g.fillRect(0, 0, w, h); g.setColor(java.awt.Color.BLACK); g.drawLine(0, 0, w, h); g.dispose();
            var out = new java.io.ByteArrayOutputStream();
            javax.imageio.ImageIO.write(img, "jpg", out);
            return out.toByteArray();
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    private static List<Map<String, Object>> artifactSteps(tools.jackson.databind.JsonNode artifact) {
        var steps = new java.util.ArrayList<Map<String, Object>>();
        for (var st : artifact.get("steps")) steps.add(Map.of("start_s", st.get("start_s").decimalValue(), "end_s", st.get("end_s").decimalValue()));
        return steps;
    }

    private static int thisSeconds(BigDecimal duration) { return duration.setScale(0, java.math.RoundingMode.CEILING).intValueExact(); }

    private static BigDecimal actualDuration(String ffprobe, Path video) throws Exception {
        assertFalse(ffprobe.isBlank(), "실제 영상 시험은 ffprobe 경로가 필요하다");
        Process probe = new ProcessBuilder(ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", video.toString()).redirectErrorStream(true).start();
        assertTrue(probe.waitFor(30, TimeUnit.SECONDS)); assertEquals(0, probe.exitValue());
        return new BigDecimal(new String(probe.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip());
    }

    private static AnalysisOriginalProcessor processor(String ffmpeg, int every, int frameLimit) {
        return new AnalysisOriginalProcessor(mock(JdbcTemplate.class), mock(VideoStore.class),
            mock(PlatformTransactionManager.class), (user, client, seconds, times, frames, gap) -> Map.of(),
            true, ffmpeg, "ffprobe", "http://127.0.0.1:1", "fixture-key", every, frameLimit);
    }
}
