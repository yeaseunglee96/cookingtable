// 로보터블에 영상 보내기 (S15P31E109-562): who may send, what the person is told, that a video is registered with its record
// before the first byte goes up, and that taking the consent back (or deleting the record) reaches the server first.
import assert from "node:assert/strict";
import { test } from "node:test";
import { type ChunkTransport, uploadResumable } from "../src/lib/chunkcore";
import {
  beforeDelete, CANCELLED_NOTE, canChangeTrainingConsent, cancelSending, mergeEvaluationCampaign, clearOfflineNotes, clearStaleNotes, deliverBlock, deliveryMessage, deliveryNote, deliverySummary, DELETE_BLOCKED, FIRST_ASK_BODY,
  hasOfflineNote, isCancelled, isOfflineNote, isProgressNote, isSending, MASTER_NOTE, NO_CONNECTION, registerFirst, registerWithRecovery, SEND_BODY, SEND_CONFIRM, sendAllTitle, SEND_TITLE,
  SENT_NOTE, startSending, STOPPED_NOTE, stopSending, withdraw, WITHDRAW_FAILED,
} from "../src/lib/delivery";
import type { Rec } from "../src/lib/types";

const rec = (o: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "김치볶음밥", date: "2026-11-11", duration: 90, steps: [], train: true, mark: true, mime: "video/mp4", ...o });
const ok = { loggedIn: true, registered: true, hasVideo: true };
const sent = { upload_id: "u1", at: "2026-11-11T01:00:00Z", done: true };

// ---------- the words ----------
test("the sheet names 로보터블 and says what is sent, how long it stays and what a withdrawal does", () => {
  assert.equal(SEND_TITLE, "이 영상을 로보터블에 보낼까요?");
  assert.equal(SEND_CONFIRM, "보내기");
  for (const part of ["로보터블", "원본과 단계 목록", "와이파이", "30일", "동의를 끄면 서버의 영상은 바로 지우고", "빼 달라고 요청", "개인정보처리방침"])
    assert.ok(SEND_BODY.includes(part), part);
  assert.equal(sendAllTitle(3), "동의한 영상 3편을 로보터블에 보낼까요?");
});

test("the consent texts tell that a video leaves the phone only through 로보터블에 보내기", () => {
  assert.ok(MASTER_NOTE.includes("'로보터블에 보내기'를 눌러야만 서버로 가고"));
  assert.ok(FIRST_ASK_BODY.includes("'로보터블에 보내기'를 누를 때만 서버로 가요"));
  assert.ok(FIRST_ASK_BODY.includes("조리 로봇·분석 모델"));
});

// ---------- who may send ----------
test("a consented video of my own, with a login and a server account, can be sent", () => {
  assert.equal(deliverBlock(rec(), ok, false), null);
  assert.match(deliverBlock(rec(), ok)!, /모집 평가/);
});

test("every other case says why in a short line", () => {
  assert.match(deliverBlock(rec({ sample: true }), ok)!, /예시/);
  // S15P31E109-938: a record brought back from the server may have been filmed on this phone (a logout wipes the videos), so it says only that the video is not here
  assert.equal(deliverBlock(rec({ restored: true }), ok), "이 휴대폰에는 영상이 없어요");
  assert.match(deliverBlock(rec(), { ...ok, loggedIn: false })!, /로그인/);
  assert.match(deliverBlock(rec(), { ...ok, loggedIn: null })!, /로그인/);
  assert.match(deliverBlock(rec(), { ...ok, registered: false })!, /서버에 기록이 연결/);
  assert.match(deliverBlock(rec({ train: false }), ok)!, /동의한 영상만/);
  assert.match(deliverBlock(rec(), { ...ok, hasVideo: false })!, /영상이 없어요/);
});

// ---------- what the screen says ----------
test("the line under a record: sent, stopped half way, or nothing while it is on its way", () => {
  assert.equal(deliveryNote(rec(), false), "");
  assert.equal(deliveryNote(rec({ delivery: sent }), false), SENT_NOTE);
  assert.equal(deliveryNote(rec({ delivery: { ...sent, done: false } }), false), STOPPED_NOTE);
  assert.equal(deliveryNote(rec({ delivery: { ...sent, done: false } }), true), "", "the progress text shows instead");
});

