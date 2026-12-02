// 같은 기록과 모집의 작업은 화면이 달라도 하나만 진행한다. 시간 초과는 작업을 취소한 것으로 간주하지 않는다.
export type EvaluationGuard = { check: () => void; active: () => boolean; limit: (ms: number) => void };
const running = new Map<string, Promise<unknown>>();
const uncertain = new Set<string>();
const listeners = new Set<() => void>();
let version = 0;
const changed = () => { version++; listeners.forEach(f => f()); };
export const evaluationKey = (record: string, campaign: string) => `${campaign.length}:${campaign}${record}`;
export const subscribeEvaluation = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
export const evaluationVersion = () => version;
export const evaluationRunning = (key: string) => running.has(key);
export const evaluationUncertain = (key: string) => uncertain.has(key);
export function setEvaluationUncertain(key: string, on: boolean) { if (on) uncertain.add(key); else uncertain.delete(key); changed(); }
export async function runEvaluation<T>(key: string, timeoutMs: number, work: (guard: EvaluationGuard) => Promise<T>): Promise<T> {
  if (running.has(key)) throw new Error("이전 작업을 확인하는 중이에요. 잠시 뒤 다시 확인해 주세요.");
  let expired = false, timer: ReturnType<typeof setTimeout> | undefined, rejectTimeout!: (error: Error) => void;
  const timeout = new Promise<never>((_, reject) => { rejectTimeout = reject; });
  const limit = (ms: number) => { if (expired) return; if (timer) clearTimeout(timer); timer = setTimeout(() => { expired = true; rejectTimeout(new Error("시간이 지났어요. 진행 상태를 다시 확인해 주세요.")); }, ms); };
  const guard: EvaluationGuard = { active: () => !expired, check: () => { if (expired) throw new Error("시간이 지났어요. 상태를 다시 확인해 주세요."); }, limit };
  limit(timeoutMs);
  const task = Promise.resolve().then(async () => {
    // 웹 저장소는 같은 출처의 여러 탭이 공유한다. 브라우저가 관리하는 잠금은 탭 종료 시 자동 해제된다.
    if (typeof document !== "undefined" && navigator.product !== "ReactNative") {
      if (!navigator.locks) throw new Error("이 브라우저에서는 신청을 안전하게 확인할 수 없어요. 앱에서 다시 확인해 주세요.");
      return navigator.locks.request(`robotable-evaluation:${key}`, {ifAvailable:true}, async lock => {
        if (!lock) throw new Error("다른 화면에서 확인 중이에요. 잠시 뒤 다시 확인해 주세요.");
        guard.check(); return work(guard);
      });
    }
    return work(guard);
  });
  running.set(key, task); changed();
  // 원래 작업이 실제 끝날 때만 장벽을 반납한다. 늦은 완료가 새 작업을 방해하지 않도록 동일 작업인지 확인한다.
  task.then(() => { if (running.get(key) === task) { running.delete(key); changed(); } }, () => { if (running.get(key) === task) { running.delete(key); changed(); } });
  try {
    return await Promise.race([task, timeout]);
  } finally { if (timer) clearTimeout(timer); }
}
