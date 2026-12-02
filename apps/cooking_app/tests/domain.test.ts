// Pure logic checks (no device, no network): step split, editing rules, streak, Korean sentences, post drafts, upload limits.
import assert from "node:assert/strict";
import { test } from "node:test";
import { claimsVideo } from "../src/lib/videoname";
import { blog, cafe, did, shortWords, editStep, moveBoundary, exampleSteps, fillThumbs, needsThumb, stepSpan, dayLabel, markedDays, matchRecord, fixes, localDay, sentence, shareBlock, sns, streak } from "../src/lib/domain";
import { byteLimit, problems } from "../src/lib/limits";
import { PERSONA, TONES, type Tone } from "../src/lib/stylecore";
import type { Rec } from "../src/lib/types";

const rec = (over: Partial<Rec> = {}): Rec => ({
  id: "r1", dish: "김치볶음밥", date: "2026-10-27", duration: 300, train: true, mark: true, mime: "video/mp4",
  steps: [{ label: "팬 달구기", start: 0, end: 30 }, { label: "김치 넣고 볶기", start: 30, end: 200 }, { label: "그릇에 담기", start: 200, end: 300 }],
  info: { ingr: "김치 1컵, 밥 1공기", serv: "1", level: "쉬움", note: "", tip: "" }, ...over,
});

test("example split covers the whole video without gaps", () => {
  for (const d of [20, 90, 250, 900]) {
    const st = exampleSteps(d);
    assert.equal(st[0].start, 0);
    assert.equal(st.at(-1)!.end, d);
    st.slice(1).forEach((x, i) => assert.equal(x.start, st[i].end));
  }
});

test("moving a boundary keeps neighbours joined and marks both edited", () => {
  const st = editStep(rec().steps, "later", 1);
  assert.equal(st[1].start, 31);
  assert.equal(st[0].end, 31);
  assert.ok(st[0].edited && st[1].edited);
  assert.equal(fixes({ steps: st }), 2);
});

test("edits that would break the timeline are refused", () => {
  const steps = rec().steps;
  assert.equal(editStep(steps, "earlier", 0), steps); // nothing before the first step
  assert.equal(editStep(steps, "merge", 2), steps); // nothing after the last step
  assert.equal(editStep([{ label: "a", start: 0, end: 1 }], "split", 0).length, 1);
});

test("split and merge are inverse in length", () => {
  const s1 = editStep(rec().steps, "split", 1);
  assert.equal(s1.length, 4);
  assert.equal(s1[2].label, "김치 넣고 볶기");
  assert.equal(editStep(s1, "merge", 1).length, 3);
});

test("dragging a boundary snaps to 0.5 s and keeps 1 s on both sides", () => {
  const steps = rec().steps; // 0-30, 30-200, 200-300
  const a = moveBoundary(steps, 1, 41.3);
  assert.equal(a[0].end, 41.5);
  assert.equal(a[1].start, 41.5);
  assert.ok(a[0].edited && a[1].edited && !a[2].edited);
  assert.equal(moveBoundary(steps, 1, -50)[1].start, 1);
  assert.equal(moveBoundary(steps, 1, 999)[1].start, 199);
  assert.equal(moveBoundary(steps, 0, 10), steps);
  assert.equal(moveBoundary(steps, 1, 30.1), steps);
});

test("record dates use the phone's own day, not the UTC day", () => {
  // 8 a.m. on 3 November where the phone is; in Korea that is still 2 November in UTC
  assert.equal(localDay(new Date(2026, 10, 3, 8, 0)), "2026-11-03");
  assert.equal(localDay(new Date(2026, 10, 3, 23, 59)), "2026-11-03");
  assert.equal(streak([{ date: "2026-11-03" }, { date: "2026-11-02" }] as never, new Date(2026, 10, 3, 8, 0)), 2);
});

test("record days read as people say them", () => {
  const now = new Date(2026, 10, 3, 9, 0);
  assert.equal(dayLabel("2026-11-03", now), "오늘");
  assert.equal(dayLabel("2026-11-02", now), "어제");
  assert.equal(dayLabel("2026-10-05", now), "10월 5일");
  assert.equal(dayLabel("2025-12-31", now), "2025년 12월 31일");
});