test("the summary counts the videos this phone could send and the ones the server confirmed", () => {
  const s = deliverySummary([rec({ id: "a", delivery: sent }), rec({ id: "b" }), rec({ id: "c", train: false }), rec({ id: "d", sample: true }),
    rec({ id: "e", restored: true }), rec({ id: "f", delivery: { ...sent, done: false } })]);
  assert.deepEqual([s.sent, s.agreed], [1, 3]);
  assert.equal(s.text, "로보터블에 보낸 영상 1 / 동의한 영상 3편");
});

test("a second press while it is on its way does nothing, and the registry forgets a record when it stops", () => {
  assert.equal(startSending("x1"), true);
  assert.equal(startSending("x1"), false);
  assert.equal(isSending("x1"), true);
  assert.equal(stopSending("x1"), false);
  assert.equal(isSending("x1"), false);
});

test("progress text does not outlive the app run that wrote it", () => {
  for (const n of ["서버 확인 중…", "영상 확인 중… 45%", "올리는 중… 37% (다시 연결 2회)", "서버에 등록 중…", "서버가 영상을 확인하는 중…", "올리는 중…"]) assert.ok(isProgressNote(n), n);
  for (const n of ["", undefined, "서버가 바빠요. 잠시 뒤 다시 시도해 주세요", "보낼 수 없음: MP4만 받아요"]) assert.ok(!isProgressNote(n), String(n));
  const list = [rec({ id: "a", uploadNote: "올리는 중… 37%" }), rec({ id: "b", uploadNote: "올리는 중… 5%" }), rec({ id: "c", uploadNote: "서버가 바빠요. 잠시 뒤 다시 시도해 주세요" })];
  const out = clearStaleNotes(list, (id) => id === "b");
  assert.deepEqual(out.map((r) => r.uploadNote), ["", "올리는 중… 5%", "서버가 바빠요. 잠시 뒤 다시 시도해 주세요"], "the one really on its way keeps its text");
  assert.equal(list[0].uploadNote, "올리는 중… 37%", "the input is not changed");
});

// ---------- S15P31E109-715: "could not reach the server" lines do not outlive the moment ----------
// Found on a Galaxy S22: turn a sent video's consent off offline (the line says to try again once connected), connect, even restart the app:
// the line stayed until the switch was pressed again, because it is kept with the record.
const BUSY = "서버가 바빠요. 잠시 뒤 다시 시도해 주세요";

test("the lines that say the server could not be reached are known, and nothing else is taken for one", () => {
  for (const n of [WITHDRAW_FAILED, DELETE_BLOCKED, NO_CONNECTION]) assert.ok(isOfflineNote(n), n);
  assert.equal(deliveryMessage(new TypeError("Network request failed")), NO_CONNECTION, "what a send that never reached the server writes under the video");
  for (const n of ["", undefined, SENT_NOTE, STOPPED_NOTE, CANCELLED_NOTE, "올리는 중… 37%", BUSY, "서버가 아직 켜져 있지 않아요", "보낼 수 없음: MP4만 받아요", "로그인이 끝났어요. 다시 로그인해 주세요", "이 휴대폰에 영상이 없어요"])
    assert.ok(!isOfflineNote(n), String(n));
});

test("at app start the connection lines go with the progress text; what the server said and the sent status stay", () => {
  const list = [
    rec({ id: "a", uploadNote: WITHDRAW_FAILED }),
    rec({ id: "b", uploadNote: NO_CONNECTION, delivery: { ...sent, done: false } }),
    rec({ id: "c", uploadNote: BUSY }),
    rec({ id: "d", uploadNote: "올리는 중… 37%" }),
    rec({ id: "e", uploadNote: DELETE_BLOCKED, delivery: sent }),
    rec({ id: "f" }),
  ];
  const out = clearStaleNotes(list, () => false);
  assert.deepEqual(out.map((r) => r.uploadNote), ["", "", BUSY, "", "", undefined]);
  assert.equal(deliveryNote(out[1], false), STOPPED_NOTE, "an upload that stopped half way still says so");
  assert.equal(deliveryNote(out[4], false), SENT_NOTE, "a video that was sent still says 로보터블에 보냈어요");
  assert.deepEqual(out[4].delivery, sent);
  assert.equal(out[5], list[5], "a record with nothing to clear is the same object");
  assert.equal(list[0].uploadNote, WITHDRAW_FAILED, "the input is not changed");
  // the one really on its way keeps what it says
  assert.equal(clearStaleNotes([rec({ id: "x", uploadNote: NO_CONNECTION })], (id) => id === "x")[0].uploadNote, NO_CONNECTION);
});

