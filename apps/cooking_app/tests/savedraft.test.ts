// S15P31E109-938 (QA 0.4.4 이예승 13:35 "큰 문제"): 단계 확인 화면의 "마치기"가 '내 요리'에 기록을 남기지 않았다.
// 마치기와 레시피 카드 화면이 같이 쓰는 저장(lib/savedraft.ts)을 휴대폰 없이 흉내 낸 기록장·초안으로 확인한다.
import assert from "node:assert/strict";
import { test } from "node:test";
import { POINTS } from "../src/lib/domain";
import { homeDraftCard, savedToMine } from "../src/lib/reviewsave";
import { recordFromDraft, saveDraftToMine, type SaveIO } from "../src/lib/savedraft";
import type { Rec } from "../src/lib/types";

const step = (label: string, start: number, end: number, extra: Partial<Rec["steps"][number]> = {}) => ({ label, start, end, confirmed: true, ...extra }) as Rec["steps"][number];
const draftOf = (o: Partial<Rec> = {}): Rec => ({
  id: "r1", dish: "볶음밥", date: "2026-11-17", duration: 60, steps: [step("밥 볶기", 0, 30), step("간 맞추기", 30, 60)],
  train: false, mark: false, mime: "video/mp4", origin: "read", readId: "read-1", confirmMode: "step", cover: 1, ...o,
} as Rec);

// a phone in memory: record book, draft, stored videos, the server queue
function phone(records: Rec[] = [], o: { failVideo?: boolean; failRecord?: boolean } = {}) {
  const p = { records, draft: null as Rec | null, videos: new Set<string>(), queued: [] as string[], points: 0 };
  const io: SaveIO = {
    putVideo: async (id) => { if (o.failVideo) throw new Error("full"); p.videos.add(id); },
    deleteVideo: async (id) => { p.videos.delete(id); },
    saveRecord: async (r, points) => { if (o.failRecord) throw new Error("no"); p.records = [...p.records.filter((x) => x.id !== r.id), r]; p.points += points; return []; },
    updateRecord: async (id, patch) => { p.records = p.records.map((r) => (r.id === id ? { ...r, ...patch } : r)); return true; },
    clearDraft: () => { p.draft = null; },
    syncToService: async (id) => { p.queued.push(id); return ""; },
  };
  return { p, io };
}
// what home draws for the draft (app/(tabs)/index.tsx): no draft, no card
const homeCard = (draft: Rec | null, records: Rec[]) => draft && !draft.sample
  ? homeDraftCard({ dish: draft.dish, confirmed: !!draft.confirmMode, saved: savedToMine(records, draft.id), alreadySavedCopy: false }) : null;

test("마치기 → 내 요리에 기록이 생기고 초안 카드가 사라진다", async () => {
  const { p, io } = phone();
  p.draft = draftOf();
  assert.ok(homeCard(p.draft, p.records), "before: home offers to go on with the steps");
  const out = await saveDraftToMine(recordFromDraft(p.draft, true), "file:///v.mp4", p.records, io);
  assert.equal(out.kind, "saved");
  assert.equal(p.records.length, 1);
  const r = p.records[0];
  assert.equal(r.id, "r1");
  assert.equal(r.dish, "볶음밥");
  assert.deepEqual(r.steps.map((x) => x.label), ["밥 볶기", "간 맞추기"]);
  assert.equal(r.cover, 1);
  assert.equal(r.train, true, "every record is used for training (S15P31E109-923)");
  assert.equal(r.mark, false, "the draft's own share mark wins over the default");
  assert.deepEqual(r.info, { ingr: "", serv: "", level: "", note: "", tip: "" });
  assert.ok(p.videos.has("r1"), "the video is kept with the record");
  assert.deepEqual(p.queued, ["r1"], "queued for the team server");
  assert.equal(p.points, POINTS.video);
  assert.equal(p.draft, null);
  assert.equal(homeCard(p.draft, p.records), null, "after: no 단계 이어서 하기 card");
});

test("이미 내 요리에 있는 기록이면 새로 만들지 않고 갱신한다", async () => {
  const old = draftOf({ steps: [step("밥 볶기", 0, 60)], mark: true, info: { ingr: "밥", serv: "1", level: "", note: "", tip: "" } });
  const { p, io } = phone([old]);
  p.draft = draftOf({ steps: [step("밥 볶기", 0, 20, { edited: true }), step("간 맞추기", 20, 60)], dish: "김치볶음밥" });
  const out = await saveDraftToMine(recordFromDraft(p.draft, true), "file:///v.mp4", p.records, io);
  assert.equal(out.kind, "updated");
  assert.equal(p.records.length, 1, "no second record");
  assert.equal(p.records[0].steps.length, 2);
  assert.equal(p.records[0].dish, "김치볶음밥");
  assert.equal(p.records[0].info?.ingr, "밥", "the card info written before stays");
  assert.equal(p.points, 0, "no points twice");
  assert.deepEqual(p.queued, ["r1"]);
  assert.equal(p.draft, null);
});

test("저장하지 못하면 초안은 남고 영상도 남기지 않는다", async () => {
  for (const fail of [{ failVideo: true }, { failRecord: true }]) {
    const { p, io } = phone([], fail);
    p.draft = draftOf();
    const out = await saveDraftToMine(recordFromDraft(p.draft, true), "file:///v.mp4", p.records, io);
    assert.equal(out.kind, "failed");
    assert.equal(p.records.length, 0);
    assert.ok(p.draft, "the draft stays, so 마치기 can be pressed again");
    assert.equal(p.videos.size, 0);
    assert.deepEqual(p.queued, []);
  }
  const { p, io } = phone();
  assert.deepEqual(await saveDraftToMine(draftOf(), null, p.records, io), { kind: "failed", reason: "no-video" });
});

test("공유 표시가 없는 초안은 기본값을 따르고, 견본은 학습에 쓰지 않는다", () => {
  const d = draftOf();
  delete (d as Partial<Rec>).mark;
  assert.equal(recordFromDraft(d, true).mark, true);
  assert.equal(recordFromDraft(draftOf({ sample: true }), true).train, false);
});
