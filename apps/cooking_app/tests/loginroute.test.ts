// After a login the app goes straight back to where it was (S15P31E109-760, 제품 책임자 결정 11-13): nothing sends a person to the
// recruitment participation page or the consent page by itself. Those pages stay, and 설정 opens them.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { afterLoginTarget } from "../src/lib/nav";

test("afterLoginTarget: back to where the login was opened from, home by default, never outside the app", () => {
  assert.equal(afterLoginTarget(undefined), "/");
  assert.equal(afterLoginTarget(null), "/");
  assert.equal(afterLoginTarget(""), "/");
  assert.equal(afterLoginTarget("/settings"), "/settings");
  assert.equal(afterLoginTarget("/card?id=r1a2b3"), "/card?id=r1a2b3");
  assert.equal(afterLoginTarget("/analyze?ms=40000&mime=video%2Fmp4"), "/analyze?ms=40000&mime=video%2Fmp4");
  assert.equal(afterLoginTarget("//evil.example/x"), "/", "a link to another host is not followed");
  assert.equal(afterLoginTarget("https://evil.example/x"), "/");
  // the participation page is reached only when the person was there and asked for it (the login button on that page passes it as next)
  assert.equal(afterLoginTarget("/participation"), "/participation");
});

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
const walk = (dir: string): string[] => readdirSync(dir).flatMap((f) => { const q = join(dir, f); return statSync(q).isDirectory() ? walk(q) : /\.(tsx?|ts)$/.test(f) ? [q] : []; });

test("the login screen goes to its own destination, not to the participation page", () => {
  const login = src("app", "login.tsx");
  assert.ok(/router\.replace\(to as never\)/.test(login), "finish() goes to `to`");
  assert.ok(!/router\.(replace|push)\([^)]*participation/.test(login), "no route to /participation in login.tsx");
});

test("only 설정 and the participation pages themselves open /participation and /usage-consent (nothing opens them at start or after a login)", () => {
  const root = join(__dirname, "..", "src");
  const opens = walk(root).flatMap((file) => readFileSync(file, "utf8").split("\n").flatMap((line, i) => (
    /(router\.(push|replace|navigate)|<Redirect|href=)[^;]*(["'`]\/(participation|usage-consent))/.test(line) ? [`${file.slice(root.length + 1).split(String.fromCharCode(92)).join("/")}:${i + 1}`] : [])));
  const allowed = ["app/(tabs)/settings.tsx", "app/participation.tsx", "app/usage-consent.tsx"];
  const stray = opens.filter((o) => !allowed.some((a) => o.startsWith(a)));
  assert.deepEqual(stray, [], `unexpected routes to the participation pages: ${stray.join(", ")}`);
  // S15P31E109-929 (장효준 결정 11/17): 설정 no longer has the "참여와 활용 동의" group either
  const settings = src("app", "(tabs)", "settings.tsx");
  assert.ok(!settings.includes('router.push("/participation'), "설정 does not open the participation page");
  assert.ok(!settings.includes("모집 참여 안내와 저장된 동의 확인"));
});

// S15P31E109-768 (에뮬레이터 QA): the note on the login screen still said "로그인 후 참여 안내와 선택 동의를 따로 확인해 주세요" after the login had
// stopped opening the participation page. It now says what is true: the login agrees to nothing, and 설정 is where each choice is looked at.
test("S15P31E109-929: 설정에 참여와 활용 동의 묶음이 없고, 로그인 화면도 그 묶음을 가리키는 안내를 하지 않는다", () => {
  const login = src("app", "login.tsx");
  assert.ok(!login.includes("원할 때 설정에서 따로 확인하고 바꿀 수 있어요"), "the login note pointed to a group 설정 no longer has");
  const settings = src("app", "(tabs)", "settings.tsx");
  for (const gone of ["참여와 활용 동의</Text>", "모집 참여 안내와 저장된 동의 확인", "후기·영상 소개 동의 확인과 변경"]) assert.ok(!settings.includes(gone), gone);
});

test("no screen says that a participation step follows the login", () => {
  const claim = /로그인(한 뒤|한 다음|한 후|하면| 후| 뒤)[^.\n"'`]{0,24}(참여 안내|모집 참여|참여 동의)/;
  assert.ok(claim.test("로그인 후 참여 안내와 선택 동의를 따로 확인해 주세요."), "the check does catch the old note");
  assert.ok(!claim.test("로그인만으로 영상 학습이나 소개 활용에 동의하지 않아요. 원할 때 설정에서 따로 확인하고 바꿀 수 있어요."));
  const root = join(__dirname, "..", "src");
  const found = [...walk(join(root, "app")), ...walk(join(root, "components"))].flatMap((file) => readFileSync(file, "utf8").split("\n").flatMap((line, i) => (
    claim.test(line) ? [`${file.slice(root.length + 1).split(String.fromCharCode(92)).join("/")}:${i + 1}`] : [])));
  assert.deepEqual(found, [], `a screen promises a participation step after the login: ${found.join(", ")}`);
});

test("S15P31E109-934: 로그인 화면에 가입 입구가 없다(가입은 모집 페이지에서)", () => {
  const login = src("app", "login.tsx");
  assert.ok(!login.includes('title="시험용 이메일 가입"'));
  assert.ok(!login.includes('title="이메일로 가입하기"'));
  assert.ok(!/setMode\("(signup|email_signup)"\)/.test(login), "nothing opens a sign-up form");
});

test("S15P31E109-935: 로그인 화면에는 카카오와 Google만 있다(시험용·이메일 로그인 없음)", () => {
  const login = src("app", "login.tsx");
  for (const gone of ["시험용 이메일 로그인", "이메일로 로그인", "localAvailable", "emailAvailable", "localLogin", "emailAction", "setMode(", "<TextInput", "비밀번호를 잊었어요"])
    assert.ok(!login.includes(gone), gone);
  assert.match(login, /onPress=\{\(\) => login\("kakao"\)\}/);
  assert.match(login, /onPress=\{\(\) => login\("google"\)\}/);
  const providers = [...login.matchAll(/login\("(\w+)"\)/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(providers)].sort(), ["google", "kakao"]);
  // the auth libraries no longer offer the test (local) login, on the phone or on the web
  for (const lib of ["auth.ts", "auth.native.ts"]) {
    const text = src("lib", lib);
    assert.ok(!/export async function (localAvailable|localLogin|emailAvailable|emailAction)\b/.test(text), lib);
    assert.ok(text.includes("export async function emailComplete"), `${lib}: links in mail still finish in app/email-action.tsx`);
  }
});
