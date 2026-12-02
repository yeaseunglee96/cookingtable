// 앱 안에서 내 목소리 녹음 (S15P31E109-890): 녹음 시간 규칙과 소리 크기 판단.
// React·기기 API 없이 계산만 한다(마이크·재생은 components/VoiceRecorder.tsx). 그래서 tests/myvoice.test.ts 에서 시험한다.
//
// 길이: 서버(MyVoice.toWav)는 앞뒤 무음을 뗀 소리가 3~15초여야 받는다. 그런데 작업기의 GPT-SoVITS 는 참고 음성을 3~10초만 받는다
// (TTS.py _set_prompt_semantic: 그 밖이면 OSError → 작업 실패 → 숏폼은 기본 목소리로 나간다). 그래서 앱은 10초 안에서 끝낸다:
// 처음 1초는 "조용히" 구간(주변 소음을 잰다, 서버가 뗀다), 읽는 시간이 3.5초 이상이면 끝낼 수 있고, 읽는 시간 9초(전체 10초)에서 저절로 멈춘다.
// 서버도 저장할 때 앞뒤 무음을 뗀 길이가 9.8초를 넘으면 9.5초 아래의 가장 조용한 자리에서 끊는다(VoiceClean.REF_KEEP_S·REF_CUT_S). 앱이 먼저 멈추면 끊길 일이 거의 없다.
//
// 소리 크기(dBFS, 0 이 가장 큼): 안드로이드는 0.1초마다의 "가장 큰 값"(MediaRecorder.maxAmplitude), iOS 는 "평균 세기"(averagePower)를 준다.
// 같은 소리라도 안드로이드 값이 10dB 쯤 크다. 그래서 기준값은 두 종류(meter)다. 처음 정한 값이라 실기기 결과로 조정한다.

export const CALIBRATION_MS = 1000;        // 처음 1초: 조용히 있는 동안 주변 소음을 잰다
export const MIN_READ_S = 3.5;             // 읽는 시간이 이보다 짧으면 끝내기를 막는다 (서버 최소 3초 + 앞뒤 무음)
export const GOOD_READ_S = 8;              // 이 안에 끝나면 좋다 (동의 문장 + 예시 문장은 보통 7~8초)
export const MAX_READ_S = 9;               // 읽는 시간 한도
export const MAX_TOTAL_MS = CALIBRATION_MS + MAX_READ_S * 1000;   // 10초에서 자동 종료
export const SERVER_MIN_S = 3;             // MyVoice.MIN_S
export const SERVER_MAX_S = 15;            // MyVoice.MAX_S
export const REF_MAX_S = 10;               // GPT-SoVITS 가 받는 참고 음성의 가장 긴 길이
export const POLL_MS = 100;                // 소리 크기를 읽는 간격

export type Meter = "peak" | "average";
export type LevelSample = { t: number; db: number };   // t: 녹음 시작부터 ms, db: dBFS
export type Phase = "calibrating" | "reading";

const LIMITS: Record<Meter, { clipDb: number; quietDb: number; noisyDb: number; veryNoisyDb: number }> = {
  // 안드로이드: 0.1초 최댓값. 입에서 15~20cm 말소리는 -20~-9, 60cm 쯤 떨어지면 -34 보다 작아진다. 조용한 방 소음은 -64~-50.
  peak: { clipDb: -1, quietDb: -34, noisyDb: -42, veryNoisyDb: -30 },
  // iOS: 평균 세기. 15~20cm 말소리는 -30~-20, 60cm 쯤 떨어지면 -42 보다 작아진다. 조용한 방 소음은 -70~-55.
  average: { clipDb: -6, quietDb: -42, noisyDb: -48, veryNoisyDb: -38 },
};
export const SNR_NOISY_DB = 20;            // 말소리와 소음의 차이가 이보다 작으면 시끄러운 곳으로 본다
export const SNR_VERY_NOISY_DB = 10;
const SILENCE_DB = -120;                   // 이보다 작은 값(안드로이드는 무음일 때 -160)은 "잰 값 없음"

