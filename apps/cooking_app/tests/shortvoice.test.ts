import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DEFAULT_PREF, DEFAULT_VOICE, parsePref, SHORT_NOTE_FORMAT, shortNote, VOICE_BOOK, VOICES, voiceField, voiceFor, voiceNotice, voicesOf, withOn, withPick } from "../src/lib/shortvoice";
import { PERSONA, TONES as DESIGNS, type Persona } from "../src/lib/stylecore";
import { INSTA_AGAIN, INSTA_ENDED, instaNotice, instaRowLine, instaTarget, isYoutubeQuota, YOUTUBE_QUOTA_TEXT } from "../src/lib/publishnotice";

// the six speech styles the voices are keyed by (S15P31E109-747: the 8 short designs inherit one of them, stylecore PERSONA)
const TONES: Persona[] = ["speed", "vlog", "diet", "meme", "info", "story"];

test("every style has 4 to 6 voices, women and men mixed, each with an easy name", () => {
  for (const tone of TONES) {
    const list = VOICES[tone];
    assert.ok(list.length >= 4 && list.length <= 6, `${tone}: ${list.length} voices`);
    assert.equal(new Set(list).size, list.length, `${tone}: no repeats`);
    const genders = new Set(list.map((id) => VOICE_BOOK[id]?.gender));
    assert.ok(genders.has("여") && genders.has("남"), `${tone}: women and men`);
    for (const id of list) {
      const o = VOICE_BOOK[id];
      assert.ok(o, `${id} is described`);
      assert.equal(o.id, id);
      assert.ok(o.name.length >= 3 && o.name.length <= 8, `${id} has a short name: ${o.name}`);
      assert.ok(o.hint.length > 0);
    }
  }
  const names = Object.values(VOICE_BOOK).map((o) => o.name);
  assert.equal(new Set(names).size, names.length, "no two voices share a name");
  for (const n of ["밝은 언니", "장난꾸러기", "차분한 친구"]) assert.ok(names.includes(n), n);
});

test("the ten listening samples are all on their own style's list, and no voice is offered for nothing", () => {
  // samples of 2026-11-10: A 예능 Achernar·Aoede, B 브이로그 Achird·Autonoe, C 레시피 Algenib·Callirrhoe, D 밈 Algieba·Charon, E 깔끔 Alnilam·Despina
  const samples: [Persona, string[]][] = [["speed", ["Achernar", "Aoede"]], ["vlog", ["Achird", "Autonoe"]], ["info", ["Algenib", "Callirrhoe"]], ["meme", ["Algieba", "Charon"]], ["diet", ["Alnilam", "Despina"]]];
  for (const [tone, ids] of samples) for (const id of ids) assert.ok(VOICES[tone].includes(id), `${id} is on the ${tone} list`);
  const used = new Set(TONES.flatMap((t) => VOICES[t]));
  assert.deepEqual([...used].sort(), Object.keys(VOICE_BOOK).sort(), "every described voice is on some list, every listed voice is described");
});

test("a style's default voice is the first on its own list", () => {
  for (const tone of TONES) assert.equal(DEFAULT_VOICE[tone], VOICES[tone][0], tone);
  assert.equal(DEFAULT_VOICE.speed, "Zephyr");
  assert.equal(DEFAULT_VOICE.meme, "Puck");
});

test("the remembered voice is used only while it is on the style's list", () => {
  // 레트로 예능 reads in the voice of the speech style "speed", 폴라로이드 in that of "vlog"
  assert.equal(voiceFor(DEFAULT_PREF, "retro"), "Zephyr");
  const p = withPick(DEFAULT_PREF, "retro", "Puck");
  assert.equal(voiceFor(p, "retro"), "Puck");
  assert.equal(voiceFor(p, "polaroid"), "Achernar", "another style keeps its own pick");
  assert.equal(withPick(p, "retro", "NotAVoice"), p, "a name that is not offered changes nothing");
  assert.equal(withPick(p, "polaroid", "Puck"), p, "a voice from another style's list is refused too");
  assert.equal(voiceFor({ on: true, pick: { speed: "Gone" } }, "retro"), "Zephyr", "a stale pick falls back to the default");
});

