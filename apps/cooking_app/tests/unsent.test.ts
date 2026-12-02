// S15P31E109-881: an upload stopped by closing the app is remembered and offered again
import assert from "node:assert/strict";
import { test } from "node:test";
import { forgetUnsent, rememberUnsent, unsentFor, UNSENT_KEEP_MS, type KV } from "../src/lib/unsentcore";

function mem(): KV & { m: Map<string, string> } {
  const m = new Map<string, string>();
  return { m, getItem: async (k) => m.get(k) ?? null, setItem: async (k, v) => { m.set(k, v); } };
}
const at = "2026-11-16T09:00:00.000Z", now = Date.parse(at) + 60_000;
const u = (id: string, owner = "o1") => ({ id, owner, name: "김치볶음밥", duration: 300, savedAt: at });

test("remembered until sent, per account, not the running one", async () => {
  const kv = mem();
  await rememberUnsent(kv, u("r1")); await rememberUnsent(kv, u("r2", "o2"));
  assert.deepEqual((await unsentFor(kv, "o1", null, now)).map((x) => x.id), ["r1"]);
  assert.deepEqual(await unsentFor(kv, "o1", "r1", now), []);
  await forgetUnsent(kv, "r1");
  assert.deepEqual(await unsentFor(kv, "o1", null, now), []);
  assert.equal((await unsentFor(kv, "o2", null, now)).length, 1);
});

test("same id is kept once, old ones and broken storage are ignored", async () => {
  const kv = mem();
  await rememberUnsent(kv, u("r1")); await rememberUnsent(kv, u("r1"));
  assert.equal((await unsentFor(kv, "o1", null, now)).length, 1);
  assert.deepEqual(await unsentFor(kv, "o1", null, Date.parse(at) + UNSENT_KEEP_MS + 1), []);
  kv.m.set("recipick-unsent-uploads-v1", "{not json");
  assert.deepEqual(await unsentFor(kv, "o1", null, now), []);
});

// S15P31E109-869: one stopped send per account, the same video picked again continues it, and the card says how far it got
import { noteSentPct, otherVideoAsk, sameBytes, samePick, stoppedUnsent, unsentCard } from "../src/lib/unsentcore";

test("a new send replaces the account's stopped one and hands back what it dropped", async () => {
  const kv = mem();
  // an older build kept several
  kv.m.set("recipick-unsent-uploads-v1", JSON.stringify([u("a"), u("b"), u("x", "o2")]));
  const dropped = await rememberUnsent(kv, u("c"));
  assert.deepEqual(dropped.map((x) => x.id).sort(), ["a", "b"]);
  assert.deepEqual((await unsentFor(kv, "o1", null, now)).map((x) => x.id), ["c"]);
  assert.equal((await stoppedUnsent(kv, "o2", null, now))?.id, "x");   // another account's mark stays
  assert.equal(await stoppedUnsent(kv, "o1", "c", now), null);          // not while it runs
});

test("how far it got is kept in steps of 5 points and survives being remembered again", async () => {
  const kv = mem();
  await rememberUnsent(kv, u("r1"));
  await noteSentPct(kv, "r1", 3);
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.sentPct, undefined);
  await noteSentPct(kv, "r1", 41.7);
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.sentPct, 41);
  await noteSentPct(kv, "r1", 43);
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.sentPct, 41);
  await rememberUnsent(kv, u("r1"));   // the resumed send marks itself again
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.sentPct, 41);
  await noteSentPct(kv, "nope", 90);   // nothing to note
  await noteSentPct(kv, "r1", 100);
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.sentPct, 99);
});

test("the same pick or the kept copy is the stopped video; another is not", () => {
  const s = { id: "rabc", pickedUri: "content://media/external/video/12" };
  assert.equal(samePick(s, "content://media/external/video/12"), "address");
  assert.equal(samePick(s, "file:///data/user/0/x/files/videos/rabc.mp4"), "address");
  assert.equal(samePick(s, "content://media/external/video/13"), null);
  assert.equal(samePick({ id: "rabc" }, "content://media/external/video/12"), null);
  assert.equal(samePick(s, null), null);
  // the gallery picker gives a new cache address at every pick (phone check 11-17): the same size and length is the same video
  const kept = { id: "rabc", pickedUri: "file:///cache/ImagePicker/a1.mp4", bytes: 308_529_934, duration: 321.0 };
  assert.equal(samePick(kept, "file:///cache/ImagePicker/b2.mp4", { bytes: 308_529_934, duration: 320.6 }), "size");
  assert.equal(samePick(kept, "file:///cache/ImagePicker/b2.mp4", { bytes: 308_529_935, duration: 321.0 }), null);
  assert.equal(samePick(kept, "file:///cache/ImagePicker/b2.mp4", { bytes: 308_529_934, duration: 330 }), null);
  assert.equal(samePick({ id: "r", duration: 321 }, "x", { bytes: 0, duration: 321 }), null);
  // a size match is confirmed by the bytes: two test files of equal size (phone check 11-17) differ in their last piece
  const u8 = (...v: number[]) => new Uint8Array(v);
  assert.equal(sameBytes([u8(1, 2), u8(9)], [u8(1, 2), u8(9)]), true);
  assert.equal(sameBytes([u8(1, 2), u8(9)], [u8(1, 2), u8(8)]), false);
  assert.equal(sameBytes([u8(1, 2)], [u8(1, 2, 3)]), false);
});