test("a picked file must at least say it is a video", () => {
  assert.equal(claimsVideo("요리.mp4", ""), true);
  assert.equal(claimsVideo("clip.MOV", null), true);
  assert.equal(claimsVideo("blob", "video/webm"), true);
  assert.equal(claimsVideo("data.json", "application/json"), false);
  assert.equal(claimsVideo("사진.jpg", "image/jpeg"), false);
  assert.equal(claimsVideo(undefined, undefined), false);
});

test("streak counts back from today", () => {
  const today = new Date("2026-10-27T12:00:00Z");
  const r = (date: string) => rec({ date });
  assert.equal(streak([r("2026-10-27"), r("2026-10-26"), r("2026-10-24")], today), 2);
  assert.equal(streak([r("2026-10-25")], today), 0);
});

// S15P31E109-966: 18·19·20일에 기록해 "3일 연속"이던 사람이 20일 기록을 지우자 "연속 0일"이 됐다. 오늘 기록이 아직 없으면 어제까지 이어진 연속이 그대로 센다.
test("966 streak: with no record yet today the run that ended yesterday still counts; a whole day without one ends it", () => {
  const today = new Date(2026, 10, 20, 9, 0);   // 20 November, local time
  const r = (date: string) => rec({ date });
  const three = [r("2026-11-18"), r("2026-11-19"), r("2026-11-20")];
  assert.equal(streak(three, today), 3, "3 days in a row up to today");
  assert.equal(streak(three.slice(0, 2), today), 2, "the 20th's record deleted: still 2 up to yesterday, not 0");
  assert.equal(streak([r("2026-11-19")], today), 1, "only yesterday's");
  assert.equal(streak([r("2026-11-17"), r("2026-11-19")], today), 1, "a gap before yesterday ends the run there");
  assert.equal(streak([r("2026-11-18")], today), 0, "the day before yesterday is a whole day without a record: the run has ended");
  assert.equal(streak([], today), 0);
  // today's record counts the same way whether or not yesterday has one
  assert.equal(streak([r("2026-11-20")], today), 1);
  assert.equal(streak([r("2026-11-20"), r("2026-11-18")], today), 1, "yesterday missing: today alone");
  // several records on one day are one day; dates later than today (a phone clock set back) do not extend it
  assert.equal(streak([r("2026-11-19"), r("2026-11-19"), r("2026-11-18"), r("2026-11-21")], today), 2);
  // across a month and a year boundary
  assert.equal(streak([r("2026-10-31"), r("2026-11-01")], new Date(2026, 10, 2, 7, 0)), 2);
  assert.equal(streak([r("2026-12-31"), r("2027-01-01")], new Date(2027, 0, 2, 7, 0)), 2);
});


test("Korean step sentences use the right particle", () => {
  assert.equal(sentence("고기 넣기"), "고기를 넣어 줍니다.");
  assert.equal(sentence("양파 넣고 볶기"), "양파 넣고 볶아 줍니다.");
  assert.equal(sentence("밥 볶기"), "밥을 볶아 줍니다.");
  assert.equal(sentence("볶기·섞기"), "볶고 섞어 줍니다.");
  assert.equal(sentence("그릇에 담기"), "그릇에 담아 줍니다.");
  assert.equal(sentence("재료 손질·넣기"), "재료 손질·넣어 줍니다.");
  assert.equal(sentence("고기 재우기"), "고기를 재워 둡니다.");
});