test("S15P31E109-747: every design reads in the voice of the speech style it inherits, and designs that share one share the pick", () => {
  for (const [tone] of DESIGNS) {
    assert.deepEqual(voicesOf(tone), VOICES[PERSONA[tone]], tone);
    assert.equal(voiceFor(DEFAULT_PREF, tone), DEFAULT_VOICE[PERSONA[tone]], tone);
  }
  // 네온 야식 and 폴라로이드 both inherit "vlog": a voice picked on one is the voice of the other (and stays what the person picked before)
  const p = withPick(DEFAULT_PREF, "neon", "Autonoe");
  assert.equal(voiceFor(p, "polaroid"), "Autonoe");
  assert.deepEqual(p.pick, { vlog: "Autonoe" }, "the pick is stored under the speech style, as it always was");
  // an older style name still gets its own voice (saved or passed before the 8 designs)
  assert.equal(voiceFor(DEFAULT_PREF, "diet" as never), "Despina");
  assert.equal(voiceFor(DEFAULT_PREF, "something else" as never), "Zephyr", "an unknown name reads as the default design");
});

test("the server gets the voice name, or nothing when the voice is off", () => {
  assert.equal(voiceField(DEFAULT_PREF, "sticker"), "Puck");
  assert.equal(voiceField(withOn(DEFAULT_PREF, false), "sticker"), "");
  assert.equal(voiceField(withPick(withOn(DEFAULT_PREF, false), "sticker", "Fenrir"), "sticker"), "");
  assert.equal(voiceField(withOn(withPick(DEFAULT_PREF, "sticker", "Fenrir"), true), "sticker"), "Fenrir");
  assert.equal(DEFAULT_PREF.on, true, "the voice is on by default");
});

test("a saved choice is read back, and anything unreadable means the defaults", () => {
  const saved = JSON.stringify(withPick(withOn(DEFAULT_PREF, false), "magazine", "Sulafat"));
  const back = parsePref(saved);
  assert.equal(back.on, false);
  assert.equal(voiceFor(back, "magazine"), "Sulafat");
  // a pick saved by an earlier build (under the old style name) is still there under the same name
  assert.equal(voiceFor(parsePref(JSON.stringify({ on: true, pick: { story: "Sulafat", speed: "Fenrir" } })), "magazine"), "Sulafat");
  assert.equal(voiceFor(parsePref(JSON.stringify({ on: true, pick: { speed: "Fenrir" } })), "wide"), "Fenrir", "와이드 스트레치 inherits speed");
  assert.deepEqual(parsePref(null), { on: true, pick: {} });
  assert.deepEqual(parsePref("not json"), { on: true, pick: {} });
  assert.deepEqual(parsePref(JSON.stringify({ on: "yes", pick: { speed: 5, vlog: "Nope", meme: "Fenrir" } })), { on: true, pick: { meme: "Fenrir" } });
  assert.deepEqual(DEFAULT_PREF, { on: true, pick: {} }, "reading never changes the shared default");
});

test("the person is told when the voice they asked for did not come", () => {
  assert.equal(voiceNotice(false, "off", false), null, "never asked");
  assert.equal(voiceNotice(true, "ok", true), null);
  assert.equal(voiceNotice(true, "partial", true), "목소리가 일부 단계에서만 들어갔어요");
  assert.equal(voiceNotice(true, "limit", false), "오늘 목소리 사용량을 다 써서 소리 없이 만들었어요");
  assert.equal(voiceNotice(true, "error", false), "목소리를 만들지 못해 소리 없이 만들었어요", "769: the words the server sends too");
  assert.equal(voiceNotice(true, "off", false), "아직 목소리를 쓸 수 없어서 소리 없이 만들었어요");
  assert.equal(voiceNotice(true, undefined, undefined), null, "an older server says nothing");
});

test("769 a short without its voice says why: the server's words first, the same words for an older server", () => {
  const SERVER = "목소리를 만들지 못해 소리 없이 만들었어요";
  // the person asked for a voice and none came out (status "error"): the server's notice, else the app's own identical words
  assert.equal(voiceNotice(true, "error", false, "", "Zephyr", SERVER), SERVER);
  assert.equal(voiceNotice(true, "error", false, "", "Zephyr"), SERVER);
  assert.equal(voiceNotice(true, "error", false, "", "Zephyr", ""), SERVER, "an empty notice from the server is no notice");
  // some steps only
  assert.equal(voiceNotice(true, "partial", true, "Zephyr", "Zephyr", "목소리가 일부 단계에서만 들어갔어요"), "목소리가 일부 단계에서만 들어갔어요");
  assert.equal(voiceNotice(true, "partial", true, "Zephyr", "Zephyr"), "목소리가 일부 단계에서만 들어갔어요");
  // the daily cap and "not available" keep their words
  assert.equal(voiceNotice(true, "limit", false, "", "Zephyr"), "오늘 목소리 사용량을 다 써서 소리 없이 만들었어요");
  assert.equal(voiceNotice(true, "off", false, "", "Zephyr"), "아직 목소리를 쓸 수 없어서 소리 없이 만들었어요");
  // nothing to say when the voice was not asked for or came out whole
  assert.equal(voiceNotice(false, "off", false, "", ""), null);
  assert.equal(voiceNotice(true, "ok", true, "Zephyr", "Zephyr", ""), null);
  // my own voice that fell back to the style's voice keeps its own message
  assert.equal(voiceNotice(true, "ok", true, "Zephyr", "mine"), "내 목소리 작업기가 꺼져 있어 기본 목소리로 만들었어요");
});

