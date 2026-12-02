// 같은 저장 키의 모든 작업을 순서대로 실행한다. 대기자의 제한 시간은 진행 중 쓰기를 취소하거나 장벽을 풀지 않는다.
export function createStorageBarrier() {
  let tail: Promise<void> = Promise.resolve();
  let pending = 0;
  return {
    run<T>(operation: () => Promise<T>): Promise<T> {
      pending++;
      const result = tail.then(operation);
      tail = result.then(() => {}, () => {}).finally(() => { pending--; });
      return result;
    },
    pending: () => pending,
  };
}
