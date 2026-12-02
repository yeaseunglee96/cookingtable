// 촬영 준비의 '휴대폰 고정' 줄 (0.4.17, 장효준 2026-11-22 최종 미리보기 ④): 녹화 중 흔들림 경고(S15P31E109-322)가 쓰는 같은 가속도 센서(expo-sensors)를
// 녹화 전에도 읽어, 최근 2초 동안 휴대폰이 멈춰 있었는지를 말한다. 센서 값으로만 말한다: 센서가 없거나 아직 2초치를 못 모았으면 '멈춰 있어요'라고 하지 않는다.
// 이 파일은 순수 판정만 둔다(단위 시험). 센서 구독은 capture.tsx.

export type Accel = { x: number; y: number; z: number };
export type Steady = "measuring" | "still" | "moving";

/** samples every 200 ms (Accelerometer.setUpdateInterval) → 10 samples = the last 2 seconds */
export const STEADY_INTERVAL_MS = 200;
export const STEADY_WINDOW = 10;
/**
 * the most the reading may change between two samples (|Δx|+|Δy|+|Δz|, in g) for the phone to count as still. Recording warns at 0.6 (a bump);
 * a phone held in a hand moves by a few hundredths all the time, a phone in a stand or against a wall by about one hundredth (sensor noise).
 */
export const STILL_MAX_DELTA = 0.04;

const delta = (a: Accel, b: Accel) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y) + Math.abs(a.z - b.z);

/** still / moving from the last STEADY_WINDOW samples; "measuring" until there are that many */
export function steadiness(samples: Accel[], max = STILL_MAX_DELTA, window = STEADY_WINDOW): Steady {
  if (samples.length < window) return "measuring";
  const last = samples.slice(-window);
  for (let i = 1; i < last.length; i++) if (delta(last[i], last[i - 1]) > max) return "moving";
  return "still";
}

/** keeps only what steadiness reads */
export const pushSample = (samples: Accel[], a: Accel, window = STEADY_WINDOW): Accel[] => [...samples, a].slice(-window);

export const STEADY_TEXT: Record<Steady, string> = {
  measuring: "확인하는 중…",
  still: "지금 멈춰 있어요",
  moving: "움직이고 있어요 · 거치대나 벽에 기대 주세요",
};