test("769 Instagram: when the link ends in 7 days or has ended, the settings line says so; otherwise nothing", () => {
  const base = { available: true, connected: true, account: "@cook" };
  assert.deepEqual(instaNotice({ ...base, days_left: 50, reconnect_soon: false }), { kind: "none", text: "" });
  assert.deepEqual(instaNotice({ ...base, days_left: 7, reconnect_soon: true }), { kind: "soon", text: "인스타그램 연결이 7일 뒤 끝나요" });
  assert.deepEqual(instaNotice({ ...base, days_left: 3, reconnect_soon: true }), { kind: "soon", text: "인스타그램 연결이 3일 뒤 끝나요" });
  assert.deepEqual(instaNotice({ ...base, days_left: 0, reconnect_soon: true }), { kind: "soon", text: "인스타그램 연결이 오늘 끝나요" });
  assert.equal(INSTA_AGAIN, "다시 연결");
  // ended: from the first second (the server says expired), and the person is asked to connect again
  assert.deepEqual(instaNotice({ available: true, connected: false, account: "@cook", days_left: 0, expired: true }), { kind: "expired", text: INSTA_ENDED });
  assert.equal(INSTA_ENDED, "인스타그램 연결이 끝났어요");
  // never linked: nothing to say (the screen offers "연결")
  assert.deepEqual(instaNotice({ available: true, connected: false, account: "", days_left: 0, expired: false }), { kind: "none", text: "" });
  assert.deepEqual(instaNotice(null), { kind: "none", text: "" });
  assert.deepEqual(instaNotice(undefined), { kind: "none", text: "" });
});

test("769 Instagram: an older server (no reconnect_soon, no expired) still gets the 7-day line from days_left", () => {
  assert.deepEqual(instaNotice({ available: true, connected: true, account: "@cook", days_left: 6 }), { kind: "soon", text: "인스타그램 연결이 6일 뒤 끝나요" });
  assert.deepEqual(instaNotice({ available: true, connected: true, account: "@cook", days_left: 30 }), { kind: "none", text: "" });
  assert.deepEqual(instaNotice({ available: true, connected: false, account: "", days_left: 0 }), { kind: "none", text: "" }, "no way to tell ended from never linked: no claim");
});

// S15P31E109-959: a link whose account name is empty (the server sends account "" when the link row has no @name) read "연결됨 · " in 설정
test("959 Instagram settings line: the account name is shown when there is one, and no dangling dot when there is none", () => {
  const live = { available: true, connected: true, days_left: 50, reconnect_soon: false };
  const line = (st: Parameters<typeof instaRowLine>[0]) => instaRowLine(st, instaNotice(st));
  assert.equal(line({ ...live, account: "@cooking._.table" }), "연결됨 · @cooking._.table · 릴스를 바로 올려요");
  assert.equal(line({ ...live, account: "" }), "연결됨 · 릴스를 바로 올려요");
  assert.equal(line({ ...live, account: "   " }), "연결됨 · 릴스를 바로 올려요", "a blank name counts as no name");
  assert.equal(line({ available: true, connected: true }), "연결됨 · 릴스를 바로 올려요", "an older server may leave the field out");
  // ending within 7 days: the "다시 연결" line carries the notice, so the first line stays short (as before)
  assert.equal(line({ ...live, account: "@cook", days_left: 3, reconnect_soon: true }), "연결됨 · @cook");
  assert.equal(line({ ...live, account: "", days_left: 3, reconnect_soon: true }), "연결됨");
  // ended: the name first when there is one, then what happened
  assert.equal(line({ available: true, connected: false, account: "@cook", days_left: 0, expired: true }), "@cook · 인스타그램 연결이 끝났어요");
  assert.equal(line({ available: true, connected: false, account: "", days_left: 0, expired: true }), "인스타그램 연결이 끝났어요");
  // never linked
  assert.equal(line({ available: true, connected: false, account: "", days_left: 0 }), "릴스를 바로 올려요");
  for (const st of [{ ...live, account: "" }, { ...live, account: "  " }, { available: true, connected: false, account: "", days_left: 0, expired: true }]) {
    assert.doesNotMatch(line(st), /·\s*$|^\s*·/, "no line starts or ends with a dot");
  }
});