/** 녹음 시작 뒤 ms → 지금 구간 */
export const phaseAt = (elapsedMs: number): Phase => (elapsedMs < CALIBRATION_MS ? "calibrating" : "reading");
/** 읽은 시간(초): 조용히 구간은 빼고 센다 */
export const readSeconds = (elapsedMs: number): number => Math.max(0, elapsedMs - CALIBRATION_MS) / 1000;
export const canStop = (elapsedMs: number): boolean => readSeconds(elapsedMs) >= MIN_READ_S;
export const mustStop = (elapsedMs: number): boolean => elapsedMs >= MAX_TOTAL_MS;

/** 시계 모양 "0:05" (올림 없이 내림) */
export function clock(ms: number): string {
  const sec = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
}

/** 녹음 중 화면에 보이는 한 줄 안내 */
export function readingHint(elapsedMs: number): string {
  if (phaseAt(elapsedMs) === "calibrating") return "1초만 조용히 있어 주세요";
  const s = readSeconds(elapsedMs);
  if (s < MIN_READ_S) return "지금 문장을 읽어 주세요";
  if (s < GOOD_READ_S) return "다 읽었으면 「읽기 끝」을 눌러 주세요";
  return "곧 저절로 멈춰요";
}

/** 녹음 중 화면 아래에 늘 보이는 길이 안내. 큰 시계는 읽은 시간(조용히 1초를 뺀 시간)이라 그 시계가 9초가 되면 멈춘다고 알린다 */
export const lengthHint = (): string => `${MAX_READ_S}초가 되면 저절로 멈춰요`;

/** 소리 크기 막대의 길이(0~1): -60dB 이하는 0, 0dB 는 1 */
export const levelFraction = (db: number | null | undefined): number =>
  typeof db !== "number" || !Number.isFinite(db) ? 0 : Math.min(1, Math.max(0, (db + 60) / 60));

/** 막대 색: 정상 / 큰 편 / 깨질 위험 */
export function levelTone(db: number | null | undefined, meter: Meter): "ok" | "loud" | "clip" {
  if (typeof db !== "number" || !Number.isFinite(db)) return "ok";
  if (db >= LIMITS[meter].clipDb) return "clip";
  return db >= LIMITS[meter].clipDb - 9 ? "loud" : "ok";
}

const valid = (samples: LevelSample[]) => samples.filter((x) => Number.isFinite(x.db) && x.db > SILENCE_DB && Number.isFinite(x.t) && x.t >= 0);

/** 작은 쪽에서 p% 번째 값 (nearest rank) */
export function percentile(values: number[], p: number): number | null {
  if (!values.length) return null;
  const v = [...values].sort((a, b) => a - b);
  return v[Math.min(v.length - 1, Math.max(0, Math.ceil((p / 100) * v.length) - 1))];
}

/** 조용히 구간(처음 1초, 시작 직후 0.2초는 건너뜀)에서 잰 주변 소음. 값이 3개보다 적으면 null */
export function ambientNoiseDb(samples: LevelSample[]): number | null {
  const cal = valid(samples).filter((x) => x.t >= 200 && x.t < CALIBRATION_MS).map((x) => x.db);
  return cal.length >= 3 ? percentile(cal, 50) : null;
}

export type Ambient = "quiet" | "noisy" | "very_noisy" | "unknown";
/** 녹음하는 동안(조용히 구간이 끝난 직후) 보여 줄 주변 소음 단계 */
export function ambientLevel(samples: LevelSample[], meter: Meter): Ambient {
  const n = ambientNoiseDb(samples);
  if (n == null) return "unknown";
  if (n > LIMITS[meter].veryNoisyDb) return "very_noisy";
  return n > LIMITS[meter].noisyDb ? "noisy" : "quiet";
}