test("when the server answers again only the connection lines are taken off, not the progress of a send that is on its way", () => {
  const list = [rec({ id: "a", uploadNote: WITHDRAW_FAILED }), rec({ id: "b", uploadNote: "올리는 중… 5%" }), rec({ id: "c", uploadNote: BUSY, delivery: sent }), rec({ id: "d" })];
  assert.equal(hasOfflineNote(list), true);
  const out = clearOfflineNotes(list);
  assert.deepEqual(out.map((r) => r.uploadNote), ["", "올리는 중… 5%", BUSY, undefined]);
  assert.equal(out[2], list[2]);
  assert.equal(hasOfflineNote(out), false);
  assert.equal(hasOfflineNote([]), false);
  assert.equal(list[0].uploadNote, WITHDRAW_FAILED, "the input is not changed");
});

// ---------- errors ----------
test("a code from the record server wins, whatever the status", () => {
  assert.equal(deliveryMessage({ status: 404, code: "record_not_found" }, "register"), "기록이 서버에 아직 저장되지 않았어요. 잠시 뒤 다시 보내 주세요");
  assert.match(deliveryMessage({ status: 409, code: "consent_off" }, "register"), /동의가 꺼져/);
  assert.match(deliveryMessage({ status: 503, code: "video_delivery_off" }, "register"), /준비가 안/);
  assert.match(deliveryMessage({ status: 502, code: "request_service_unreachable" }, "register"), /서버가 잠시 바빠요/);
  assert.match(deliveryMessage({ status: 404, code: "upload_not_found" }, "register"), /올린 영상을 찾지 못했어요/);
});

test("the same status means different things for the upload server and the record server", () => {
  assert.match(deliveryMessage({ status: 413 }, "upload"), /너무 크거나/);
  assert.match(deliveryMessage({ status: 422 }, "upload"), /720p/);
  assert.match(deliveryMessage({ status: 507 }, "upload"), /저장 공간/);
  assert.equal(deliveryMessage({ status: 413 }, "register"), "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요");
  assert.match(deliveryMessage({ status: 401 }, "register"), /다시 로그인/);
  assert.match(deliveryMessage({ status: 503 }, "register"), /잠시 쉬고/);
});

test("a lost connection, a Korean message the app wrote, and an unknown error", () => {
  assert.match(deliveryMessage(new TypeError("Network request failed")), /인터넷을 확인/);
  assert.match(deliveryMessage({ status: 0 }), /인터넷을 확인/);
  assert.equal(deliveryMessage(new Error("로그인이 필요해요")), "로그인이 필요해요");
  assert.equal(deliveryMessage(new Error("보낼 수 없어요: MP4만 받아요(이 영상은 MOV)")), "보낼 수 없어요: MP4만 받아요(이 영상은 MOV)");
  assert.equal(deliveryMessage(new Error("앱 서비스 오류(418)")), "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요", "a status number is not shown to a person");
  assert.equal(deliveryMessage(new Error("HTTP 404")), "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요");
  assert.equal(deliveryMessage(undefined), "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요");
});

// ---------- registering before the first byte ----------
// a fake upload server that writes down every call, driven by the real piece loop
function fake(log: string[], opts: { failRegister?: boolean } = {}): { transport: ChunkTransport; register: (id: string) => Promise<void> } {
  const base: ChunkTransport = {
    create: async () => { log.push("create"); return { id: "u1", chunk: 4, parts: [] }; },
    status: async () => [],
    put: async (_id, i) => { log.push(`put ${i}`); },
    finalize: async () => { log.push("finalize"); return { input_ref: "media:u1" }; },
  };
  const register = async (id: string) => { log.push(`register ${id}`); if (opts.failRegister) throw Object.assign(new Error("앱 서비스 오류(409)"), { status: 409, code: "consent_off" }); };
  return { transport: registerFirst(base, register), register };
}
const src = (n: number) => ({ size: n, read: async (o: number, l: number) => new Uint8Array(l).fill(o + 1) });

test("the session is registered right after it is made and before any piece is sent", async () => {
  const log: string[] = [];
  const { transport } = fake(log);
  const done = await uploadResumable(src(10), transport, { chunk: 4, wait: async () => {} });
  assert.deepEqual(log, ["create", "register u1", "put 0", "put 1", "put 2", "finalize"]);
  assert.equal(done.id, "u1");
});

test("when the registration is refused nothing is uploaded", async () => {
  const log: string[] = [];
  const { transport } = fake(log, { failRegister: true });
  await assert.rejects(uploadResumable(src(10), transport, { chunk: 4, wait: async () => {} }), (e: { code?: string }) => e.code === "consent_off");
  assert.deepEqual(log, ["create", "register u1"], "no piece, no finalize");
});