test("959 Instagram share card and questions: an empty account name is called 내 인스타그램, never left blank before 에", () => {
  assert.equal(instaTarget({ connected: true, account: "@yori.king_jori.king" }), "@yori.king_jori.king");
  assert.equal(instaTarget({ connected: true, account: "" }), "내 인스타그램");
  assert.equal(instaTarget({ connected: true, account: " \n" }), "내 인스타그램");
  assert.equal(instaTarget({ connected: true }), "내 인스타그램");
  assert.equal(instaTarget(null), "내 인스타그램");
  assert.equal(`${instaTarget({ connected: true, account: "" })}에 올라가요.`, "내 인스타그램에 올라가요.");
});

test("769 YouTube: only the server's youtube_quota code is the daily quota", () => {
  assert.equal(YOUTUBE_QUOTA_TEXT, "오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요.");
  assert.equal(isYoutubeQuota(Object.assign(new Error("앱 서비스 오류(429)"), { status: 429, code: "youtube_quota" })), true);
  assert.equal(isYoutubeQuota(Object.assign(new Error("앱 서비스 오류(429)"), { status: 429 })), false, "a 429 without the code is not the quota");
  assert.equal(isYoutubeQuota(Object.assign(new Error("x"), { status: 502, code: "Bad Gateway" })), false);
  assert.equal(isYoutubeQuota(null), false);
  assert.equal(isYoutubeQuota(undefined), false);
  assert.equal(isYoutubeQuota("youtube_quota"), false);
});

// S15P31E109-967: the share screen's 숏폼 line said "웹에서는 원본 소리를 담아요. 원본에 소리가 없으면 무음으로 저장돼요." on the phone as well, where the short (made by the
// server from the step scenes) has no sound of the film: only the 목소리 넣기 voice
test("967 short note: the web keeps its sentence about the film's sound; the phone says its sound is only the voice", () => {
  assert.equal(SHORT_NOTE_FORMAT, "릴스·쇼츠에 맞는 9:16 영상이에요.");
  assert.equal(shortNote(true), "릴스·쇼츠에 맞는 9:16 영상이에요. 웹에서는 원본 소리를 담아요. 원본에 소리가 없으면 무음으로 저장돼요.", "the web text is as it was");
  const phone = shortNote(false);
  assert.ok(phone.startsWith(SHORT_NOTE_FORMAT), "both start with the same format line");
  assert.equal(phone, "릴스·쇼츠에 맞는 9:16 영상이에요. 휴대폰에서는 찍은 영상의 소리를 담지 않아요. 소리는 아래 '목소리 넣기'를 켜면 들어가요.");
  assert.doesNotMatch(phone, /웹에서는|원본 소리를 담아요|무음으로 저장/, "nothing of the web's promise is left on the phone");
  assert.match(phone, /목소리 넣기/, "it points at the toggle that gives the short its sound");
  // the toggle it points at is on the screen under the note, with that name
  const src = readFileSync(join(__dirname, "..", "src", "app", "share", "[kind].tsx"), "utf8");
  assert.ok(src.includes('accessibilityLabel="목소리 넣기"') && src.includes('<SettingRow label="목소리 넣기"'), "the voice toggle is named 목소리 넣기");
  assert.ok(src.includes('video: shortNote(Platform.OS === "web")'), "the screen picks the sentence by platform");
  assert.doesNotMatch(src, /웹에서는 원본 소리를 담아요/, "the web sentence lives in shortvoice.ts only");
});

// 0.4.17 (장효준 11-22 최종 미리보기 (c)): 휴대폰 숏폼 탭 맨 위 설명이 '목소리 넣기' 줄 설명으로 옮겨 간다
test("0.4.17 (c): 휴대폰에서는 소리 설명이 탭 밑이 아니라 목소리 넣기 줄에 있다", async () => {
  const { VOICE_ROW_HINT } = await import("../src/lib/shortvoice");
  assert.match(VOICE_ROW_HINT, /찍은 영상의 소리가 들어가지 않아요/);
  assert.match(VOICE_ROW_HINT, /자막과 같은 말을 읽어 줘요/);
  const src = readFileSync(join(__dirname, "..", "src", "app", "share", "[kind].tsx"), "utf8");
  assert.ok(src.includes('<SettingRow label="목소리 넣기" hint={VOICE_ROW_HINT}'), "줄 설명이 옮겨 온 문장");
  assert.ok(src.includes('kind !== "blog" && (kind !== "video" || Platform.OS === "web")'), "휴대폰 숏폼 탭에는 탭 밑 설명이 없다");
});
