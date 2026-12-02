package com.robotable.app;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.Locale;

/**
 * 내 목소리 참고 음성 정리 (S15P31E109-890). {@link MyVoice#toWav} 가 ffmpeg 로 소리를 32 kHz 모노로 풀고 잡음을 줄인 뒤,
 * 앞뒤 무음 자르기와 소리 크기 맞추기는 여기서 한다. 계산만 하므로 ffmpeg 없이 시험한다.
 *
 * <p>왜 ffmpeg 의 silenceremove·loudnorm 을 쓰지 않나: 운영 ffmpeg 6.1.1 에서 앞쪽에 자를 무음이 없는 소리(소음이 -45dB 보다 큰 WAV·MP3)를
 * {@code silenceremove,areverse,silenceremove,areverse,loudnorm} 에 넣으면 필터가 끝나지 않았다(10초 길이에서 60초 제한까지 멈춤, 같은 소리를
 * m4a 로 바꾸면 1초에 끝남). 소음이 있는 녹음이 바로 이 앱이 다루는 소리라서, 자르기와 크기 맞추기는 직접 계산하고 ffmpeg 에는
 * 풀기·높은 소리만 통과·잡음 줄이기(afftdn)만 맡긴다.
 */
final class VoiceClean {
    private VoiceClean() {}

    static final int RATE = 32000;
    /** 앞뒤를 자를 때 남기는 여유: 말 시작 앞 0.15초, 끝 뒤 0.25초 (예전 silenceremove 는 0.1초·0.2초). 말 앞의 약한 자음과 끝의 여운이 잘리지 않게 조금 더 남긴다 */
    static final int PAD_START = RATE * 15 / 100, PAD_END = RATE / 4;
    /** 맞출 말소리 세기(dBFS, 말하는 구간의 평균). 예전 loudnorm I=-19 와 비슷하다 */
    static final double TARGET_DB = -20;
    /** 소리의 가장 큰 값이 넘지 않을 선(dBFS). 예전 loudnorm TP=-1.5 와 같다 */
    static final double PEAK_DB = -1.5;
    static final double MAX_GAIN_DB = 24;
    /**
     * 저장하는 참고 음성의 길이 규칙(초). 작업기의 GPT-SoVITS 가 참고 음성을 3~10초만 받는다(REF_LIMIT_S)
     * (TTS.py {@code _set_prompt_semantic}: 16 kHz 로 읽어 160000 표본을 넘거나 48000 표본에 못 미치면 OSError, 그러면 작업이 실패해 숏폼은 기본 목소리로 나간다).
     * 서버가 3~15초를 받아 주던 때 10~15초 녹음은 등록돼도 한 번도 쓰이지 못했다(실제 작업기에서 11초 녹음이 문장마다 실패).
     * 앞뒤 무음을 뗀 길이가 REF_KEEP_S 를 넘으면 REF_CUT_S 바로 아래의 가장 조용한 자리(말 사이의 쉼)에서 끊는다. REF_KEEP_S 까지는 그대로 둔다
     * (10초 바로 아래 0.2초는 16 kHz 로 바꿀 때의 반올림 여유). 3초 아래는 그대로 두고 호출한 쪽({@link MyVoice#register})이 거절한다.
     */
    static final double REF_LIMIT_S = 10, REF_KEEP_S = 9.8, REF_CUT_S = 9.5;
    /** 가장 큰 값이 이보다 작으면 소리가 없는 파일이다 */
    static final double SILENT_PEAK_DB = -60;
    /** 잡음 줄이기: 이보다 조용하면(조용한 방) 건드리지 않고, 시끄러울수록 afftdn 이 줄일 잡음 세기를 그만큼 높게 알려 준다 */
    static final double DENOISE_FROM_DB = -62;
    static final double NF_OFFSET_DB = 4, NF_MIN_DB = -70, NF_MAX_DB = -25;
    static final int NOISE_REDUCTION_DB = 12;

    // ---------- WAV ----------
    /** 32 kHz 모노 16비트 PCM WAV 의 소리값. 그 모양이 아니거나 읽을 수 없으면 null */
    static short[] pcm(byte[] wav) {
        if (wav == null || wav.length < 12 || wav[0] != 'R' || wav[1] != 'I' || wav[2] != 'F' || wav[3] != 'F') return null;
        ByteBuffer b = ByteBuffer.wrap(wav).order(ByteOrder.LITTLE_ENDIAN);
        boolean fmtOk = false;
        int pos = 12;
        while (pos + 8 <= wav.length) {
            String id = new String(wav, pos, 4, java.nio.charset.StandardCharsets.US_ASCII);
            long size = b.getInt(pos + 4) & 0xFFFFFFFFL;
            int body = pos + 8;
            if (id.equals("fmt ") && size >= 16 && body + 16 <= wav.length) {
                fmtOk = b.getShort(body) == 1 && b.getShort(body + 2) == 1 && b.getInt(body + 4) == RATE && b.getShort(body + 14) == 16;
            } else if (id.equals("data")) {
                if (!fmtOk) return null;
                long avail = wav.length - body;
                int bytes = (int) Math.min(size == 0 || size == 0xFFFFFFFFL ? avail : size, avail) & ~1;
                short[] out = new short[bytes / 2];
                for (int i = 0; i < out.length; i++) out[i] = b.getShort(body + 2 * i);
                return out;
            }
            pos = (int) Math.min(Integer.MAX_VALUE, body + size + (size & 1));
        }
        return null;
    }