test("a missing record or consent is made good and the registration asked once more", async () => {
  const tries: string[] = [];
  const err = (code: string) => Object.assign(new Error("x"), { status: 404, code });
  await registerWithRecovery(async () => { tries.push("try"); if (tries.length === 1) throw err("record_not_found"); }, async (code) => { tries.push(`fix ${code}`); });
  assert.deepEqual(tries, ["try", "fix record_not_found", "try"]);
  const second: string[] = [];
  await assert.rejects(registerWithRecovery(async () => { second.push("try"); throw err("consent_off"); }, async (c) => { second.push(`fix ${c}`); }), (e: { code?: string }) => e.code === "consent_off");
  assert.deepEqual(second, ["try", "fix consent_off", "try"], "asked once more, not again");
});

test("any other refusal, or no way to recover, goes straight to the caller", async () => {
  let fixes = 0;
  await assert.rejects(registerWithRecovery(async () => { throw Object.assign(new Error("x"), { code: "upload_not_found" }); }, async () => { fixes++; }));
  await assert.rejects(registerWithRecovery(async () => { throw Object.assign(new Error("x"), { code: "consent_off" }); }));
  assert.equal(fixes, 0);
});

// ---------- withdrawal ----------
test("a record that is not on the server switches off at once and the server is told on the side", async () => {
  const told: boolean[] = [];
  const w = await withdraw(rec(), async (r) => { told.push(r.train); throw new Error("offline"); }, true);   // a failed message must not matter here
  assert.deepEqual(w, { ok: true, patch: { train: false } });
  assert.deepEqual(told, [false]);
  const quiet: boolean[] = [];
  await withdraw(rec(), async (r) => { quiet.push(r.train); }, false);
  assert.deepEqual(quiet, [], "the record server is off: nothing to tell");
});

test("a video on the server: the switch goes off only after the server accepted it, and then delivery is cleared", async () => {
  const told: Rec[] = [];
  const w = await withdraw(rec({ delivery: sent, uploadNote: "x" }), async (r) => { told.push(r); }, true);
  assert.deepEqual(w, { ok: true, patch: { train: false, delivery: undefined, uploadNote: "" } });
  assert.equal(told.length, 1);
  assert.equal(told[0].train, false, "the server is told train:false");
});

test("a video on the server and no connection: the switch stays on and the person is told", async () => {
  const w = await withdraw(rec({ delivery: sent }), async () => { throw new Error("offline"); }, true);
  assert.deepEqual(w, { ok: false, note: WITHDRAW_FAILED });
  assert.match(WITHDRAW_FAILED, /연결하지 못해서 아직 끌 수 없어요/);
  // a send that stopped half way has its session registered too, so it counts as being on the server
  const half = await withdraw(rec({ delivery: { ...sent, done: false } }), async () => { throw new Error("offline"); }, true);
  assert.equal(half.ok, false);
});

test("taking the consent back while a video is on its way stops it from being recorded as sent", async () => {
  assert.equal(startSending("w1"), true);
  await withdraw(rec({ id: "w1", delivery: { ...sent, done: false } }), async () => { throw new Error("offline"); }, true);
  assert.equal(isCancelled("w1"), false, "a withdrawal the server did not accept changes nothing");
  await withdraw(rec({ id: "w1", delivery: { ...sent, done: false } }), async () => {}, true);
  assert.equal(isCancelled("w1"), true);
  assert.equal(stopSending("w1"), true, "the sender is told once it stops");
  assert.equal(isCancelled("w1"), false);
  // before the server registered anything (the file is still being read) the switch goes off at once and the send stops there
  assert.equal(startSending("w2"), true);
  await withdraw(rec({ id: "w2" }), async () => {}, true);
  assert.equal(stopSending("w2"), true);
  cancelSending("nobody");   // no record on its way: nothing happens
  assert.equal(CANCELLED_NOTE, "동의를 꺼서 보내지 않았어요");
});

test("a record with a video on the server is deleted only after the server took the consent back", async () => {
  assert.equal(await beforeDelete(rec(), async () => { throw new Error("must not be called"); }), null, "nothing was sent: delete as before");
  const told: boolean[] = [];
  assert.equal(await beforeDelete(rec({ delivery: sent }), async (r) => { told.push(r.train); }), null);
  assert.deepEqual(told, [false]);
  assert.equal(await beforeDelete(rec({ delivery: sent }), async () => { throw new Error("offline"); }), DELETE_BLOCKED);
  assert.match(DELETE_BLOCKED, /아직 지울 수 없어요/);
});

