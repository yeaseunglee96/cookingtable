// S15P31E109-969 (Galaxy S22, 0.4.11): 기록을 지운 뒤에도 그 기록의 작성 중 초안이 남았다. 홈에는 "이전 영상을 열 수 없어 작성 중인 단계를 이어 볼 수 없어요…"가
// 계속 나오고, 다음 영상을 고를 때마다 "새 영상을 시작할까요?"를 물었다. 초안에는 기록과 같은 id가 있고, 초안의 영상은 그 기록의 영상이라 기록을 지우면 영상도 지워진다.
// 남은 초안은 다시 열 수 없다. 이제 기록을 지우면 그 기록의 초안(화면의 것, 휴대폰에 보관한 것, "열 수 없음" 표시)도 함께 지우고, 이미 남은 초안은 시작할 때 정리한다.
// 휴대폰 없이: 결정 함수(lib/draftkeep.ts)와, 그 함수를 부르는 state.tsx의 연결(소스)로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { draftsAfterDelete, needsReplaceAsk, startDraft, type DraftState } from "../src/lib/draftkeep";
import type { KeptDraft } from "../src/lib/origin";
import type { Rec } from "../src/lib/types";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

const rec = (id: string, o: Partial<Rec> = {}): Rec => ({
  id, dish: "볶음밥", date: "2026-11-19", duration: 60, steps: [{ label: "밥 볶기", start: 0, end: 30 }, { label: "간 맞추기", start: 30, end: 60 }],
  train: true, mark: false, mime: "video/mp4", origin: "read", ...o,
} as Rec);
const kept = (id: string, o: Partial<KeptDraft> = {}): KeptDraft => ({ rec: rec(id), uri: `file:///app/videos/${id}.mp4`, at: "2026-11-19T10:00:00Z", ...o });

test("기록을 지우면 그 기록의 초안은 화면의 것도 휴대폰에 보관한 것도 함께 지운다", () => {
  assert.deepEqual(draftsAfterDelete(["r1"], { draftId: "r1", keptId: "r1", unavailable: false }), { screen: true, kept: true, unavailable: false });
  assert.deepEqual(draftsAfterDelete(["r1"], { draftId: null, keptId: "r1", unavailable: false }), { screen: false, kept: true, unavailable: false }, "앱을 다시 켠 뒤라 화면에는 없고 보관한 것만 있다");
  assert.deepEqual(draftsAfterDelete(["r1"], { draftId: "r1", keptId: null, unavailable: false }), { screen: true, kept: true, unavailable: false }, "보관본을 못 읽어도 화면의 초안이면 보관본도 비운다");
});

test("'열 수 없음' 표시는 지우는 기록의 보관 초안에 대한 것일 때만 함께 내린다", () => {
  assert.deepEqual(draftsAfterDelete(["r1"], { keptId: "r1", unavailable: true }), { screen: false, kept: true, unavailable: true });
  assert.deepEqual(draftsAfterDelete(["r1"], { keptId: "r2", unavailable: true }), { screen: false, kept: false, unavailable: false }, "다른 기록의 초안 표시는 그대로");
  assert.equal(draftsAfterDelete(["r1"], { keptId: "r1", unavailable: false }).unavailable, false, "없던 표시를 만들지 않는다");
});

test("다른 기록의 초안, 초안이 없을 때, id가 없는 보관본은 건드리지 않는다", () => {
  assert.deepEqual(draftsAfterDelete(["r1"], { draftId: "r2", keptId: "r2", unavailable: false }), { screen: false, kept: false, unavailable: false });
  assert.deepEqual(draftsAfterDelete(["r1"], { unavailable: false }), { screen: false, kept: false, unavailable: false });
  assert.deepEqual(draftsAfterDelete(["r1"], { draftId: undefined, keptId: undefined, unavailable: true }), { screen: false, kept: false, unavailable: false });
  assert.deepEqual(draftsAfterDelete([], { draftId: "r1", keptId: "r1", unavailable: true }), { screen: false, kept: false, unavailable: false });
});

test("기록 모두 지우기: 지워진 여러 기록 가운데 하나의 초안이면 지우고, 저장한 적 없는 기록의 초안은 남긴다", () => {
  assert.deepEqual(draftsAfterDelete(["a", "b", "c"], { draftId: "b", keptId: "b", unavailable: false }), { screen: true, kept: true, unavailable: false });
  assert.deepEqual(draftsAfterDelete(["a", "b", "c"], { draftId: "new", keptId: "new", unavailable: false }), { screen: false, kept: false, unavailable: false });
});

