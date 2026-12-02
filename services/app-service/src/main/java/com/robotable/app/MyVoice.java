package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 내 목소리로 숏폼 해설 (S15P31E109-549).
 * <ul>
 *   <li>사용자: 앱 안에서 녹음하거나(S15P31E109-890, 마이크는 그 화면에서만 쓴다) 녹음 앱으로 만든 파일을 올린다. 화면의 동의 문장을 읽은
 *       녹음이어야 하고, 서버는 3~15초 녹음을 받아 잡음을 줄이고 앞뒤 무음을 뗀 32 kHz 모노 WAV 로 바꿔 둔다({@link #toWav}, {@link VoiceClean}).
 *       저장하는 참고 음성은 3~9.5초: 작업기의 GPT-SoVITS 가 3~10초만 받아서 길면 9.5초 아래의 가장 조용한 자리에서 끊는다.
 *       올린 원본은 변환 중 임시 폴더에만 있다가 지워지고 따로 보관하지 않는다. 언제든 지울 수 있다.</li>
 *   <li>작업기: GPU 가 있는 컴퓨터(GPT-SoVITS)가 {@code VOICE_WORKER_TOKEN} 으로 작업을 가져가 문장마다 WAV 를 돌려준다.
 *       토큰이 비어 있으면 작업기 길은 닫힌다.</li>
 *   <li>숏폼: {@link ShortVoice} 가 voice=mine 일 때 {@link #narrate} 를 부른다. 작업기가 최근에 오지 않았거나 시간이 넘으면
 *       null 을 돌려 기본 목소리로 넘어간다(숏폼은 늘 나온다).</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/app/v1/publish/voice")
class MyVoice {
    private static final Logger log = LoggerFactory.getLogger(MyVoice.class);
    static final String CONSENT = "제 목소리를 쿠킹테이블 숏폼 해설에 쓰는 데 동의합니다.";
    static final String PROMPT = CONSENT + " 오늘도 맛있는 요리 같이 만들어 봐요.";
    static final String PAPER_PROMPT = "오늘도 맛있는 요리 같이 만들어 봐요.";
    static final double MIN_S = 3, MAX_S = 15;
    static final long WORKER_FRESH_MS = 90_000;   // 작업기가 이보다 오래 안 오면 꺼진 것으로 본다

    private final JdbcTemplate db;
    private final AppApi app;
    private final String ffmpeg;
    private final byte[] token;
    private final long waitMs;
    private final JsonMapper json = JsonMapper.builder().build();
    @org.springframework.beans.factory.annotation.Autowired(required=false) RewardApi paperPolicy;
    final AtomicLong lastPoll = new AtomicLong(0);
    /** how long converting an upload may take before ffmpeg is killed; tests make it short */
    long ffmpegSeconds = 60;
    /** how long the noise reduction may take; when it takes longer or fails, the recording is kept without it (S15P31E109-890) */
    long denoiseSeconds = 30;
    /** any audio -> 32 kHz mono, with the rumble below 80 Hz cut (the noise reduction, trimming and level follow in {@link VoiceClean}) */
    static final String DECODE_FILTER = "aformat=sample_rates=32000:channel_layouts=mono,highpass=f=80";

    MyVoice(JdbcTemplate db, AppApi app, @Value("${FFMPEG:ffmpeg}") String ffmpeg, @Value("${VOICE_WORKER_TOKEN:}") String token,
            @Value("${VOICE_WAIT_SECONDS:150}") int waitSeconds) {
        this.db = db; this.app = app; this.ffmpeg = ffmpeg;
        this.token = token == null ? new byte[0] : token.strip().getBytes(StandardCharsets.UTF_8);
        this.waitMs = Math.max(5, waitSeconds) * 1000L;
    }

    boolean workerOnline() { return token.length > 0 && System.currentTimeMillis() - lastPoll.get() < WORKER_FRESH_MS; }

    // ---------- 사용자 ----------
    @GetMapping("/mine")
    Map<String, Object> mine(@Caller.Owner String owner,@RequestParam(required=false) String paper_test_campaign_id) {
        UUID user = app.userId(owner);
        boolean paper=paper_test_campaign_id!=null;
        if(paper) requirePaperPolicy(paper_test_campaign_id);
        var rows = db.queryForList("SELECT seconds, created_at FROM app_service.my_voice WHERE user_id = ?", user);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("registered", !rows.isEmpty());
        if (!rows.isEmpty()) { out.put("seconds", rows.get(0).get("seconds")); out.put("created_at", rows.get(0).get("created_at")); }
        out.put("worker_online", workerOnline());
        out.put("consent_text", paper ? null : CONSENT);
        out.put("prompt_text", paper ? PAPER_PROMPT : PROMPT);
        return out;
    }

    /** 녹음 파일 하나와 동의. 같은 사람이 다시 올리면 바꾼다. */
    @PutMapping(value = "/mine", consumes = "multipart/form-data")
    Map<String, Object> register(@Caller.Owner String owner, @RequestParam("audio") MultipartFile audio,
                                 @RequestParam(name = "consent", defaultValue = "false") boolean consent,
                                 @RequestParam(required=false) String paper_test_campaign_id) throws Exception {
        UUID user = app.userId(owner);
        boolean paper=paper_test_campaign_id!=null;
        if(paper && consent) throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"ambiguous consent source");
        if(paper) requirePaperPolicy(paper_test_campaign_id);
        else if (!consent) throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "consent is required");
        if (audio.isEmpty() || audio.getSize() > 20L << 20) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "up to 20 MB");
        byte[] wav = toWav(audio.getBytes());
        double seconds = (wav.length - 44) / 2.0 / 32000;
        if (seconds < MIN_S || seconds > MAX_S)
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the recording must be " + (int) MIN_S + "-" + (int) MAX_S + " seconds");
        if(paper) requirePaperPolicy(paper_test_campaign_id);
        int saved=db.update("""
            INSERT INTO app_service.my_voice(user_id, ref_wav, seconds, prompt_text, consent_text, consent_at, consent_source, policy_campaign_id, policy_applied_at)
            SELECT ?, ?, ?, ?, ?, CASE WHEN ? THEN NULL ELSE clock_timestamp() END, ?, ?, CASE WHEN ? THEN clock_timestamp() ELSE NULL END
            WHERE NOT ? OR EXISTS (SELECT 1 FROM reward.campaign c WHERE c.id=? AND c.paper_test AND c.consent_basis='recruitment_only'
              AND c.id=(SELECT id FROM reward.campaign WHERE starts_at<=clock_timestamp() AND ends_at>clock_timestamp()
                AND spent<budget ORDER BY starts_at DESC LIMIT 1))
            ON CONFLICT (user_id) DO UPDATE SET ref_wav = EXCLUDED.ref_wav, seconds = EXCLUDED.seconds, prompt_text = EXCLUDED.prompt_text,
              consent_text = EXCLUDED.consent_text, consent_at = EXCLUDED.consent_at, consent_source=EXCLUDED.consent_source,
              policy_campaign_id=EXCLUDED.policy_campaign_id, policy_applied_at=EXCLUDED.policy_applied_at, created_at = clock_timestamp()
            WHERE my_voice.consent_source=EXCLUDED.consent_source AND my_voice.policy_campaign_id IS NOT DISTINCT FROM EXCLUDED.policy_campaign_id""",
            user, wav, seconds, paper?PAPER_PROMPT:PROMPT, paper?null:CONSENT, paper, paper?"paper_test":"app_click", paper?paper_test_campaign_id:null, paper, paper,paper_test_campaign_id);
        if(saved==0)throw new ResponseStatusException(HttpStatus.CONFLICT,"existing voice provenance differs");
        log.info("my voice registered: {} s", String.format(java.util.Locale.ROOT, "%.1f", seconds));
        return Map.of("registered", true, "seconds", seconds);
    }

    private void requirePaperPolicy(String campaign) {
        if(paperPolicy==null || !Boolean.TRUE.equals(paperPolicy.paperTestPolicy(campaign).getBody().get("active")))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"paper test policy unavailable");
    }

    @DeleteMapping("/mine")
    ResponseEntity<Void> remove(@Caller.Owner String owner) {
        UUID user = app.userId(owner);
        delete(user);
        return ResponseEntity.noContent().build();
    }

    /** 녹음과 그 사람의 작업·결과를 모두 지운다 (계정 삭제에서도 부른다) */
    void delete(UUID user) {
        db.update("DELETE FROM app_service.voice_job WHERE user_id = ?", user);   // voice_take 는 함께 지워진다
        db.update("DELETE FROM app_service.my_voice WHERE user_id = ?", user);
    }

    /**
     * 올린 소리를 32 kHz 모노 16비트 WAV 로: 풀기와 80Hz 아래 걷어내기(ffmpeg) → 잡음 줄이기(ffmpeg afftdn, 실패하면 건너뜀) →
     * 앞뒤 무음 자르기와 소리 크기 맞추기({@link VoiceClean}). 소리 파일이 아니거나 소리가 없으면 422. 올린 원본은 임시 폴더에서만 쓰고 지운다.
     */
    byte[] toWav(byte[] in) throws Exception {
        Path dir = Files.createTempDirectory("myvoice");
        try {
            Path src = dir.resolve("in.bin"), pre = dir.resolve("pre.wav"), out = dir.resolve("out.wav");
            Files.write(src, in);
            // S15P31E109-558: the output goes to a file and only the wait has the time limit (Exec). Reading ffmpeg's pipe to the end first
            // meant a hung ffmpeg held this request thread forever.
            // S15P31E109-890: "-t 30" keeps a very long file from filling the memory (it is refused below as longer than 15 s anyway).
            // The old chain silenceremove,areverse,silenceremove,areverse,loudnorm did not finish on a noisy WAV/MP3 (see VoiceClean), so only
            // the decode, the high-pass and the noise reduction are ffmpeg's job now; the trimming and the level are computed in VoiceClean.
            Exec.Done ran = run(List.of(ffmpeg, "-nostdin", "-v", "error", "-y", "-i", src.toString(), "-vn", "-t", "30", "-af", DECODE_FILTER, "-ac", "1", "-ar", "32000",
                "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact", pre.toString()), dir);
            if (ran.timedOut()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "could not read the audio");
            short[] x = ran.exit() == 0 && Files.exists(pre) ? VoiceClean.pcm(Files.readAllBytes(pre)) : null;
            if (x == null || x.length == 0) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "not an audio file");
            double noiseBefore = VoiceClean.noiseFloorDb(x);
            x = denoise(x, pre, out, dir);
            VoiceClean.Result r;
            try { r = VoiceClean.trimAndLevel(x); }
            catch (IllegalArgumentException e) { throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "no sound in the recording"); }
            // the 15 s limit is on the recording the person made (after the silence at both ends is cut); what is stored is cut again to VoiceClean.REF_CUT_S when it is over REF_KEEP_S
            if (r.trimmed() > MAX_S * VoiceClean.RATE) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the recording must be " + (int) MIN_S + "-" + (int) MAX_S + " seconds");
            var loc = java.util.Locale.ROOT;
            log.info("my voice cleaned{}: noise {} -> {} dB, voice {} dB, level {} dB, {} s kept of {} s", r.capped() ? " (end cut to fit GPT-SoVITS' 10 s)" : "", String.format(loc, "%.0f", noiseBefore), String.format(loc, "%.0f", r.noiseDb()),
                String.format(loc, "%.0f", r.speechDb()), String.format(loc, "%+.1f", r.gainDb()), String.format(loc, "%.1f", r.pcm().length / (double) VoiceClean.RATE),
                String.format(loc, "%.1f", x.length / (double) VoiceClean.RATE));
            return VoiceClean.wav(r.pcm());
        } finally {
            try (var s = Files.walk(dir)) { s.sorted(java.util.Comparator.reverseOrder()).forEach(f -> f.toFile().delete()); }
        }
    }

    /** the noise reduction is an improvement, not a condition: when it is not needed, fails or takes too long, the recording goes on without it */
    private short[] denoise(short[] x, Path pre, Path out, Path dir) {
        String af = VoiceClean.denoiseFilter(x);
        if (af == null) return x;
        try {
            Exec.Done d = runDenoise(List.of(ffmpeg, "-nostdin", "-v", "error", "-y", "-i", pre.toString(), "-af", af, "-ac", "1", "-ar", "32000",
                "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact", out.toString()), dir);
            short[] y = d.timedOut() || d.exit() != 0 || !Files.exists(out) ? null : VoiceClean.pcm(Files.readAllBytes(out));
            if (y != null && y.length >= x.length / 2) return y;   // it changes the level of the noise, not the length
            log.warn("my voice noise reduction skipped (ffmpeg {})", d.timedOut() ? "timed out" : "exit " + d.exit());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception e) {
            log.warn("my voice noise reduction skipped: {}", e.getClass().getSimpleName());
        }
        return x;
    }

    /** one ffmpeg run in the upload's folder (its output goes to ffmpeg.log there); tests replace it with a program that hangs */
    Exec.Done run(List<String> cmd, Path dir) throws Exception {
        return Exec.run(cmd, dir, dir.resolve("ffmpeg.log"), ffmpegSeconds);
    }

    /** the noise reduction run (denoise.log); tests replace it to see the recording kept when it fails */
    Exec.Done runDenoise(List<String> cmd, Path dir) throws Exception {
        return Exec.run(cmd, dir, dir.resolve("denoise.log"), denoiseSeconds);
    }

    // ---------- 작업기 ----------
    void checkWorker(String given) {
        byte[] g = given == null ? new byte[0] : given.getBytes(StandardCharsets.UTF_8);
        if (token.length == 0 || !MessageDigest.isEqual(token, g)) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
    }

    /** 가장 오래 기다린 작업 하나(없으면 204). 녹음은 base64 로 함께 준다. */
    @PostMapping("/worker/next")
    ResponseEntity<Map<String, Object>> next(@RequestHeader(name = "X-Voice-Worker-Token", required = false) String given) throws Exception {
        checkWorker(given);
        lastPoll.set(System.currentTimeMillis());
        db.update("UPDATE app_service.voice_job SET state = 'expired' WHERE state IN ('queued', 'working') AND created_at < now() - interval '10 minutes'");
        var rows = db.queryForList("""
            UPDATE app_service.voice_job j SET state = 'working', picked_at = clock_timestamp()
             WHERE id = (SELECT id FROM app_service.voice_job WHERE state = 'queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING j.id, j.user_id, j.texts::text AS texts""");
        if (rows.isEmpty()) return ResponseEntity.noContent().build();
        var job = rows.get(0);
        var v = db.queryForList("SELECT ref_wav, prompt_text FROM app_service.my_voice WHERE user_id = ?", job.get("user_id"));
        if (v.isEmpty()) {   // 그사이 녹음을 지웠다
            db.update("UPDATE app_service.voice_job SET state = 'failed', error = 'no voice' WHERE id = ?", job.get("id"));
            return ResponseEntity.noContent().build();
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("id", job.get("id"));
        out.put("texts", json.readTree((String) job.get("texts")));
        out.put("prompt_text", v.get(0).get("prompt_text"));
        out.put("ref_wav", Base64.getEncoder().encodeToString((byte[]) v.get(0).get("ref_wav")));
        return ResponseEntity.ok(out);
    }

    record Done(List<TakeIn> takes, String error) {}
    record TakeIn(int slot, String wav) {}

    /** 문장마다 WAV(base64). takes 가 비었거나 error 가 있으면 실패로 적는다. */
    @PostMapping("/worker/{id}/done")
    Map<String, Object> done(@RequestHeader(name = "X-Voice-Worker-Token", required = false) String given, @PathVariable long id, @RequestBody Done in) {
        checkWorker(given);
        lastPoll.set(System.currentTimeMillis());
        var state = db.queryForList("SELECT state FROM app_service.voice_job WHERE id = ?", String.class, id);
        if (state.isEmpty() || !"working".equals(state.get(0))) return Map.of("ok", false, "state", state.isEmpty() ? "gone" : state.get(0));
        int saved = 0;
        if (in.takes() != null) for (TakeIn t : in.takes()) {
            if (t == null || t.wav() == null || t.slot() < 0) continue;
            byte[] wav = Base64.getDecoder().decode(t.wav());
            if (ShortVoice.trim(t.slot(), wav) == null) continue;   // WAV 가 아니거나 소리가 없다
            db.update("INSERT INTO app_service.voice_take(job_id, slot, wav) VALUES (?, ?, ?) ON CONFLICT DO NOTHING", id, t.slot(), wav);
            saved++;
        }
        boolean ok = saved > 0 && (in.error() == null || in.error().isBlank());
        db.update("UPDATE app_service.voice_job SET state = ?, error = ?, done_at = clock_timestamp() WHERE id = ?",
            ok ? "done" : "failed", ok ? null : (in.error() == null ? "no takes" : in.error().substring(0, Math.min(300, in.error().length()))), id);
        return Map.of("ok", ok, "saved", saved);
    }

    // ---------- 숏폼에서 ----------
    record Line(int slot, byte[] wav) {}

    /**
     * 칸마다 한 문장을 내 목소리로. 녹음이 없거나 작업기가 꺼져 있거나 시간이 넘으면 null (기본 목소리로 넘어간다).
     * 결과 음성은 돌려준 뒤 작업과 함께 지운다.
     */
    List<Line> narrate(UUID user, List<String> texts) {
        try {
            if (!workerOnline()) return null;
            if (db.queryForList("SELECT 1 FROM app_service.my_voice WHERE user_id = ?", user).isEmpty()) return null;
            Long id = db.queryForObject("INSERT INTO app_service.voice_job(user_id, texts) VALUES (?, ?::jsonb) RETURNING id", Long.class,
                user, json.writeValueAsString(texts));
            long until = System.currentTimeMillis() + waitMs;
            String state = "queued";
            while (System.currentTimeMillis() < until) {
                state = db.queryForObject("SELECT state FROM app_service.voice_job WHERE id = ?", String.class, id);
                if (!"queued".equals(state) && !"working".equals(state)) break;
                Thread.sleep(500);
            }
            List<Line> out = new ArrayList<>();
            if ("done".equals(state))
                for (var r : db.queryForList("SELECT slot, wav FROM app_service.voice_take WHERE job_id = ? ORDER BY slot", id))
                    out.add(new Line(((Number) r.get("slot")).intValue(), (byte[]) r.get("wav")));
            else db.update("UPDATE app_service.voice_job SET state = 'expired' WHERE id = ? AND state IN ('queued', 'working')", id);
            db.update("DELETE FROM app_service.voice_job WHERE id = ?", id);   // 결과 음성은 남기지 않는다
            log.info("my voice narration: {} ({} lines)", state, out.size());
            return out.isEmpty() ? null : out;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return null;
        } catch (Exception e) {
            log.warn("my voice narration failed: {}", e.getClass().getSimpleName());
            return null;
        }
    }
}