test("post drafts carry dish, steps and hashtags", () => {
  const b = blog(rec());   // the default style is 레트로 예능
  assert.match(b.text, /^김치볶음밥 .*3단계/);
  assert.match(b.doc.title, /\(1인분\)$/);
  assert.equal(b.doc.steps.length, 3);
  assert.match(b.doc.tags, /#김치볶음밥 #김치볶음밥레시피 #김치/);
  assert.match(sns(rec()).text, /STEP 01 ▶ 팬 달구기/);
  assert.deepEqual(cafe(rec()).picks, [0, 1, 2]);
  assert.doesNotMatch(blog(rec({ mark: false })).text, /쿠킹테이블/);
});

test("each style words the framing, the step headings and the step endings its own way; the person's own note and the steps' names never change", () => {
  const noted = rec({ info: { ingr: "", serv: "1", level: "쉬움", note: "야식으로 최고", tip: "" } });
  for (const [t] of TONES) {
    assert.match(blog(noted, t).text, /야식으로 최고/, t);
    assert.match(cafe(noted, t).text, /야식으로 최고/, t);
    assert.ok(sns(noted, t).text.startsWith("야식으로 최고"), t);
    for (const st of rec().steps) assert.ok(blog(rec(), t).text.includes(st.label), `${t} blog: ${st.label}`);
  }
  // S15P31E109-747: the step number takes the style's own form
  assert.match(blog(rec(), "timeline").text, /\[0:30\] 2단계 · 김치 넣고 볶기/);
  assert.match(blog(rec(), "counter").text, /2\/3 · 김치 넣고 볶기/);
  assert.match(blog(rec(), "magazine").text, /No\.02 — 김치 넣고 볶기/);
  assert.match(blog(rec(), "retro").text, /STEP 02 ▶ 김치 넣고 볶기/);
  assert.match(sns(rec(), "counter").text, /1단계부터 하나씩/);
  assert.match(cafe(rec(), "sticker").text, /스티커/);
});

test("the cafe post reads like a person wrote it: the steps in my own words with their photos above them", () => {
  assert.equal(did("재료 손질·넣기"), "재료 손질하고 넣었어요.");
  assert.equal(did("볶기·섞기"), "볶고 섞었어요.");
  assert.equal(did("고기 재우기"), "고기를 재워 뒀어요.");
  const c = cafe(rec());
  assert.doesNotMatch(c.title, /\[후기\]/);
  assert.doesNotMatch(c.body, /^\d\) /m);
  assert.match(c.body, /^(자 먼저|일단) /m);   // S15P31E109-862: the first step starts in the style's own words (the retro style has two ways to begin)
  assert.deepEqual(c.blocks.filter((b) => b.photo != null).map((b) => b.photo), c.picks);
  assert.equal(cafe(rec()).title, c.title);   // the same record always gets the same title
  // the polaroid review is a diary in the past tense
  assert.match(cafe(rec(), "polaroid").body, /김치 넣고 (.*쯤 )?볶았어요\./);   // -862: how long it took may sit before the verb ("김치 넣고 2분 50초쯤 볶았어요")
});

test("eight designs: blog titles lead with the dish once, no style reads like a translation, and the short's own words still follow the speech style", () => {
  const styles = TONES.map(([t]) => t);
  const speech = new Set(styles.map((t) => PERSONA[t])).size;   // retro·wide speed, magazine story, neon·polaroid vlog, counter·timeline info, sticker meme
  assert.equal(speech, 5);
  for (const t of styles) {
    const title = blog(rec(), t).doc.title;
    assert.ok(title.startsWith("김치볶음밥"), title);
    assert.equal(title.split("김치볶음밥").length - 1, 1, title);   // the keyword only once (네이버 스마트블록)
  }
  // the short's opening and ending lines are what the server draws and the voice reads: they stay with the speech style (the voice is unchanged)
  assert.equal(new Set(styles.map((t) => shortWords(rec(), t).hook)).size, speech);
  assert.equal(new Set(styles.map((t) => shortWords(rec(), t).cta)).size, speech);
  assert.equal(shortWords(rec(), "retro").cta, shortWords(rec(), "wide").cta);
  // no 번역투 or stock phrases in any style
  for (const t of styles) assert.doesNotMatch(blog(rec(), t).text + cafe(rec(), t).text, /에 있어서|을 통해|에 의해|이러한 맥락|결론적으로/);
});