test("모집 평가 기록은 기존 동의가 켜져 있어도 전송하지 않고 철회만 허용한다", () => {
  const evaluation=rec({upload:{request_id:"request",state:"succeeded",sent:"now",purpose:"evaluation",campaign_id:"campaign"}});
  assert.match(deliverBlock(evaluation,ok)!,/학습 영상으로 보내지 않아요/);
  assert.equal(canChangeTrainingConsent(evaluation,true),false);
  assert.equal(canChangeTrainingConsent(evaluation,false),true);
  const restored=rec({upload:undefined,evaluationCampaignId:"campaign",restored:true});
  assert.match(deliverBlock(restored,ok)!,/학습 영상으로 보내지 않아요/);assert.equal(canChangeTrainingConsent(restored,true),false);assert.equal(canChangeTrainingConsent(restored,false),true);
  const legacy=rec();assert.equal(deliverBlock(legacy,ok,false),null);assert.equal(canChangeTrainingConsent(legacy,true,false),true);assert.equal(canChangeTrainingConsent(legacy,true),false);
  const mixed=[evaluation,legacy];assert.deepEqual(mixed.filter(r=>deliverBlock(r,ok,false)===null).map(r=>r.id),[legacy.id]);
});

test("서버 평가 목적은 복원과 기존 로컬 기록에 유지되고 누락 응답은 지우지 않는다",()=>{
 const local=rec(), marked=mergeEvaluationCampaign(local,"campaign");
 assert.equal(marked.evaluationCampaignId,"campaign");assert.equal(canChangeTrainingConsent(marked,true),false);
 assert.equal(mergeEvaluationCampaign(marked,undefined),marked);assert.equal(mergeEvaluationCampaign(marked,null),marked);
 assert.equal(mergeEvaluationCampaign(local,null),local);
});

test("평가 기록 철회는 서버 연결과 응답을 확인한 뒤에만 로컬 동의를 끈다",async()=>{
 const evaluation=rec({train:true,upload:{request_id:"request",state:"succeeded",sent:"now",purpose:"evaluation",campaign_id:"campaign",ownerId:"owner"}});let calls=0;
 const offline=await withdraw(evaluation,async()=>{calls++;},false);assert.equal(offline.ok,false);assert.equal(calls,0);assert.equal(evaluation.train,true);
 const denied=await withdraw(evaluation,async()=>{calls++;throw Object.assign(new Error("unauthorized"),{status:401});},true);assert.equal(denied.ok,false);assert.equal(evaluation.train,true);
 const ok=await withdraw(evaluation,async(r)=>{calls++;assert.equal(r.train,false);},true);assert.equal(ok.ok,true);if(ok.ok)assert.equal(ok.patch.train,false);assert.equal(calls,2);
});

// ---------- S15P31E109-733: the phone's fetch throws a FetchError, not a TypeError ----------
// The phone app's global fetch is Expo's (expo/src/winter/fetch): an Error subclass with the message "fetch failed: <cause>". deliveryMessage
// only knew TypeError, so on the phone a send that never reached the server wrote the general "영상을 보내지 못했어요" under the video, and that
// line is not one of the "cannot reach the server" notes that go away once the server answers again.
class FetchError extends Error {
  constructor(message: string) { super(`fetch failed: ${message}`); }
}

test("Expo's FetchError is a lost connection: the line under the video is the one that clears once the server answers", () => {
  const e = new FetchError("Unable to resolve host \"k15e109.p.ssafy.io\": No address associated with hostname");
  assert.equal(e instanceof TypeError, false);
  assert.equal(deliveryMessage(e), NO_CONNECTION);
  assert.equal(deliveryMessage(e, "upload"), NO_CONNECTION);
  assert.equal(deliveryMessage(e, "register"), NO_CONNECTION);
  assert.ok(isOfflineNote(deliveryMessage(e)));
  assert.deepEqual(clearOfflineNotes([rec({ uploadNote: deliveryMessage(e) })]).map((r) => r.uploadNote), [""]);
  // an error that carries a status is the server's answer, however it was made
  assert.equal(deliveryMessage(Object.assign(new FetchError("x"), { status: 503 }), "upload"), "서버가 잠시 쉬고 있어요");
  assert.match(deliveryMessage(Object.assign(new FetchError("x"), { status: 401 })), /다시 로그인/);
  // and an error that only looks similar is not taken for one
  assert.equal(deliveryMessage(new Error("the fetch failed")), "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요");
});