// 앱을 시작할 때 보관한 초안을 어떻게 할까
test("시작할 때: 열 수 있으면 열고, 영상이 없으면 전처럼 알리고, 지운 기록의 것이면 잊는다", () => {
  const has = () => true, none = () => false;
  assert.equal(startDraft(null, has, []), "none");
  assert.equal(startDraft(kept("r1"), has, []), "reopen");
  assert.equal(startDraft(kept("r1"), has, ["r1"]), "reopen", "영상이 있으면 지운 기록의 id여도 이어서 볼 수 있다(지우기가 영상을 지우므로 보통 없는 경우)");
  assert.equal(startDraft(kept("r1"), none, []), "unavailable", "영상을 열 수 없는 초안은 전처럼 알린다");
  assert.equal(startDraft(kept("r1"), none, ["r2"]), "unavailable", "지운 다른 기록 때문에 잊지 않는다");
  assert.equal(startDraft(kept("r1"), none, undefined), "unavailable");
  assert.equal(startDraft(kept("r1"), none, ["r2", "r1"]), "drop", "열 수 없고 기록도 지웠다: 이 수정 전에 지운 기록이 남긴 초안");
  assert.equal(startDraft(kept("r1", { rec: rec("r1", { steps: [] }) }), has, ["r1"]), "drop", "단계가 없는 보관본도 지운 기록의 것이면 잊는다");
  assert.equal(startDraft({ ...kept("r1"), rec: undefined as unknown as Rec }, none, ["r1"]), "unavailable", "id를 읽을 수 없는 보관본은 건드리지 않고 알린다");
});

// 갤럭시 S22의 순서를 이 결정 함수들로 따라가 본다: 분석을 다시 열어 초안이 만들어짐 → 기록 지우기 → 홈이 알리나, 다음 영상이 묻나
type Phone = { records: string[]; deleted: string[]; videos: Set<string>; draft: Rec | null; kept: KeptDraft | null; unavailable: boolean };
function phoneWithReopenedDraft(): Phone {
  const draft = rec("r1");
  return { records: ["r1"], deleted: [], videos: new Set(["r1"]), draft, kept: kept("r1"), unavailable: false };
}
// 기록 지우기(state.tsx deleteRecord): 영상과 기록을 지우고(afterDelete), 같은 id의 초안을 함께 지운다(forgetDraftsOf)
function deleteRecord(p: Phone, id: string, withDrafts: boolean) {
  p.videos.delete(id); p.records = p.records.filter((x) => x !== id); p.deleted = [...new Set([...p.deleted, id])];
  if (!withDrafts) return;
  const plan = draftsAfterDelete([id], { draftId: p.draft?.id, keptId: p.kept?.rec?.id, unavailable: p.unavailable });
  if (plan.kept) p.kept = null;
  if (plan.screen) p.draft = null;
  if (plan.unavailable) p.unavailable = false;
}
// 앱을 다시 켬(state.tsx 시작): 보관한 초안을 결정 함수대로 처리한다
function restart(p: Phone): Phone {
  const exists = (uri: string) => [...p.videos].some((id) => uri.endsWith(`/${id}.mp4`));
  const what = startDraft(p.kept, exists, p.deleted);
  const next: Phone = { ...p, draft: null, unavailable: false };
  if (what === "reopen" && p.kept) next.draft = p.kept.rec;
  else if (what === "drop") next.kept = null;
  else if (what === "unavailable") next.unavailable = true;
  return next;
}
const asked = (p: Phone): boolean => needsReplaceAsk({ draft: p.draft, unavailable: p.unavailable, hasVideo: !!p.draft, saved: false } satisfies DraftState);

test("S22 순서: 기록을 지운 뒤 앱을 다시 켜도 홈은 '이전 영상을 열 수 없어요'를 말하지 않고 다음 영상은 묻지 않는다", () => {
  const p = phoneWithReopenedDraft();
  deleteRecord(p, "r1", true);
  assert.equal(p.draft, null);
  assert.equal(p.kept, null, "휴대폰에 보관한 초안도 없다");
  const after = restart(p);
  assert.equal(after.unavailable, false, "홈의 '이전 영상을 열 수 없어…' 줄이 없다");
  assert.equal(after.draft, null);
  assert.equal(asked(after), false, "다음 영상에서 '새 영상을 시작할까요?'를 묻지 않는다");
});

test("고치기 전 순서(초안을 남김)는 같은 증상이 된다: 이 시험이 증상을 잡아내는지 확인", () => {
  const p = phoneWithReopenedDraft();
  deleteRecord(p, "r1", false);   // 전의 deleteRecord: 초안을 건드리지 않는다
  const after = restart({ ...p, deleted: [] });   // 지운 기록 표시도 없다고 하면 전과 똑같이 "열 수 없음"
  assert.equal(after.unavailable, true);
  assert.equal(asked(after), true, "다음 영상마다 '새 영상을 시작할까요?'");
});