    /** 소리값을 44바이트 머리의 32 kHz 모노 16비트 WAV 로 */
    static byte[] wav(short[] x) {
        ByteBuffer out = ByteBuffer.allocate(44 + 2 * x.length).order(ByteOrder.LITTLE_ENDIAN);
        out.putInt(0x46464952).putInt(36 + 2 * x.length).putInt(0x45564157).putInt(0x20746d66).putInt(16).putShort((short) 1).putShort((short) 1)
           .putInt(RATE).putInt(RATE * 2).putShort((short) 2).putShort((short) 16).putInt(0x61746164).putInt(2 * x.length);
        for (short v : x) out.putShort(v);
        return out.array();
    }

    // ---------- 세기 ----------
    /** 한 칸(len 개)의 세기(dBFS). 완전한 무음은 -120 */
    static double[] frameDb(short[] x, int len, int hop) {
        int n = x.length < len ? 0 : (x.length - len) / hop + 1;
        double[] db = new double[n];
        for (int i = 0; i < n; i++) {
            double sum = 0;
            for (int j = i * hop, e = j + len; j < e; j++) sum += (double) x[j] * x[j];
            db[i] = toDb(Math.sqrt(sum / len) / 32768.0);
        }
        return db;
    }

    static double toDb(double amp) { return amp <= 1e-6 ? -120 : 20 * Math.log10(amp); }

    /** 작은 쪽에서 p% 번째 값 (nearest rank). 비어 있으면 -120 */
    static double percentile(double[] v, double p) {
        if (v.length == 0) return -120;
        double[] s = v.clone();
        Arrays.sort(s);
        return s[Math.min(s.length - 1, Math.max(0, (int) Math.ceil(p / 100 * s.length) - 1))];
    }

    static int peak(short[] x, int from, int to) {
        int p = 0;
        for (int i = from; i < to; i++) p = Math.max(p, Math.abs((int) x[i]));
        return p;
    }

    // ---------- 잡음 줄이기 ----------
    /** 가장 조용한 10% 칸(0.05초)의 세기: 소리 사이사이·앞뒤에 깔린 잡음의 크기 */
    static double noiseFloorDb(short[] x) {
        return percentile(frameDb(x, RATE / 20, RATE / 20), 10);
    }

    /**
     * ffmpeg afftdn 필터 문장. 잡음이 -62dB 보다 크면 그 세기보다 4dB 높게 "이 아래는 잡음"이라고 알려 12dB 줄인다.
     * afftdn 의 추적 기능(tn=1)은 nr 을 6~30 으로 바꿔도 결과가 같을 만큼 잡음을 거의 못 줄였고(adaptivity 를 1 로 올리면 말소리까지 10dB 줄었다),
     * 잡음 세기(nf)를 실제보다 훨씬 낮게(-50) 주면 아예 줄이지 않았다(합성 신호 탐색).
     * 조용한 녹음은 null: 건드리지 않는다.
     */
    static String denoiseFilter(short[] x) {
        double floor = noiseFloorDb(x);
        if (floor < DENOISE_FROM_DB) return null;
        double nf = Math.min(Math.max(floor + NF_OFFSET_DB, NF_MIN_DB), NF_MAX_DB);
        return String.format(Locale.ROOT, "afftdn=nr=%d:nf=%.0f", NOISE_REDUCTION_DB, nf);
    }

    // ---------- 앞뒤 무음 자르기 + 소리 크기 ----------
    /**
     * pcm: 자르고 크기를 맞춘 소리, from: 자르기 전 소리에서 시작한 자리, gainDb: 곱한 크기, speechDb: 맞추기 전 말하는 구간 세기, noiseDb: 맞추기 전 잡음 세기,
     * trimmed: {@link #REF_KEEP_S} 를 넘어 끊기 전 앞뒤 무음만 뗀 길이(표본 수), capped: 그 길이를 넘어 끝을 {@link #REF_CUT_S} 아래에서 끊었다
     */
    record Result(short[] pcm, int from, double gainDb, double speechDb, double noiseDb, int trimmed, boolean capped) {}

