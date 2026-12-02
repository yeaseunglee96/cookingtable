import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { base64UrlToBytes, bytesToBase64Url, isIos, webDeviceBody, webPushView, type WebEnv } from "../src/lib/webpushcore";

// S15P31E109-941: the web app's "끝나면 알려 드릴까요?" card
const env = (o: Partial<WebEnv>): WebEnv => ({ ios: false, standalone: false, push: true, permission: "default", ...o });

test("서버가 웹 알림을 보내지 않으면 카드는 아무것도 보이지 않는다", () => {
  assert.equal(webPushView(env({ ios: true }), false), "hidden");
  assert.equal(webPushView(env({}), false), "hidden");
});

test("아이폰 사파리 탭에서는 홈 화면에 추가하는 법을 먼저 알려 준다", () => {
  // Safari tabs on iOS have no PushManager at all; the card must not say "켜기" there
  assert.equal(webPushView(env({ ios: true, push: false }), true), "home_screen_first");
  assert.equal(webPushView(env({ ios: true, push: true }), true), "home_screen_first");
});

test("홈 화면 앱에서는 권한 상태대로 켜기·켜짐·꺼짐을 보인다", () => {
  assert.equal(webPushView(env({ ios: true, standalone: true }), true), "ask");
  assert.equal(webPushView(env({ ios: true, standalone: true, permission: "granted" }), true), "on");
  assert.equal(webPushView(env({ ios: true, standalone: true, permission: "denied" }), true), "blocked");
  // iOS older than 16.4: no push even on the Home Screen
  assert.equal(webPushView(env({ ios: true, standalone: true, push: false }), true), "hidden");
  // a computer or Android browser: the button where push exists
  assert.equal(webPushView(env({}), true), "ask");
  assert.equal(webPushView(env({ push: false }), true), "hidden");
});

test("아이폰·아이패드를 알아본다 (Mac이라고 말하는 아이패드 포함)", () => {
  assert.equal(isIos("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15", 5), true);
  assert.equal(isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15", 5), true);
  assert.equal(isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15", 0), false);
  assert.equal(isIos("Mozilla/5.0 (Linux; Android 15; SM-S928N) AppleWebKit/537.36 Chrome/131", 5), false);
});

test("서버 공개키(base64url)를 바이트로 바꾸고 되돌린다", () => {
  const key = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4";
  const bytes = base64UrlToBytes(key);
  assert.equal(bytes.length, 65);
  assert.equal(bytes[0], 4);
  assert.equal(bytesToBase64Url(bytes), key);
  assert.equal(bytesToBase64Url(bytes.buffer as ArrayBuffer), key);
  assert.equal(bytesToBase64Url(null), "");
});

test("구독을 서버가 받는 모양으로 바꾸고, 빠진 것이 있으면 보내지 않는다", () => {
  const sub = { endpoint: "https://web.push.apple.com/abc", keys: { p256dh: "BCVx", auth: "BTBZ" } };
  assert.deepEqual(webDeviceBody(sub), { platform: "web", web_push: { endpoint: sub.endpoint, keys: { p256dh: "BCVx", auth: "BTBZ" } } });
  assert.equal(webDeviceBody({ endpoint: sub.endpoint, keys: { p256dh: "BCVx" } }), null);
  assert.equal(webDeviceBody(null), null);
});

test("웹 빌드 틀과 서비스 워커가 /app/ 안에서만 동작한다", () => {
  const html = readFileSync(new URL("../public/index.html", import.meta.url), "utf8");
  assert.match(html, /<link rel="manifest" href="\/app\/manifest\.json"/);
  assert.match(html, /apple-touch-icon" href="\/app\/apple-touch-icon\.png"/);
  // Expo fills these two in; the template must keep them
  assert.match(html, /%LANG_ISO_CODE%/);
  assert.match(html, /%WEB_TITLE%/);
  const manifest = JSON.parse(readFileSync(new URL("../public/manifest.json", import.meta.url), "utf8"));
  assert.equal(manifest.scope, "/app/");
  assert.equal(manifest.display, "standalone");
  const sw = readFileSync(new URL("../public/sw.js", import.meta.url), "utf8");
  assert.doesNotMatch(sw, /addEventListener\("fetch"/);    // never intercepts page or build loading
  assert.match(sw, /showNotification/);                    // every push shows a notice (iOS requirement)
});