test("a style name saved before the eight designs still words the post as the design that feels the same", () => {
  for (const old of ["speed", "vlog", "diet", "meme", "info", "story", "warm", "clean", "fun", "never heard of it"]) {
    const doc = blog(rec(), old as Tone).doc;
    assert.ok(doc.title.startsWith("김치볶음밥"), old);
  }
  assert.equal(blog(rec(), "diet" as Tone).doc.title, blog(rec(), "counter").doc.title);
  assert.equal(blog(rec(), "meme" as Tone).doc.title, blog(rec(), "sticker").doc.title);
  assert.equal(blog(rec(), "warm" as Tone).doc.title, blog(rec(), "polaroid").doc.title);
  assert.equal(blog(rec(), "never heard of it" as Tone).doc.title, blog(rec(), "retro").doc.title, "an unknown name reads as the default design");
});

test("upload pre-check follows the resumable upload spec (4 GiB, 60 min, MP4·MOV·3GP·M4V)", () => {
  assert.deepEqual(problems({ mime: "video/mp4", bytes: 1e6, duration: 30 }), []);
  assert.equal(problems({ mime: "video/webm", bytes: 1e6, duration: 30 }).length, 1);
  assert.deepEqual(problems({ mime: "video/mp4", bytes: 5e7, duration: 1200 }), []); // 20 min, 50 MB: fine under the new spec
  assert.equal(problems({ mime: "video/mp4", bytes: 5e9, duration: 1200 }).length, 1); // over 4 GiB (S15P31E109-782)
  assert.equal(byteLimit({ local_media: { max_input_bytes: 1000, max_artifact_bytes: 5 } }), 1000);
});

test("matchRecord: part of the name, spaces, ingredients and steps", () => {
  const r = { dish: "김치 볶음밥", info: { ingr: "김치 1컵, 스팸", note: "" }, steps: [{ label: "밥 넣고 볶기" }] };
  assert.equal(matchRecord(r, "김치"), true);
  assert.equal(matchRecord(r, "김치볶음밥"), true);
  assert.equal(matchRecord(r, "스팸"), true);
  assert.equal(matchRecord(r, "넣고 볶기"), true);
  assert.equal(matchRecord(r, "된장"), false);
  assert.equal(matchRecord({ dish: "김치국" }, "  김치 "), true);
  assert.equal(matchRecord({ dish: "라면" }, ""), true);
});

// -486 (진미리, 삼성폰): a step made by 나누기 kept an empty photo until another button redrew the list
test("edits that change a step's stretch clear its photo so it is taken again", () => {
  const steps = rec().steps.map((x, i) => ({ ...x, thumb: `t${i}` }));
  const split = editStep(steps, "split", 1);
  assert.deepEqual(split.map((x) => x.thumb), ["t0", undefined, undefined, "t2"]);
  const later = editStep(steps, "later", 1);
  assert.deepEqual(later.map((x) => x.thumb), [undefined, undefined, "t2"]);
  const moved = moveBoundary(steps, 2, 150);
  assert.deepEqual(moved.map((x) => x.thumb), ["t0", undefined, undefined]);
  // merging keeps the first step's photo (its stretch only grew)
  assert.deepEqual(editStep(steps, "merge", 0).map((x) => x.thumb), ["t0", "t2"]);
});

test("new photos go only to steps that still cover the same stretch", () => {
  const steps = editStep(rec().steps.map((x, i) => ({ ...x, thumb: `t${i}` })), "split", 1);
  const tried = new Set<string>();
  const miss = needsThumb(steps, tried);
  assert.equal(miss.length, 2);
  // the user moved a boundary while the photos were being taken: the stale one is dropped, the other lands
  const moved = moveBoundary(steps, 2, 100);
  const shots = new Map(miss.map((x, k) => [stepSpan(x), `new${k}`] as const));
  const filled = fillThumbs(moved, shots);
  assert.equal(filled[1].thumb, undefined);
  assert.equal(filled[2].thumb, undefined);
  // nothing to fill returns the same list (no extra re-render)
  assert.equal(fillThumbs(steps.map((x) => ({ ...x, thumb: "x" })), shots).length, 4);
  miss.forEach((x) => tried.add(stepSpan(x)));
  assert.equal(needsThumb(steps, tried).length, 0);
});

