import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "node:http";
import { createCashCache } from "../src/lib/cashcache";

test("화면 왕복과 동시 진입은 유효한 포인트 조회 한 번을 공유한다", async () => {
  let time = 0, calls = 0;
  const cache = createCashCache<{ available: number }>(() => time, 15_000);
  const load = async () => { calls++; return { available: calls }; };
  const [first, second] = await Promise.all([cache.read("account-a", load), cache.read("account-a", load)]);
  assert.equal(calls, 1);
  assert.deepEqual(first, second);
  assert.deepEqual(await cache.read("account-a", load), first);
  assert.equal(calls, 1);
  time = 15_000;
  assert.equal((await cache.read("account-a", load)).available, 2);
  assert.equal(calls, 2);
});

test("계정과 수정 후 갱신은 이전 값을 재사용하지 않는다", async () => {
  let calls = 0;
  const cache = createCashCache<number>(() => 0);
  const load = async () => ++calls;
  assert.equal(await cache.read("account-a", load), 1);
  assert.equal(await cache.read("account-b", load), 2);
  cache.invalidate("account-a");
  assert.equal(await cache.read("account-a", load), 3);
});

test("로컬 HTTP 서버에서 화면 왕복과 수정 후 호출 수를 확인한다", async () => {
  let requests = 0;
  const server = createServer((_req, res) => { requests++; res.setHeader("Content-Type", "application/json"); res.end(JSON.stringify({ available: requests })); });
  await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
  try {
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("서버 주소가 없어요");
    const cache = createCashCache<{ available: number }>();
    const load = () => fetch(`http://127.0.0.1:${address.port}/rewards/me`).then(r => r.json());
    await cache.read("account-a", load); // 첫 화면
    await cache.read("account-a", load); // 다른 화면
    await cache.read("account-a", load); // 돌아온 화면
    assert.equal(requests, 1);
    cache.invalidate(); // 리워드 수정 성공
    assert.equal((await cache.read("account-a", load)).available, 2);
    assert.equal(requests, 2);
  } finally { server.close(); }
});

test("오프라인 실패는 저장하지 않고 연결 복구 뒤 다시 요청한다", async () => {
  const cache = createCashCache<number>();
  let calls = 0;
  const load = async () => { if (++calls === 1) throw new Error("offline"); return 7; };
  await assert.rejects(cache.read("account-a", load), /offline/);
  assert.equal(await cache.read("account-a", load), 7);
  assert.equal(calls, 2);
});
