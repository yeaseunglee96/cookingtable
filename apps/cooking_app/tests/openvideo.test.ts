// S15P31E109-895 (11/16 phone test: "열 수 없는 영상을 고르면 아무 안내 없이 홈으로 돌아감"). A phone does not open the picked video before the analyze screen
// (videocheck.checkVideo is the web's), so a video that does not open showed the name form as if all was well, and was found out only after naming the dish and
// pressing 단계 나누기 (about 8 seconds on the file), or, for a person who went home meanwhile, only as a card that said there was a reason. The screens need a
// device, so the wiring is read from the source text, the way tests/largefont.test.ts does.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { homeLine } from "../src/lib/splitJob";
import { cannotBeOpened } from "../src/lib/videoname";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

test("a video that came back with no length cannot be opened, unless it is the sample or a run has started for it", () => {
  const none = { sample: false, running: false };
  assert.equal(cannotBeOpened({ ...none, lengthS: 0 }), true);
  assert.equal(cannotBeOpened({ ...none, lengthS: Number.NaN }), true);
  assert.equal(cannotBeOpened({ ...none, lengthS: -1 }), true);
  // a length from the file, or the picker's when the file would not say: it opens, or the picker has said it is a video
  assert.equal(cannotBeOpened({ ...none, lengthS: 95 }), false);
  assert.equal(cannotBeOpened({ ...none, lengthS: 0.4 }), false);
  // the sample has its own length; a run that has started makes this decision itself (it ends on the same screen)
  assert.equal(cannotBeOpened({ lengthS: 0, sample: true, running: false }), false);
  assert.equal(cannotBeOpened({ lengthS: 0, sample: false, running: true }), false);
});

test("the analyze screen says so as soon as it opens, and keeps its own check on pressing 단계 나누기", () => {
  const analyze = src("app", "analyze.tsx");
  assert.match(analyze, /import \{ cannotBeOpened \} from "\.\.\/lib\/videoname";/);
  assert.match(analyze, /import \{ cannotOpen, checkVideo, unreadable \} from "\.\.\/lib\/videocheck";/);
  // the length is asked for once the video is there, and an answer that came after the screen left or the video changed is dropped
  const effect = analyze.slice(analyze.indexOf("  const [len, setLen] = useState(0);"), analyze.indexOf("  // a cover frame for the video card"));
  assert.match(effect, /let live = true;/);
  assert.match(effect, /Media\.duration\(draftUri, Number\(ms\) > 0 \? Number\(ms\) \/ 1000 : null\)\.then\(\(d\) => \{\n\s*if \(!live\) return;\n\s*setLen\(d\);/);
  assert.match(effect, /if \(cannotBeOpened\(\{ lengthS: d, sample: !!sample, running: splitJobs\.running\(\) \}\)\) setBad\(cannotOpen\);/);
  assert.match(effect, /return \(\) => \{ live = false; \};/);
  // the screen that says so is the one that offers another pick and home
  assert.match(analyze, /if \(bad\) \{[\s\S]*?title="다른 영상 고르기"[\s\S]*?title="홈으로"/);
  // pressing 단계 나누기 on a video of no length ends the same way, with the same words; the web's check of a renamed file keeps its own
  assert.match(analyze, /endWith\(\{ kind: "bad", \.\.\.cannotOpen \}, `\$\{name\} 영상을 열지 못했어요`, "앱을 열어 다른 영상을 골라 주세요"\);/);
  assert.match(analyze, /checkVideo\(draftUri, null, mime\)\.then\(\(r\) => \{ if \(!r\.ok\) setBad\(r\); \}, \(\) => setBad\(unreadable\)\)/);
});

test("a gallery video that does not open has its own words (the same title as the web 보내기 screen); a renamed file keeps the old ones", () => {
  const check = src("lib", "videocheck.ts");
  assert.match(check, /export const cannotOpen: BadVideo = \{ ok: false, title: "이 영상을 열지 못했어요", why: "[^"]*내려받지 못한[^"]*다른 영상을 골라 주세요\." \};/);
  assert.match(src("app", "send.tsx"), /title: "이 영상을 열지 못했어요"/);
  assert.match(check, /export const unreadable: BadVideo = \{ ok: false, title: "이 파일은 영상으로 열리지 않아요"/);
  // the picker of a phone that fails (pick.ts shows what notVideo answers) is a video that did not open; the web, which can be given a JSON, keeps its line
  const notVideo = check.slice(check.indexOf("export function notVideo"), check.indexOf("export const unreadable"));
  assert.match(notVideo, /if \(Platform\.OS !== "web"\) return cannotOpen;\n\s*return \{ ok: false, title: "영상 파일만 올릴 수 있어요"/);
  assert.match(check, /if \(Platform\.OS === "web" && !claimsVideo\(name, mime\)\) return notVideo\(name\);/);
});

test("a video that did not open says why on the home card too, for the person who went home while it was being checked", () => {
  const run = { stage: 0 as const, dish: "라면", mode: "auto" as const, detail: "" };
  const bad = { kind: "bad" as const, title: "이 영상을 열지 못했어요", why: "휴대폰에서 재생되지 않거나, 아직 내려받지 못한 영상일 수 있어요." };
  assert.deepEqual(homeLine({ ...run, end: bad }), { title: "라면 영상을 확인해 주세요", sub: "이 영상을 열지 못했어요 · 눌러서 다른 영상 고르기" });
  assert.equal(homeLine({ ...run, dish: "", end: { ...bad, title: "요리 영상이라기엔 너무 짧아요" } }).sub, "요리 영상이라기엔 너무 짧아요 · 눌러서 다른 영상 고르기");
  assert.equal(homeLine({ ...run, dish: "", end: bad }).title, "오늘의 요리 영상을 확인해 주세요");
  // the other ends keep their lines
  assert.equal(homeLine({ ...run, end: { kind: "not_cooking" } }).sub, "단계를 자동으로 나누지 못한 이유를 알려 드려요");
});