// -510 (phone check): a restaurant video saved as one unnamed step was turned into a blog and a cafe post
test("only a record with real, named steps can be shared", () => {
  const st = (label: string) => ({ label });
  assert.equal(shareBlock({ steps: [] }), "empty");
  assert.equal(shareBlock({ steps: [st("단계 1")] }), "unnamed");
  assert.equal(shareBlock({ steps: [st("팬 달구기")] }), "unnamed");
  assert.equal(shareBlock({ steps: [st("팬 달구기"), st("단계2")] }), "unnamed");
  assert.equal(shareBlock({ steps: exampleSteps(200) }), "example");   // the old made-up split, even if "confirmed"
  assert.equal(shareBlock({ steps: [st("팬 달구기"), st("볶기·섞기")] }), null);
  assert.equal(shareBlock({ steps: [st("팬 달구기"), st("계란 풀기")] }), null);
  assert.equal(shareBlock({ sample: true, steps: [] }), null);
});

// 이전 QA의 입력 없는 두 단계 기록을 모든 문체에 적용한다.
test("입력 없는 사실과 촬영 시간을 조리 경험으로 만들지 않는다", () => {
  const r = rec({ info: undefined });
  for (const [tone] of TONES) {
    const text = blog(r, tone).text + cafe(r, tone).text + sns(r, tone).text + shortWords(r, tone).hook;
    assert.doesNotMatch(text, /냉장고|팬 하나|퇴근|2인분|난이도|분 컷|분이면|조리 시간은|불 켜고 다 될/);
    assert.match(text, /촬영.*영상|촬영한 영상/);
  }
});

test("이전 자동 인분·난이도는 재선택한 뒤에만 공유한다", () => {
 const info = { ingr: "", serv: "2", level: "쉬움", note: "", tip: "" };
 assert.doesNotMatch(sns(rec({ info })).text, /2인분|난이도/);
 assert.match(sns(rec({ info: { ...info, servConfirmed: true, levelConfirmed: true } })).text, /2인분/);
 assert.match(sns(rec({ info: { ...info, servConfirmed: true, levelConfirmed: true } })).text, /난이도 쉬움/);
});


test("구간 삭제와 이동은 영상 범위와 다른 구간을 보존한다", async () => {
  const { deleteSegment, moveSegment } = await import("../src/lib/domain");
  const steps = [{ label: "가", start: 0, end: 5 }, { label: "나", start: 5, end: 10 }, { label: "다", start: 10, end: 15 }];
  const deleted = deleteSegment(steps, 1);
  // S15P31E109-905: the deleted step's time goes to the step before it, so no stretch is left with no step (this used to be [[0, 5], [10, 15]]: a hole at 5–10)
  assert.deepEqual(deleted.map(x => [x.label, x.start, x.end]), [["가", 0, 10], ["다", 10, 15]]);
  // S15P31E109-883: the last step cannot move earlier (its end stays at the end of the video): that would leave the end with no step
  assert.equal(moveSegment(deleted, 1, 7, 15), deleted);
  assert.equal(deleteSegment([steps[0]], 0).length, 1);
});


test("빈 구간의 양쪽 끝은 서로 겹치지 않게 따로 조정한다", async () => {
  const { moveEdge, moveBoundary } = await import("../src/lib/domain");
  const steps = [{ label: "가", start: 0, end: 5 }, { label: "나", start: 10, end: 15 }];
  assert.deepEqual(moveEdge(steps, 1, "start", 7, 15).map(x => [x.start, x.end]), [[0, 5], [7, 15]]);
  assert.deepEqual(moveEdge(steps, 0, "end", 12, 15).map(x => [x.start, x.end]), [[0, 10], [10, 15]]);
  assert.equal(moveBoundary(steps, 1, 8), steps);
});


test("빈틈 없이 붙은 구간을 옮기면 길이를 지키고 양옆 경계만 조정한다", async () => {
  const { moveSegment } = await import("../src/lib/domain");
  const steps = [{ label: "가", start: 0, end: 5 }, { label: "나", start: 5, end: 10 }, { label: "다", start: 10, end: 15 }];
  const moved = moveSegment(steps, 1, 7, 15);
  assert.deepEqual(moved.map(x => [x.label, x.start, x.end]), [["가", 0, 7], ["나", 7, 12], ["다", 12, 15]]);
});