test("이미 그 상태인 휴대폰(고치기 전 빌드가 남긴 초안)은 새 빌드를 처음 켤 때 정리된다", () => {
  const p = phoneWithReopenedDraft();
  deleteRecord(p, "r1", false);   // 전 빌드에서 지움: 초안이 남고, 지운 기록 id는 표시돼 있다
  assert.ok(p.kept && p.deleted.includes("r1"));
  const after = restart(p);
  assert.equal(after.kept, null, "남은 초안을 잊는다");
  assert.equal(after.unavailable, false);
  assert.equal(asked(after), false);
});

test("다른 기록을 지워도 지금 만드는 초안(저장하지 않은 기록)은 그대로다", () => {
  const p = phoneWithReopenedDraft();
  p.draft = rec("new1"); p.kept = kept("new1"); p.videos.add("new1");
  deleteRecord(p, "r1", true);
  assert.equal(p.draft?.id, "new1");
  assert.equal(p.kept?.rec.id, "new1");
  assert.equal(restart(p).draft?.id, "new1", "다시 켜도 이어서 볼 수 있다");
});

// state.tsx의 연결
test("state.tsx: 기록을 지우면(deleteRecord·resetAll) 같은 id의 초안을 함께 지우고, 시작할 때 보관 초안을 결정 함수로 정한다", () => {
  const state = src("lib", "state.tsx");
  assert.match(state, /import \{ draftsAfterDelete, startDraft \} from "\.\/draftkeep";/);
  // the one place that forgets: the plan is made from the draft on screen, the one kept on the phone and the mark; the kept one is removed with Store.keepDraft(null)
  const forget = state.slice(state.indexOf("async function forgetDraftsOf("), state.indexOf("// the latest data, so several updates in a row"));
  assert.ok(forget.length > 200, "forgetDraftsOf is found");
  assert.match(forget, /const kept = await Store\.keptDraft\(\);/);
  assert.match(forget, /draftsAfterDelete\(ids, \{ draftId: currentDraft\.current\?\.id, keptId: kept\?\.rec\?\.id, unavailable: unavailableRef\.current \}\)/);
  assert.match(forget, /const wrote = plan\.kept \? Store\.keepDraft\(null\) : null;/);
  assert.match(forget, /if \(plan\.screen\) \{ currentDraft\.current = null; uriRef\.current = null; setDraftState\(null\); setDraftUri\(null\); setDeferredDraft\(false\); \}/);
  assert.match(forget, /if \(plan\.unavailable\) \{ unavailableRef\.current = false; setUnavailableDraft\(false\); \}/);
  // deleting one record: after the record and its video are gone
  const del = state.slice(state.indexOf("deleteRecord: async (id) => {"), state.indexOf("setMarkDefault: (v) =>"));
  assert.ok(del.length > 100, "deleteRecord is found");
  assert.match(del, /commit\(\(d\) => afterDelete\(d, id\)\);\n\s+await forgetDraftsOf\(\[id\]\);/);
  // 이 기기의 기록 모두 지우기
  const reset = state.slice(state.indexOf("resetAll: async () => {"), state.indexOf("wipeForLogout: async"));
  assert.ok(reset.length > 100, "resetAll is found");
  assert.match(reset, /deleted: markDeleted\(d\.deleted, ids\)[^\n]*\n\s+await forgetDraftsOf\(ids\);/);
  // start: the decision comes from draftkeep.startDraft, and what it says is done
  assert.match(state, /const start = startDraft\(k, Store\.videoExists, d\.deleted\);/);
  assert.match(state, /if \(start === "reopen" && k\) \{ uriRef\.current = k\.uri; setDraftState\(\{ \.\.\.k\.rec,/);
  assert.match(state, /else if \(start === "drop"\) await Store\.keepDraft\(null\);/);
  assert.match(state, /else if \(start === "unavailable"\) setUnavailableDraft\(true\);/);
});

test("abandonUnsent(영상 보내기 그만두기)·기록장의 지우기도 같은 deleteRecord를 지나므로 초안이 함께 정리된다", () => {
  for (const [file, pattern] of [["lib/resumeUnsent.ts", /await deleteRecord\(u\.id\)/], ["app/(tabs)/me.tsx", /await deleteRecord\(r\.id\);/], ["app/card.tsx", /await deleteRecord\(saved\.id\);/]] as const) {
    assert.match(src(...file.split("/")), pattern, file);
  }
});
