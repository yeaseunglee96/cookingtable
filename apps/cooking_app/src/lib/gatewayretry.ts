// 서버가 잠깐 꺼졌다 켜지는 동안의 게시 재시도 (S15P31E109-938 QA: 인스타그램 게시가 여러 번 눌러야 올라감).
// 11/17 운영 기록: 릴스 게시 세 번(02:00:30·35·49 UTC)이 모두 502였고, 그때 app-service가 배포로 다시 켜지고 있었다(02:00:26 멈춤 → 02:00:53 시작).
// 그 502는 nginx가 직접 낸 HTML 쪽지였다(서버 앞단이 "뒤쪽 서버가 없다"고 답함). 요청이 서버에 닿지 않았으니 인스타그램에도 가지 않았다.
// 앱은 이것을 "인스타그램이 받지 않았어요"로 보여 줬고, 사람은 될 때까지 다시 눌렀다.
// 여기서는 그런 답(502·503이면서 서버의 JSON 답이 아님)만 골라, 잠시 기다렸다 같은 요청을 다시 보낸다.
// 서버가 직접 낸 502(인스타그램이 거절)는 JSON이라 code가 있으므로 다시 보내지 않는다. 504(시간 초과)는 서버가 아직 처리 중일 수 있어 다시 보내지 않는다.

/** 다시 보내기 전 기다리는 시간(ms). 합 45초: 배포 때 다시 켜지는 데 걸린 27초보다 넉넉하다 */
export const GATEWAY_WAITS_MS: readonly number[] = [10_000, 15_000, 20_000];

/** 서버 앞단(nginx)이 "뒤쪽 서버가 없다"고 답한 것: 요청이 서버에 닿지 않았다 */
export function isGatewayHiccup(e: unknown): boolean {
  if (!e || typeof e !== "object") return false;
  const x = e as { status?: unknown; code?: unknown };
  return (x.status === 502 || x.status === 503) && x.code === undefined;
}

/** run을 부르고, 서버가 잠깐 없던 탓이면 waits대로 기다렸다 다시 부른다. onWait(몇 번째, 기다릴 ms)는 화면 안내용 */
export async function retryGateway<T>(run: () => Promise<T>, onWait: (attempt: number, ms: number) => void = () => {},
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)), waits: readonly number[] = GATEWAY_WAITS_MS): Promise<T> {
  for (let i = 0; ; i++) {
    try { return await run(); }
    catch (e) {
      if (!isGatewayHiccup(e) || i >= waits.length) throw e;
      onWait(i + 1, waits[i]);
      await sleep(waits[i]);
    }
  }
}