// S15P31E109-886: 둘러보기 글자 수 제한·더보기
test("긴 글은 정한 글자 수까지만 보이고 …으로 줄며, 짧은 글은 그대로다", async () => {
  const { clampText } = await import("../src/lib/clamptext");
  assert.deepEqual(clampText("김치볶음밥", 22), { text: "김치볶음밥", clipped: false, full: "김치볶음밥", total: 5 });
  const exact = "가".repeat(22), over = "가".repeat(23);
  assert.equal(clampText(exact, 22).clipped, false, "exactly the limit still shows whole");
  const c = clampText(over, 22);
  assert.equal(c.clipped, true);
  assert.equal(c.text, `${"가".repeat(22)}…`);
  assert.equal(c.full, over, "더보기 opens the whole text");
  assert.equal(c.total, 23);
});

test("글자 수는 눈에 보이는 글자로 센다: 이모지를 반으로 자르지 않고 풀어 쓴 자모도 한 글자다", async () => {
  const { clampText } = await import("../src/lib/clamptext");
  const pan = "\u{1F373}";   // an emoji: two UTF-16 units, one character
  assert.equal(clampText(pan.repeat(5), 3).text, `${pan.repeat(3)}…`);
  const nfd = "김치볶음밥".normalize("NFD");
  assert.ok(nfd.length > 5);
  assert.equal(clampText(nfd, 5).clipped, false, "the same five syllables, written as separate jamo, are five characters");
  assert.equal(clampText(nfd, 3).text, "김치볶…");
});

test("줄이는 자리의 공백과 비어 있는 글을 다룬다", async () => {
  const { clampText } = await import("../src/lib/clamptext");
  assert.equal(clampText("가나 다라마바", 3).text, "가나…", "no space is left before the dots");
  assert.deepEqual(clampText("   ", 5), { text: "", clipped: false, full: "", total: 0 });
  assert.deepEqual(clampText(undefined, 5), { text: "", clipped: false, full: "", total: 0 });
  assert.deepEqual(clampText(null, 5), { text: "", clipped: false, full: "", total: 0 });
  assert.equal(clampText("  앞뒤 공백  ", 10).full, "앞뒤 공백");
  assert.equal(clampText("가나다", 0).text, "가…", "a limit under one shows one character");
  assert.equal(clampText("가나다", Number.NaN).text, "가…");
});

// S15P31E109-965: the 내 요리 calendar marked a day the person did not cook on; now only today and the open day carry the ring
test("965 calendar marks: only today (while the month shown holds it) and the open day are marked", () => {
  const nov20 = new Date(2026, 10, 20, 9, 0);
  assert.deepEqual([...markedDays(2026, 10, nov20, null)], [20], "November 2026, today the 20th");
  assert.equal(markedDays(2026, 10, nov20, null).has(14), false, "the 14th is not marked");
  assert.deepEqual([...markedDays(2026, 9, nov20, null)], [], "another month shown: no 'today' in it");
  assert.deepEqual([...markedDays(2025, 10, nov20, null)], [], "same month of another year");
  assert.deepEqual([...markedDays(2026, 10, nov20, "2026-11-14")].sort((a, b) => a - b), [14, 20], "the open day gets the ring as well");
  assert.deepEqual([...markedDays(2026, 10, nov20, "2026-11-20")], [20], "the open day can be today");
  assert.deepEqual([...markedDays(2026, 9, nov20, "2026-11-14")], [], "the open day is in another month than the one shown");
  assert.deepEqual([...markedDays(2026, 9, nov20, "2026-10-05")], [5], "going back a month with a day open there");
  for (const bad of ["", "garbage", "2026-11", "2026-11-00", "2026-11-99", "2026-xx-14"]) assert.deepEqual([...markedDays(2026, 10, nov20, bad)], [20], `unreadable open day "${bad}" marks nothing`);
  // the first and last day of a month
  assert.deepEqual([...markedDays(2026, 11, new Date(2026, 11, 1, 0, 5), null)], [1]);
  assert.deepEqual([...markedDays(2026, 10, new Date(2026, 10, 30, 23, 55), null)], [30]);
  // the calendar and localDay agree on which day today is
  assert.equal(localDay(nov20), "2026-11-20");
});