    /** 소리가 없으면(완전한 무음) IllegalArgumentException */
    static Result trimAndLevel(short[] x) {
        int n = x.length;
        if (n == 0 || toDb(peak(x, 0, n) / 32768.0) < SILENT_PEAK_DB) throw new IllegalArgumentException("no sound");
        int len = RATE / 50, hop = RATE / 100;                 // 0.02초 칸, 0.01초씩 이동
        double[] db = frameDb(x, len, hop);
        int from = 0, to = n;
        double noise = noiseFloorDb(x), speechDb;
        if (db.length >= 5) {
            double floor = percentile(db, 10), top = percentile(db, 90), contrast = top - floor;
            // 말하는 칸의 기준선: 가장 조용한 칸(잡음)보다 4dB 또는 둘 사이 간격의 30% 중 큰 만큼 위. 높이면 말 끝의 약한 소리가 잘리고,
            // 낮추면 앞뒤 잡음이 남는다. 합성 신호로 맞춘 값이다(잡음을 줄인 소리에서 목소리는 모두 남고 앞뒤 잡음이 잘린다).
            // 완전한 무음 칸이 많아 기준선이 너무 낮아지면 큰 소리보다 25dB 아래로 올린다.
            // 소리 차이가 6dB 도 안 되면 말과 잡음을 가를 수 없다(한결같은 소리): 큰 소리보다 20dB 이상 작은 곳(무음)만 자른다.
            double thr = contrast < 6 ? top - 20 : Math.max(floor + Math.max(4, 0.3 * contrast), top - 25);
            int s = firstRun(db, thr, 3, true), e = firstRun(db, thr, 3, false);
            if (s >= 0 && e >= s) {
                from = Math.max(0, s * hop - PAD_START);
                to = Math.min(n, e * hop + len + PAD_END);
            }
            double sum = 0; int cnt = 0;
            for (int i = Math.max(s, 0); i <= Math.min(e, db.length - 1); i++) if (db[i] >= thr) { sum += Math.pow(10, db[i] / 10); cnt++; }
            speechDb = cnt == 0 ? top : 10 * Math.log10(sum / cnt);
        } else {
            speechDb = toDb(rms(x, 0, n) / 32768.0);
        }
        int trimmed = to - from;
        boolean capped = false;
        int keepLen = (int) (REF_KEEP_S * RATE), cutLen = (int) (REF_CUT_S * RATE);
        if (trimmed > keepLen && db.length >= 5) {
            to = quietCut(db, hop, len, from + cutLen - RATE, from + cutLen);   // 9.5초 앞 1초 안에서 가장 조용한 자리
            capped = true;
        }
        short[] cut = Arrays.copyOfRange(x, from, to);
        if (capped) {                                           // 말 도중에 끊었으니 끝을 0.02초에 걸쳐 줄여 딱 소리를 막는다
            int fade = Math.min(cut.length, RATE / 50);
            for (int i = 0; i < fade; i++) cut[cut.length - 1 - i] = (short) Math.round(cut[cut.length - 1 - i] * (i / (double) fade));
        }
        double peakDb = toDb(peak(cut, 0, cut.length) / 32768.0);
        double gainDb = Math.max(-MAX_GAIN_DB, Math.min(MAX_GAIN_DB, TARGET_DB - speechDb));
        gainDb = Math.min(gainDb, PEAK_DB - peakDb);          // 가장 큰 값이 -1.5dBFS 를 넘지 않게
        double g = Math.pow(10, gainDb / 20);
        for (int i = 0; i < cut.length; i++) cut[i] = (short) Math.max(-32768, Math.min(32767, Math.round(cut[i] * g)));
        return new Result(cut, from, gainDb, speechDb, noise, trimmed, capped);
    }

    /** 표본 lo~hi 안에서 가장 조용한 칸의 가운데 자리(말 사이의 쉼이면 거기서 끊긴다) */
    private static int quietCut(double[] db, int hop, int len, int lo, int hi) {
        int best = -1;
        for (int i = 0; i < db.length; i++) {
            int mid = i * hop + len / 2;
            if (mid < lo || mid > hi) continue;
            if (best < 0 || db[i] < db[best]) best = i;
        }
        return best < 0 ? hi : best * hop + len / 2;
    }

    private static double rms(short[] x, int from, int to) {
        double sum = 0;
        for (int i = from; i < to; i++) sum += (double) x[i] * x[i];
        return Math.sqrt(sum / Math.max(1, to - from));
    }

    /** thr 이상인 칸이 run 개 이어지는 첫 자리(앞에서부터) 또는 마지막 자리(뒤에서부터, 그 끝 칸). 없으면 -1 */
    private static int firstRun(double[] db, double thr, int run, boolean fromStart) {
        for (int k = 0; k + run <= db.length; k++) {
            int i = fromStart ? k : db.length - run - k;
            boolean all = true;
            for (int j = 0; j < run && all; j++) all = db[i + j] >= thr;
            if (all) return fromStart ? i : i + run - 1;
        }
        return -1;
    }
}