test("the card and the question say the dish and how far it got", () => {
  assert.deepEqual(unsentCard({ name: "김치볶음밥", sentPct: 40, bytes: 102_800_000 }), {
    title: "김치볶음밥 영상 보내기가 멈췄어요", sub: "40%까지 보냈어요 (41.1 / 102.8MB). 이어 보내기를 누르면 멈춘 곳부터 보내요." });
  assert.match(unsentCard({ name: "" }).title, /^오늘의 요리 영상 보내기가 멈췄어요$/);
  assert.match(unsentCard({ name: "떡국" }).sub, /^앱이 닫혀서 멈췄어요/);
  assert.match(otherVideoAsk({ name: "떡국", sentPct: 40 }).body, /떡국 영상을 40%까지 보냈어요\. 새 영상을 보내면 멈춘 영상은 지워요/);
});

// S15P31E109-914: the stopped card offline (account seen last online) and with why it stopped
import { lastOwner, noteUnsentFailure, rememberOwner, stoppedCardView } from "../src/lib/unsentcore";

test("the account seen last online is kept for the offline card", async () => {
  const kv = mem();
  assert.equal(await lastOwner(kv), null);
  await rememberOwner(kv, "o1"); await rememberOwner(kv, "o1");
  assert.equal(await lastOwner(kv), "o1");
  await rememberOwner(kv, "o2");
  assert.equal(await lastOwner(kv), "o2");
});

test("a failure is noted on the mark and a new send of it clears the note", async () => {
  const kv = mem();
  await rememberUnsent(kv, u("r1"));
  await noteUnsentFailure(kv, "r1", { kind: "network", title: "인터넷 연결이 끊겼어요", retry: true });
  await noteUnsentFailure(kv, "nope", { kind: "network", title: "x", retry: true });   // no mark: nothing happens
  assert.deepEqual((await stoppedUnsent(kv, "o1", null, now))?.failure, { kind: "network", title: "인터넷 연결이 끊겼어요", retry: true });
  await rememberUnsent(kv, u("r1"));   // 이어 보내기 marks it again
  assert.equal((await stoppedUnsent(kv, "o1", null, now))?.failure, undefined);
});

test("the card says why and offers the button that fits", () => {
  const base = { name: "김치찌개", sentPct: 43, bytes: 308_500_000 };
  const closed = stoppedCardView(base, true);
  assert.deepEqual([closed.title, closed.sub, closed.why, closed.button, closed.action],
    ["김치찌개 영상 보내기가 멈췄어요", "43%까지 보냈어요 (132.7 / 308.5MB)", "앱이 닫혀서 멈췄어요", "이어 보내기", "resume"]);
  const off = stoppedCardView(base, false);
  assert.deepEqual([off.why, off.button, off.action], ["인터넷에 연결되면 이어 보낼 수 있어요", "이어 보내기 · 연결을 기다리는 중", "wait"]);
  const net = stoppedCardView({ ...base, failure: { kind: "network", title: "인터넷 연결이 끊겼어요", retry: true } }, true);
  assert.deepEqual([net.why, net.action], ["인터넷 연결이 끊겼어요", "resume"]);
  const fresh = stoppedCardView({ ...base, failure: { kind: "server", title: "올리는 도중 데이터가 맞지 않았어요", retry: true, fresh: true } }, true);
  assert.deepEqual([fresh.sub, fresh.button, fresh.action], ["올린 부분을 서버에서 비웠어요", "처음부터 다시 올리기", "fresh"]);
  const login = stoppedCardView({ ...base, failure: { kind: "login", title: "로그인이 필요해요", retry: true } }, true);
  assert.deepEqual([login.button, login.action], ["로그인하고 이어서 올리기", "login"]);
  // a video that cannot be sent: another one, online or not (it does not wait for a connection)
  const gone = stoppedCardView({ ...base, failure: { kind: "device", title: "영상 파일을 읽지 못했어요", retry: false } }, false);
  assert.deepEqual([gone.title, gone.why, gone.button, gone.action], ["김치찌개 영상을 보낼 수 없어요", "영상 파일을 읽지 못했어요", "다른 영상 고르기", "pick"]);
  // nothing up yet
  assert.equal(stoppedCardView({ name: "" }, true).sub, "아직 올라간 부분이 없어요");
  // offline with a noted network failure still waits
  assert.equal(stoppedCardView({ ...base, failure: { kind: "network", title: "인터넷 연결이 끊겼어요", retry: true } }, false).action, "wait");
});
