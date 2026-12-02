package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import java.util.Random;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.web.server.ResponseStatusException;

/**
 * 내 목소리 참고 음성 정리 (S15P31E109-890): 올린 소리의 잡음을 줄이고 앞뒤 무음을 떼고 크기를 맞춘다.
 * 사람 목소리 대신 "목소리 비슷한" 합성 신호(성문 펄스열을 모음 공명 세 개에 통과 + 음절 박자의 크기 변화)에 잡음을 섞어 쓴다.
 * 깨끗한 신호를 정확히 아니까 처리한 소리가 그 신호에 얼마나 가까운지(SNR)를 잴 수 있다. 실제 사람 목소리에 대한 주장은 아니다.
 * DB·네트워크는 쓰지 않고 ffmpeg 만 필요하다(없으면 건너뜀).
 */
class MyVoiceCleanupTest {
    static final int SR32 = VoiceClean.RATE;

    @BeforeAll static void needFfmpeg() { Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed"); }

    // ---------- 합성 신호 ----------
    record Voice(double[] x, boolean[] active) {}

    /** 음절마다 모음(공명 3개)을 바꾸는 목소리 비슷한 신호. 음절 4~5개/초, 사이에 짧은 틈과 가끔 긴 쉼 */
    static Voice voice(double seconds, int sr, double f0, long seed) {
        Random g = new Random(seed);
        int n = (int) (seconds * sr);
        double[] out = new double[n];
        boolean[] act = new boolean[n];
        double[][] vowels = {{800, 1200, 2500}, {300, 2300, 3000}, {320, 800, 2500}, {500, 1900, 2600}, {500, 900, 2500}};
        double[] bw = {90, 120, 160};
        double t = 0;
        while (t < seconds - 0.05) {
            double dur = 0.14 + g.nextDouble() * 0.12;
            if (t + dur > seconds) break;
            int i0 = (int) (t * sr), m = (int) ((t + dur) * sr) - i0;
            double[] y = new double[m];
            double ph = 0, tilt = 0;
            for (int i = 0; i < m; i++) {
                double tt = i / (double) sr;
                double f = f0 * (1 + 0.06 * Math.sin(2 * Math.PI * 5.0 * tt) + 0.12 * Math.sin(2 * Math.PI * 0.7 * (t + tt) + seed));   // 떨림 + 억양
                ph += f / sr;
                tilt = 0.15 * (1.0 - 2.0 * (ph - Math.floor(ph))) + 0.85 * tilt;                                                      // 톱니파 + 높은 소리 줄이기
                y[i] = tilt;
            }
            double[] v = vowels[g.nextInt(vowels.length)];
            for (int k = 0; k < 3; k++) {
                double r = Math.exp(-Math.PI * bw[k] / sr), th = 2 * Math.PI * v[k] / sr, a1 = -2 * r * Math.cos(th), a2 = r * r, y1 = 0, y2 = 0;
                for (int i = 0; i < m; i++) { double o = (1 - r) * y[i] - a1 * y1 - a2 * y2; y2 = y1; y1 = o; y[i] = o; }
            }
            for (int i = 0; i < m; i++) {
                double env = Math.pow(0.5 - 0.5 * Math.cos(2 * Math.PI * (i + 0.5) / m), 0.7);
                out[i0 + i] += y[i] * env;
                act[i0 + i] = env > 0.15;
            }
            t += dur + 0.03 + g.nextDouble() * 0.06;
            if (g.nextDouble() < 0.18) t += 0.25 + g.nextDouble() * 0.2;
        }
        return new Voice(out, act);
    }

    static double rms(double[] x, boolean[] mask) {
        double s = 0; int c = 0;
        for (int i = 0; i < x.length; i++) if (mask == null || mask[i]) { s += x[i] * x[i]; c++; }
        return Math.sqrt(s / Math.max(1, c));
    }

    static double db(double amp) { return 20 * Math.log10(amp + 1e-30); }

    /** 2극 저역 통과(RBJ) */
    static double[] lowpass(double[] x, double hz, int sr) {
        double w = 2 * Math.PI * hz / sr, alpha = Math.sin(w) / (2 * 0.7071), c = Math.cos(w);
        double b0 = (1 - c) / 2, b1 = 1 - c, b2 = b0, a0 = 1 + alpha, a1 = -2 * c, a2 = 1 - alpha;
        double[] y = new double[x.length];
        double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
        for (int i = 0; i < x.length; i++) {
            double o = (b0 * x[i] + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0;
            x2 = x1; x1 = x[i]; y2 = y1; y1 = o; y[i] = o;
        }
        return y;
    }

    /** kind: "white" 쉬익 하는 잡음 / "hvac" 낮은 웅웅 소리 + 60Hz 전원 소리와 배음 + 약한 쉬익 소리 */
    static double[] noise(String kind, int n, int sr, long seed) {
        Random g = new Random(seed);
        double[] w = new double[n];
        for (int i = 0; i < n; i++) w[i] = g.nextGaussian();
        if (kind.equals("white")) return w;
        double[] lo = lowpass(lowpass(w, 400, sr), 400, sr);
        double sd = rms(lo, null);
        double[] out = new double[n];
        double[] w2 = new double[n];
        Random g2 = new Random(seed + 1);
        for (int i = 0; i < n; i++) w2[i] = g2.nextGaussian();
        for (int i = 0; i < n; i++) {
            double t = i / (double) sr, hum = 0;
            for (int k = 1; k <= 5; k++) hum += 0.6 / k * Math.sin(2 * Math.PI * 60 * k * t + k);
            out[i] = lo[i] / sd * 0.6 + hum * 0.35 + 0.15 * w2[i];
        }
        return out;
    }

    record Case(double[] clean, double[] noisy) {}

    /** 앞 lead초 · 말 speech초 · 뒤 tail초. 말하는 곳의 세기를 -22dBFS 로 두고 잡음을 snr(dB) 아래로 섞는다 */
    static Case make(String kind, double snrDb, int sr, double f0, long seed, double lead, double speech, double tail) {
        Voice v = voice(speech, sr, f0, seed);
        double k = Math.pow(10, -22.0 / 20) / rms(v.x(), v.active());
        int n0 = (int) (lead * sr), n1 = (int) (tail * sr), n = n0 + v.x().length + n1;
        double[] clean = new double[n];
        for (int i = 0; i < v.x().length; i++) clean[n0 + i] = v.x()[i] * k;
        double[] noisy = clean.clone();
        if (kind != null && !kind.equals("none")) {
            double[] nz = noise(kind, n, sr, seed + 100);
            double scale = Math.pow(10, (-22.0 - snrDb) / 20) / rms(nz, null);
            for (int i = 0; i < n; i++) noisy[i] += nz[i] * scale;
        }
        return new Case(clean, noisy);
    }

    static byte[] wav(double[] x, int sr) {
        ByteBuffer out = ByteBuffer.allocate(44 + 2 * x.length).order(ByteOrder.LITTLE_ENDIAN);
        out.putInt(0x46464952).putInt(36 + 2 * x.length).putInt(0x45564157).putInt(0x20746d66).putInt(16).putShort((short) 1).putShort((short) 1)
           .putInt(sr).putInt(sr * 2).putShort((short) 2).putShort((short) 16).putInt(0x61746164).putInt(2 * x.length);
        for (double v : x) out.putShort((short) Math.max(-32768, Math.min(32767, Math.round(v * 32767))));
        return out.array();
    }

    // ---------- ffmpeg 보조 ----------
    static byte[] ffmpeg(byte[] in, String inName, String outName, String... args) throws Exception {
        Path dir = Files.createTempDirectory("vctest");
        try {
            Files.write(dir.resolve(inName), in);
            var cmd = new java.util.ArrayList<>(List.of("ffmpeg", "-nostdin", "-v", "error", "-y", "-i", dir.resolve(inName).toString()));
            cmd.addAll(List.of(args));
            cmd.add(dir.resolve(outName).toString());
            Exec.Done d = Exec.run(cmd, dir, dir.resolve("log.txt"), 60);
            assertFalse(d.timedOut(), "ffmpeg timed out");
            assertEquals(0, d.exit(), d.tail());
            return Files.readAllBytes(dir.resolve(outName));
        } finally {
            try (var s = Files.walk(dir)) { s.sorted(java.util.Comparator.reverseOrder()).forEach(f -> f.toFile().delete()); }
        }
    }

    /** 서버의 첫 단계(풀기 + 80Hz 아래 걷어내기)만 거친 소리 */
    static double[] decoded(byte[] in, String inName) throws Exception {
        byte[] w = ffmpeg(in, inName, "o.wav", "-vn", "-af", MyVoice.DECODE_FILTER, "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact");
        return toDouble(VoiceClean.pcm(w));
    }

    static double[] toDouble(short[] x) { double[] d = new double[x.length]; for (int i = 0; i < x.length; i++) d[i] = x[i] / 32768.0; return d; }

    static MyVoice voiceService() { return new MyVoice(null, null, "ffmpeg", "", 150); }

    // ---------- 척도 ----------
    /** y[n] ~ g * ref[n + lag] 가 되는 lag: 1ms 크기 곡선으로 대충 찾고 전체 해상도로 다듬는다 */
    static int align(double[] ref, double[] y) {
        int k = SR32 / 1000;
        double[] er = envelope(ref, k), ey = envelope(y, k);
        double mr = mean(er), my = mean(ey);
        int maxLag = 3000, best = 0;
        double bestScore = -1e300;
        for (int L = -maxLag; L <= maxLag; L++) {
            double s = 0;
            int a0 = Math.max(0, -L), a1 = Math.min(ey.length, er.length - L);
            for (int m = a0; m < a1; m++) s += (er[m + L] - mr) * (ey[m] - my);
            if (s > bestScore) { bestScore = s; best = L; }
        }
        int fine = best * k;
        double fs = -1e300;
        for (int L = best * k - k; L <= best * k + k; L++) {
            int a0 = Math.max(0, -L), a1 = Math.min(y.length, ref.length - L);
            double s = 0;
            for (int i = a0; i < a1; i++) s += y[i] * ref[i + L];
            if (s > fs) { fs = s; fine = L; }
        }
        return fine;
    }

    static double[] envelope(double[] x, int k) {
        double[] e = new double[x.length / k];
        for (int m = 0; m < e.length; m++) { double s = 0; for (int i = 0; i < k; i++) s += x[m * k + i] * x[m * k + i]; e[m] = Math.sqrt(s / k); }
        return e;
    }

    static double mean(double[] x) { double s = 0; for (double v : x) s += v; return s / Math.max(1, x.length); }

    /** 처리한 소리 y 와 깨끗한 신호 ref 사이의 전체 SNR(dB): y = g*ref + 오차 (g 는 최소제곱) */
    static double globalSnr(double[] ref, double[] y, int lag) {
        int a0 = Math.max(0, -lag), a1 = Math.min(y.length, ref.length - lag);
        double yr = 0, rr = 0;
        for (int i = a0; i < a1; i++) { yr += y[i] * ref[i + lag]; rr += ref[i + lag] * ref[i + lag]; }
        double g = yr / rr, sig = 0, err = 0;
        for (int i = a0; i < a1; i++) { double r = g * ref[i + lag], e = y[i] - r; sig += r * r; err += e * e; }
        return 10 * Math.log10(sig / Math.max(err, 1e-30));
    }

    static double[] hp(double[] clean48) throws Exception { return decoded(wav(clean48, 48000), "ref.wav"); }

    /** 처리한 WAV 바이트 → 소리값 (32 kHz 모노 16비트 WAV 인지도 함께 확인) */
    static double[] cleaned(byte[] wavBytes) {
        short[] x = VoiceClean.pcm(wavBytes);
        assertNotNull(x, "32 kHz mono 16-bit PCM WAV");
        assertEquals(44 + 2 * x.length, wavBytes.length, "a plain 44-byte header, which MyVoice.register relies on");
        return toDouble(x);
    }

    static double seconds(byte[] wavBytes) { return (wavBytes.length - 44) / 2.0 / SR32; }

    /** 깨끗한 신호에서 목소리가 있는 처음~끝 길이(초): 가장 큰 값의 5% 를 넘는 첫 자리와 마지막 자리 */
    static double voiceSpan(double[] clean, int sr) {
        double max = 0; for (double v : clean) max = Math.max(max, Math.abs(v));
        int a = 0, b = clean.length - 1;
        while (a < b && Math.abs(clean[a]) < 0.05 * max) a++;
        while (b > a && Math.abs(clean[b]) < 0.05 * max) b--;
        return (b - a) / (double) sr;
    }

    /** 말하는 칸(0.02초 칸 중 잡음 기준선 위)의 평균 세기 dBFS 와 가장 큰 값 dBFS. 기준선은 VoiceClean 과 같은 식이다 */
    static double[] level(double[] y) {
        double[] db = VoiceClean.frameDb(shorts(y), SR32 / 50, SR32 / 100);
        double floor = VoiceClean.percentile(db, 10), top = VoiceClean.percentile(db, 90), contrast = top - floor;
        double thr = contrast < 6 ? top - 20 : Math.max(floor + Math.max(4, 0.3 * contrast), top - 25), sum = 0;
        int c = 0;
        for (double d : db) if (d >= thr) { sum += Math.pow(10, d / 10); c++; }
        double peak = 0; for (double v : y) peak = Math.max(peak, Math.abs(v));
        return new double[]{10 * Math.log10(sum / c), db(peak)};
    }

    // ---------- 시험: 잡음이 줄고 목소리는 남는다 ----------
    @Test void whiteNoiseIsReducedAndTheVoiceStays() throws Exception {
        Case c = make("white", 10, 48000, 125, 3, 1.0, 8.0, 1.2);
        byte[] in = wav(c.noisy(), 48000);
        double[] ref = hp(c.clean());
        double snrIn = globalSnr(ref, decoded(in, "in.wav"), 0);
        long t0 = System.nanoTime();
        byte[] out = voiceService().toWav(in);
        double ms = (System.nanoTime() - t0) / 1e6;
        double[] y = cleaned(out);
        double snrOut = globalSnr(ref, y, align(ref, y));
        System.out.printf(Locale.ROOT, "[SNR] white noise, 48 kHz WAV, 10.2 s in: SNR in %.1f dB -> out %.1f dB (%+.1f dB), kept %.2f s, %.0f ms%n", snrIn, snrOut, snrOut - snrIn, seconds(out), ms);
        assertTrue(snrOut >= snrIn + 6, "SNR " + snrIn + " -> " + snrOut);
        double s = seconds(out);
        assertTrue(s >= 3 && s <= 15, "the server's length window: " + s);
        double span = voiceSpan(c.clean(), 48000);
        assertTrue(s < 10.2 - 1.0, "the quiet second before and the tail are cut, " + s);
        assertTrue(s >= span && s <= span + 0.9, "all of the voice (" + span + " s) with about 0.4 s of margin, " + s);
        double[] lv = level(y);
        assertEquals(-20, lv[0], 2.0, "the voice is brought to about -20 dBFS: " + lv[0]);
        assertTrue(lv[1] <= -1.4, "no peak above -1.5 dBFS: " + lv[1]);
    }

    @Test void humRumbleAndHissAreReduced() throws Exception {
        Case c = make("hvac", 10, 48000, 210, 7, 1.0, 8.0, 1.2);
        byte[] in = wav(c.noisy(), 48000);
        double[] ref = hp(c.clean());
        double snrIn = globalSnr(ref, decoded(in, "in.wav"), 0);
        byte[] out = voiceService().toWav(in);
        double[] y = cleaned(out);
        double snrOut = globalSnr(ref, y, align(ref, y));
        System.out.printf(Locale.ROOT, "[SNR] hum + rumble + hiss, 48 kHz WAV: SNR in %.1f dB -> out %.1f dB (%+.1f dB), kept %.2f s%n", snrIn, snrOut, snrOut - snrIn, seconds(out));
        assertTrue(snrOut >= snrIn + 0.5, "SNR " + snrIn + " -> " + snrOut);   // measured +1.4: this kind of noise is the hard one for afftdn, so the margin is thin
        // the 60 Hz power line hum, measured against the voice before (plain decode, no high-pass) and after the cleanup
        double[] raw = toDouble(VoiceClean.pcm(ffmpeg(in, "in.wav", "raw.wav", "-vn", "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le")));
        double humIn = goertzelDb(raw, 60, SR32) - level(raw)[0];
        double humOut = goertzelDb(y, 60, SR32) - level(y)[0];
        System.out.printf(Locale.ROOT, "[SNR] 60 Hz hum relative to the voice: %.1f dB -> %.1f dB (%+.1f dB)%n", humIn, humOut, humOut - humIn);
        assertTrue(humOut <= humIn - 4, "hum " + humIn + " -> " + humOut);   // measured -7.2 dB
    }

    /** 한 주파수 성분의 세기(dB, 상대값): Goertzel */
    static double goertzelDb(double[] x, double hz, int sr) {
        double w = 2 * Math.PI * hz / sr, coeff = 2 * Math.cos(w), s1 = 0, s2 = 0;
        for (double v : x) { double s0 = v + coeff * s1 - s2; s2 = s1; s1 = s0; }
        double p = s1 * s1 + s2 * s2 - coeff * s1 * s2;
        return 10 * Math.log10(p / x.length / x.length + 1e-30);
    }

    @Test void aCleanRecordingIsNotHarmed() throws Exception {
        Case c = make("none", 0, 48000, 125, 3, 1.0, 8.0, 1.2);   // exact silence around the voice, no noise at all
        double[] ref = hp(c.clean());
        byte[] out = voiceService().toWav(wav(c.noisy(), 48000));
        double[] y = cleaned(out);
        double snr = globalSnr(ref, y, align(ref, y));
        System.out.printf(Locale.ROOT, "[SNR] clean voice (no noise): %.1f dB against the high-passed original, kept %.2f s%n", snr, seconds(out));
        assertTrue(snr >= 35, "SNR " + snr);
        // a quiet room (noise 38 dB under the voice) goes through the noise reduction and must not come out worse
        Case q = make("white", 38, 48000, 210, 5, 1.0, 8.0, 1.2);
        double[] refQ = hp(q.clean());
        byte[] inQ = wav(q.noisy(), 48000);
        double inSnr = globalSnr(refQ, decoded(inQ, "q.wav"), 0);
        double[] yq = cleaned(voiceService().toWav(inQ));
        double outSnr = globalSnr(refQ, yq, align(refQ, yq));
        System.out.printf(Locale.ROOT, "[SNR] quiet room (white noise, 38 dB under the voice): %.1f dB -> %.1f dB%n", inSnr, outSnr);
        assertTrue(outSnr >= inSnr - 0.5, "SNR " + inSnr + " -> " + outSnr);
    }

    @Test void anAacRecordingFromThePhoneWorksToo() throws Exception {
        Case c = make("white", 10, 44100, 125, 11, 1.0, 8.0, 1.2);   // what the app records: mono, 44.1 kHz, AAC in .m4a
        byte[] m4a = ffmpeg(wav(c.noisy(), 44100), "n.wav", "n.m4a", "-c:a", "aac", "-b:a", "128k");
        double[] ref = hp(resample(c.clean(), 44100, 48000));
        double snrIn = globalSnr(ref, alignedDecode(m4a, ref), 0);
        byte[] out = voiceService().toWav(m4a);
        double[] y = cleaned(out);
        double snrOut = globalSnr(ref, y, align(ref, y));
        System.out.printf(Locale.ROOT, "[SNR] white noise, 44.1 kHz AAC m4a (%d bytes): SNR in %.1f dB -> out %.1f dB (%+.1f dB), kept %.2f s%n", m4a.length, snrIn, snrOut, snrOut - snrIn, seconds(out));
        assertTrue(snrOut >= snrIn + 5, "SNR " + snrIn + " -> " + snrOut);
        assertTrue(seconds(out) >= 3 && seconds(out) <= 15);
    }

    /** the m4a decoded the same way as the server's first step, lined up with ref (the AAC decoder adds a delay) */
    static double[] alignedDecode(byte[] m4a, double[] ref) throws Exception {
        byte[] w = ffmpeg(m4a, "d.m4a", "d.wav", "-vn", "-af", MyVoice.DECODE_FILTER, "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact");
        double[] y = toDouble(VoiceClean.pcm(w));
        int lag = align(ref, y);
        double[] out = new double[ref.length];
        for (int i = 0; i < out.length; i++) { int j = i - lag; out[i] = j >= 0 && j < y.length ? y[j] : 0; }
        return out;
    }

    static double[] resample(double[] x, int from, int to) {
        double[] y = new double[(int) ((long) x.length * to / from)];
        for (int i = 0; i < y.length; i++) {
            double p = i * (double) from / to; int i0 = (int) p; double f = p - i0;
            y[i] = i0 + 1 < x.length ? x[i0] * (1 - f) + x[i0 + 1] * f : x[Math.min(i0, x.length - 1)];
        }
        return y;
    }

    /** 운영 ffmpeg 6.1.1 에서 예전 변환(silenceremove,areverse,…,loudnorm)이 끝나지 않던 소리: 소음이 -45dB 보다 큰 WAV */
    @Test void aNoisyWavNoLongerStallsTheConversion() throws Exception {
        Case c = make("white", 20, 48000, 125, 3, 1.0, 8.0, 1.2);
        byte[] in = wav(c.noisy(), 48000);
        long t0 = System.nanoTime();
        byte[] out = org.junit.jupiter.api.Assertions.assertTimeoutPreemptively(Duration.ofSeconds(30), () -> voiceService().toWav(in));
        System.out.printf(Locale.ROOT, "[time] noisy 48 kHz WAV (the old chain did not finish within 25-180 s): converted in %.0f ms%n", (System.nanoTime() - t0) / 1e6);
        assertTrue(seconds(out) >= 3 && seconds(out) <= 15);
    }

    /**
     * GPT-SoVITS refuses a reference voice outside 3-10 s (TTS.py _set_prompt_semantic: read at 16 kHz, over 160000 or under 48000 samples is an OSError),
     * which made every sentence of a registered 11 s recording fail in a real run. What is stored is at most 9.5 s, cut at a pause when the trimmed
     * recording is over 9.8 s, and is left whole below that.
     */
    @Test void aLongRecordingIsCutToWhatTheVoiceWorkerAccepts() throws Exception {
        for (double voiceSeconds : new double[]{11.0, 12.0}) {
            Case c = make("white", 20, 48000, 125, 3, 1.0, voiceSeconds, 1.0);
            byte[] out = voiceService().toWav(wav(c.noisy(), 48000));
            double s = seconds(out);
            System.out.printf(Locale.ROOT, "[len] %.0f s of voice (%.0f s file): stored %.2f s = %.0f samples at 16 kHz (GPT-SoVITS accepts 48000-160000)%n", voiceSeconds, voiceSeconds + 2, s, s * 16000);
            assertTrue(s <= VoiceClean.REF_CUT_S + 1e-3 && s >= VoiceClean.REF_CUT_S - 1.0, "stored for the worker: " + s);
            assertTrue(s * 16000 >= 48000 && s * 16000 <= 160000, "inside GPT-SoVITS' own window: " + s);
            double[] y = cleaned(out);
            double tail = 0; for (int i = y.length - 160; i < y.length; i++) tail = Math.max(tail, Math.abs(y[i]));
            assertTrue(tail < 0.02, "the cut is faded out, no click: " + tail);
        }
        // below the line the recording is left whole: the voice (about 9.2 s) with its margins is 9.6 s
        Case justUnder = make("white", 20, 48000, 125, 5, 1.0, 9.3, 1.0);
        double kept = seconds(voiceService().toWav(wav(justUnder.noisy(), 48000))), span = voiceSpan(justUnder.clean(), 48000);
        assertTrue(kept >= span && kept <= VoiceClean.REF_KEEP_S + 1e-3, "kept whole: " + kept + " (voice " + span + " s)");
        // the 15 s limit stays on the recording the person made
        Case tooLong = make("white", 20, 48000, 125, 3, 1.0, 16.0, 1.0);
        var e = assertThrows(ResponseStatusException.class, () -> voiceService().toWav(wav(tooLong.noisy(), 48000)));
        assertEquals(422, e.getStatusCode().value());
        assertEquals("the recording must be 3-15 seconds", e.getReason());
    }

    @Test void silenceAndNonAudioAreRefused() throws Exception {
        var e1 = assertThrows(ResponseStatusException.class, () -> voiceService().toWav(wav(new double[48000 * 5], 48000)));
        assertEquals(422, e1.getStatusCode().value());
        assertEquals("no sound in the recording", e1.getReason());
        var e2 = assertThrows(ResponseStatusException.class, () -> voiceService().toWav("not audio at all".getBytes()));
        assertEquals(422, e2.getStatusCode().value());
        assertEquals("not an audio file", e2.getReason());
    }

    @Test void aFailedNoiseReductionKeepsTheRecording() throws Exception {
        Case c = make("white", 10, 48000, 125, 3, 1.0, 8.0, 1.2);
        byte[] in = wav(c.noisy(), 48000);
        for (Exec.Done failure : List.of(new Exec.Done(true, -1, ""), new Exec.Done(false, 1, "boom"))) {
            var v = new MyVoice(null, null, "ffmpeg", "", 150) {
                @Override Exec.Done runDenoise(List<String> cmd, Path dir) { return failure; }
            };
            byte[] out = v.toWav(in);
            double s = seconds(out), span = voiceSpan(c.clean(), 48000);
            System.out.printf(Locale.ROOT, "[len] noise reduction failed (%s): kept %.2f s of a %.2f s voice%n", failure.timedOut() ? "timed out" : "exit 1", s, span);
            // without the noise reduction the weak first syllables lie within 3 dB of the noise and the trimming may cut some of them (about 1 s here)
            assertTrue(s >= 3 && s <= 15 && s >= 0.75 * span, "still a usable recording, most of the voice (" + span + " s) kept: " + s);
        }
    }


    // ---------- 시험: ffmpeg 없이 계산만 ----------
    static short[] shorts(double[] x) { short[] s = new short[x.length]; for (int i = 0; i < x.length; i++) s[i] = (short) Math.round(x[i] * 32767); return s; }

    @Test void trimmingKeepsTheVoiceWithItsMarginsAndBringsItToTheTargetLevel() {
        Random g = new Random(1);
        double[] x = new double[SR32 * 7];                                   // 1 s of hiss, 5 s of voice-like bursts, 1 s of hiss
        for (int i = 0; i < x.length; i++) x[i] = g.nextGaussian() * 0.003;
        for (int i = SR32; i < SR32 * 6; i++) x[i] += 0.08 * Math.sin(2 * Math.PI * 180 * i / SR32) * (Math.sin(2 * Math.PI * 3.5 * i / SR32) > -0.6 ? 1 : 0.02);
        var r = VoiceClean.trimAndLevel(shorts(x));
        double seconds = r.pcm().length / (double) SR32;
        assertEquals(0.85, r.from() / (double) SR32, 0.05, "starts 0.15 s before the voice");
        assertEquals(5.4, seconds, 0.12, "5 s of voice + 0.15 s before + 0.25 s after");
        double[] lv = level(toDouble(r.pcm()));
        assertEquals(-20, lv[0], 1.0);
        assertTrue(lv[1] <= -1.4, "peak " + lv[1]);
        assertTrue(r.gainDb() > 0 && r.gainDb() <= VoiceClean.MAX_GAIN_DB);
    }

    /** hiss, and from 1 s to (seconds - 0.5) a voice-like burst train; the pause (if any) is silent apart from the hiss */
    static double[] burstTrain(double seconds, double pauseFrom, double pauseTo) {
        double[] x = new double[(int) (SR32 * seconds)];
        Random g = new Random(4);
        for (int i = 0; i < x.length; i++) x[i] = g.nextGaussian() * 0.002;
        for (int i = SR32; i < x.length - SR32 / 2; i++) {
            double t = i / (double) SR32, on = t > pauseFrom && t < pauseTo ? 0.0 : 1.0;
            x[i] += on * 0.08 * Math.sin(2 * Math.PI * 170 * t) * (0.6 + 0.4 * Math.sin(2 * Math.PI * 3.2 * t));
        }
        return x;
    }

    @Test void anOverlongVoiceIsCutAtTheQuietestPlaceInTheLastSecondBelow9_5() {
        // voice-like from 1 s to 12.5 s (the cut window is the last second below 9.5 s of the kept part), with a 0.3 s pause at 9.9-10.2 s that is quieter than any other place
        var r = VoiceClean.trimAndLevel(shorts(burstTrain(13, 9.9, 10.2)));
        double from = r.from() / (double) SR32, end = (r.from() + r.pcm().length) / (double) SR32;
        assertTrue(r.capped());
        assertTrue(r.trimmed() > 11.5 * SR32, "the length before the cut: " + r.trimmed() / (double) SR32);
        assertTrue(r.pcm().length <= (int) (VoiceClean.REF_CUT_S * SR32) + 1, "at most 9.5 s: " + r.pcm().length / (double) SR32);
        assertTrue(r.pcm().length / (double) SR32 < VoiceClean.REF_LIMIT_S, "under GPT-SoVITS' 10 s");
        assertTrue(end > 9.9 && end < 10.2, "the end " + end + " s lies in the 0.3 s pause (from " + from + " s)");
        // the line is 9.8 s: a 9.6 s trimmed recording is left whole, a 10.0 s one is cut
        var whole = VoiceClean.trimAndLevel(shorts(burstTrain(10.7, 99, 99)));
        assertFalse(whole.capped(), "voice 9.2 s + margins 0.4 s = about 9.6 s: nothing is cut: " + whole.trimmed() / (double) SR32);
        assertEquals(whole.trimmed(), whole.pcm().length, "left whole");
        var over = VoiceClean.trimAndLevel(shorts(burstTrain(11.1, 99, 99)));
        assertTrue(over.capped(), "voice 9.6 s + margins = about 10.0 s: cut " + over.trimmed() / (double) SR32);
        assertTrue(over.pcm().length <= (int) (VoiceClean.REF_CUT_S * SR32) + 1);
        assertFalse(VoiceClean.trimAndLevel(shorts(java.util.Arrays.copyOf(burstTrain(13, 99, 99), SR32 * 9))).capped(), "9 s of audio: nothing is cut");
    }

    @Test void aConstantToneWithExactSilenceInFrontIsCutAtTheSilenceOnly() {
        byte[] tone = ShortVoice.tone(6, 220, 300);                          // the tone MyVoiceTest registers
        short[] x = new short[(tone.length - 44) / 2];
        ByteBuffer b = ByteBuffer.wrap(tone, 44, tone.length - 44).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < x.length; i++) x[i] = b.getShort();
        // ShortVoice.tone is 24 kHz; the trimming works on samples, so stretch to the 32 kHz grid by repeating every third sample
        short[] y = new short[x.length * 4 / 3];
        for (int i = 0; i < y.length; i++) y[i] = x[Math.min(x.length - 1, i * 3 / 4)];
        var r = VoiceClean.trimAndLevel(y);
        double seconds = r.pcm().length / (double) SR32;
        assertEquals(6.15, seconds, 0.2, "the 0.3 s of exact silence is cut down to a 0.15 s margin: " + seconds);
        assertEquals(-20, level(toDouble(r.pcm()))[0], 1.0);
    }

    @Test void nothingIsCutWithoutASilentPartAndTheGainIsCapped() {
        short[] loud = new short[SR32 * 4];
        for (int i = 0; i < loud.length; i++) loud[i] = (short) Math.round(32767 * Math.sin(2 * Math.PI * 200 * i / SR32));
        var r = VoiceClean.trimAndLevel(loud);
        assertEquals(loud.length, r.pcm().length, "a steady tone has no silence to cut");
        assertTrue(level(toDouble(r.pcm()))[1] <= -1.4, "full scale in, nothing above -1.5 dBFS out");
        assertTrue(r.gainDb() < 0);
        short[] faint = new short[SR32 * 4];
        for (int i = 0; i < faint.length; i++) faint[i] = (short) Math.round(40 * Math.sin(2 * Math.PI * 200 * i / SR32));   // about -60 dBFS
        var f = VoiceClean.trimAndLevel(faint);
        assertEquals(VoiceClean.MAX_GAIN_DB, f.gainDb(), 0.01, "a faint recording is raised by at most 24 dB, not to the target");
        assertThrows(IllegalArgumentException.class, () -> VoiceClean.trimAndLevel(new short[SR32 * 3]));
        assertThrows(IllegalArgumentException.class, () -> VoiceClean.trimAndLevel(new short[0]));
        assertEquals(3, VoiceClean.trimAndLevel(new short[]{0, 3000, -3000}).pcm().length, "too short to analyse: passed through (the length check is the caller's)");
    }

    @Test void theNoiseReductionIsOnlyAskedForWhenThereIsNoiseAndItsLevelFollowsTheNoise() {
        Random g = new Random(2);
        short[] quiet = new short[SR32 * 3];
        for (int i = 0; i < quiet.length; i++) quiet[i] = (short) Math.round(g.nextGaussian() * 6);          // about -75 dBFS
        assertNull(VoiceClean.denoiseFilter(quiet), "a quiet room is left alone");
        short[] hiss = new short[SR32 * 3];
        for (int i = 0; i < hiss.length; i++) hiss[i] = (short) Math.round(g.nextGaussian() * 330);          // about -40 dBFS
        String f = VoiceClean.denoiseFilter(hiss);
        assertNotNull(f);
        assertTrue(f.matches("afftdn=nr=12:nf=-3[5-7]"), f);
        short[] loud = new short[SR32 * 3];
        for (int i = 0; i < loud.length; i++) loud[i] = (short) Math.round(g.nextGaussian() * 9000);         // very loud: the level is capped
        assertEquals("afftdn=nr=12:nf=-25", VoiceClean.denoiseFilter(loud));
    }

    @Test void wavReadingAcceptsOnlyThe32kMono16BitFormAndSkipsExtraChunks() {
        short[] s = {1, -2, 300, -32768, 32767};
        byte[] plain = VoiceClean.wav(s);
        assertArrayEquals(s, VoiceClean.pcm(plain));
        // a LIST chunk in front of the data chunk (ffmpeg adds one without -fflags +bitexact)
        var bo = new ByteArrayOutputStream();
        bo.writeBytes(java.util.Arrays.copyOfRange(plain, 0, 36));
        byte[] list = ByteBuffer.allocate(8 + 6).order(ByteOrder.LITTLE_ENDIAN).putInt(0x5453494c).putInt(6).put(new byte[]{1, 2, 3, 4, 5, 6}).array();
        bo.writeBytes(list);
        bo.writeBytes(java.util.Arrays.copyOfRange(plain, 36, plain.length));
        assertArrayEquals(s, VoiceClean.pcm(bo.toByteArray()));
        byte[] other = plain.clone();
        ByteBuffer.wrap(other).order(ByteOrder.LITTLE_ENDIAN).putInt(24, 16000);
        assertNull(VoiceClean.pcm(other), "16 kHz is not accepted");
        byte[] stereo = plain.clone();
        ByteBuffer.wrap(stereo).order(ByteOrder.LITTLE_ENDIAN).putShort(22, (short) 2);
        assertNull(VoiceClean.pcm(stereo));
        assertNull(VoiceClean.pcm("RIFFxxxxWAVE".getBytes()));
        assertNull(VoiceClean.pcm(new byte[10]));
    }
}