export const NOISY_TITLE = "주변이 시끄러워요. 조용한 곳에서 다시 녹음해 주세요";
export const NOISY_ADVICE = "이 녹음도 쓸 수 있어요. 잡음은 올릴 때 줄이지만, 조용한 곳에서 녹음한 것만큼 깨끗하지는 않아요.";
export const QUIET_TITLE = "목소리가 너무 작게 녹음됐어요";
export const QUIET_ADVICE = "휴대폰을 입에서 한 뼘(15~20cm) 정도로 가까이 대고, 또박또박 말해서 다시 녹음해 주세요.";
export const LOUD_TITLE = "소리가 너무 커서 깨졌어요";
export const LOUD_ADVICE = "휴대폰을 입에서 조금 떼고(20~30cm), 평소 목소리 크기로 다시 녹음해 주세요.";

export type Verdict = "ok" | "noisy" | "quiet" | "loud" | "unknown";
export type Assessment = {
  verdict: Verdict;
  blocked: boolean;              // 너무 작거나 깨진 녹음: 이 녹음으로는 등록하지 않는다
  warn: boolean;                 // 시끄러운 곳: 사람이 계속할지 고른다
  title: string | null;          // 쉬운 말 한 줄
  advice: string | null;         // 어떻게 하면 되는지
  noiseDb: number | null;
  speechDb: number | null;
  snrDb: number | null;
  clipped: number;               // 깨질 만큼 큰 값의 개수
  samples: number;               // 말하는 구간에서 잰 값의 개수
};

/**
 * 녹음이 끝난 뒤 한 번 판단한다. 깨짐(loud) > 너무 작음(quiet) > 시끄러움(noisy) 순이고, 앞의 둘은 등록을 막고 뒤의 것은 경고만 한다.
 * 잰 값이 모자라면(웹, 측정 실패) unknown: 막지 않고 서버의 소리 정리에 맡긴다.
 */
export function assessRecording(samples: LevelSample[], meter: Meter): Assessment {
  const lim = LIMITS[meter];
  const all = valid(samples);
  const speech = all.filter((x) => x.t >= CALIBRATION_MS).map((x) => x.db);
  const base = { noiseDb: null as number | null, speechDb: null as number | null, snrDb: null as number | null, clipped: 0, samples: speech.length };
  if (speech.length < 8) return { ...base, verdict: "unknown", blocked: false, warn: false, title: null, advice: null };

  const speechDb = percentile(speech, 90) as number;
  // 주변 소음: 조용히 구간의 가운데 값. 말을 일찍 시작해 그 값이 크게 나와도 전체에서 가장 조용한 20% 선을 넘지 않게 한다.
  const lowest = percentile(all.map((x) => x.db), 20) as number;
  const cal = ambientNoiseDb(samples);
  const noiseDb = cal == null ? lowest : Math.min(cal, lowest);
  const snrDb = speechDb - noiseDb;
  const clipped = speech.filter((d) => d >= lim.clipDb).length;
  const out = { ...base, noiseDb, speechDb, snrDb, clipped };

  if (clipped >= Math.max(3, Math.ceil(speech.length * 0.05)))
    return { ...out, verdict: "loud", blocked: true, warn: false, title: LOUD_TITLE, advice: LOUD_ADVICE };
  if (speechDb < lim.quietDb)
    return { ...out, verdict: "quiet", blocked: true, warn: false, title: QUIET_TITLE, advice: QUIET_ADVICE };
  if (noiseDb > lim.noisyDb || snrDb < SNR_NOISY_DB)
    return { ...out, verdict: "noisy", blocked: false, warn: true, title: NOISY_TITLE, advice: NOISY_ADVICE };
  return { ...out, verdict: "ok", blocked: false, warn: false, title: "깨끗하게 녹음됐어요", advice: null };
}

/** 앱이 녹음한 파일을 올릴 수 있는 모양으로 */
export function recordedAudio(uri: string, size: number | null): { uri: string; name: string; mimeType: string; size: number | null; recorded: true } {
  return { uri, name: "my-voice.m4a", mimeType: "audio/mp4", size, recorded: true };
}
