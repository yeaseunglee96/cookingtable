#!/usr/bin/env node
// 반응 없는 버튼 점검 (S15P31E109-389, 진미리: a switch on the web did nothing and a user found it before we did).
// Opens the app in a real Edge/Chrome at phone size, presses every button, switch, tab and link on each screen one by
// one (a fresh page for each), and reports the ones that change nothing — no new address, no text, no switch state,
// no picture — and the ones another element covers, so a tap there would hit something else.
// S15P31E109-390 (컨설턴트 피드백) adds whole flows a person walks through (QA_CHECKLIST.md): picking a JSON file and a
// JSON renamed to .mp4 must stop with the reason, a real video must go all the way to the card and the share page, and
// every 뒤로 must land on the screen it came from.
//   node scripts/dead-taps.mjs [base URL, default http://localhost:8100] [--keep]
// Needs no packages: it drives the browser over the DevTools protocol with Node's own fetch and WebSocket (Node 22+).
// Run it against the dev server (npx expo start --web). It writes test records into that browser profile only, a
// temporary one that is deleted afterwards (--keep leaves it). It never presses login, logout, delete or reset
// buttons, and never confirms a sheet.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const base = (process.argv.find((a) => /^https?:\/\//.test(a)) || "http://localhost:8100").replace(/\/+$/, "");
const keep = process.argv.includes("--keep");
const ROUTES = ["/", "/explore", "/me", "/settings", "/ranking", "/card?id=dt-a", "/share/blog?id=dt-a"];
// presses that would leave the app, sign someone out or delete data
const SKIP = /로그인|로그아웃|카카오|구글|Google|삭제|지우기|초기화|다른 앱으로 공유/;
const PORT = 9333;

const browsers = [
  process.env.BROWSER,
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome", "/usr/bin/chromium",
].filter(Boolean);
const exe = browsers.find((p) => existsSync(p));
if (!exe) { console.error("Edge or Chrome not found; set BROWSER=/path/to/browser"); process.exit(2); }

const profile = mkdtempSync(join(tmpdir(), "dead-taps-"));
const proc = spawn(exe, [`--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, "--headless=new", "--no-first-run", "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- a tiny DevTools client ----------
let ws, seq = 0;
const waiting = new Map();
const events = [];
const errors = [];
function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => waiting.set(id, { resolve, reject }));
}
async function evaluate(expr) {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function connect() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) {
        ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
        ws.onmessage = (m) => {
          const d = JSON.parse(m.data);
          if (d.id && waiting.has(d.id)) { const w = waiting.get(d.id); waiting.delete(d.id); d.error ? w.reject(new Error(d.error.message)) : w.resolve(d.result); }
          else if (d.method === "Runtime.exceptionThrown") errors.push(String(d.params.exceptionDetails?.exception?.description || d.params.exceptionDetails?.text || "").split(String.fromCharCode(10))[0].slice(0, 120));
          else if (d.method) events.push(d);
        };
        return;
      }
    } catch { /* browser still starting */ }
    await sleep(200);
  }
  throw new Error("browser did not start");
}
async function open(path) {
  events.length = 0;
  await send("Page.navigate", { url: base + path });
  for (let i = 0; i < 60 && !events.some((e) => e.method === "Page.loadEventFired"); i++) await sleep(100);
  // the app renders after the bundle runs; wait until the tab bar or a back bar is there
  await evaluate(`new Promise((r) => { const t = Date.now(); const k = () => (document.querySelector('[role=button],[role=tab],[role=link]') || Date.now() - t > 8000) ? setTimeout(r, 600) : setTimeout(k, 100); k(); })`);
}

// what a user would see change after a press
const SIGNATURE = `(() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const h = (s) => { let x = 0; for (let i = 0; i < s.length; i += 7) x = (x * 31 + s.charCodeAt(i)) | 0; return s.length + ':' + x; };
  return JSON.stringify([
    location.href, document.body.innerText,
    [...document.querySelectorAll('input')].map((e) => e.checked + ':' + e.value),
    [...document.querySelectorAll('[aria-checked],[aria-selected],[aria-expanded]')].map((e) => [e.getAttribute('aria-checked'), e.getAttribute('aria-selected'), e.getAttribute('aria-expanded')].join()),
    // pictures: <img> sources and the background images React Native Web draws them with, as short hashes
    [...document.querySelectorAll('img')].filter(vis).map((e) => h(e.src)),
    [...document.querySelectorAll('div')].map((e) => e.style.backgroundImage).filter(Boolean).map(h),
    [...document.querySelectorAll('div')].filter((e) => e.scrollWidth > e.clientWidth + 4).map((e) => Math.round(e.scrollLeft)),
    document.querySelectorAll('*').length,
  ]);
})()`;
// every visible control with a label; a control is found again by its label and how many before it had the same one,
// so content that loads late (login state, counts) cannot shift which one gets pressed
const LIST = `const list = () => [...document.querySelectorAll('[role=button],[role=switch],[role=tab],[role=link],[role=menuitem],[role=radio],[role=checkbox],a[href],button,input[type=checkbox]')]
  .filter((e) => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && !e.disabled && e.getAttribute('aria-disabled') !== 'true' && !e.closest('[aria-hidden=true]'); })
  .map((e) => ({ e, label: (e.getAttribute('aria-label') || e.innerText || e.getAttribute('role') || e.tagName).trim().replace(/\\s+/g, ' ').slice(0, 30) }));`;
const CONTROLS = `(() => { ${LIST} const seen = {};
  return list().map(({ e, label }) => ({ label, nth: (seen[label] = (seen[label] ?? -1) + 1),
    // already the chosen tab or chip: pressing it again is meant to do nothing
    selected: e.getAttribute('aria-selected') === 'true' || (e.getAttribute('role') === 'tab' && e.getAttribute('aria-current') === 'page') }));
})()`;

const SEED = `(() => {
  // a different picture per step, so "사진 바꾸기" has something to change to
  const thumb = (i) => { const c = document.createElement('canvas'); c.width = 120; c.height = 90; const g = c.getContext('2d');
    g.fillStyle = ['#e39a62', '#b9d48f', '#f3d58b', '#d4875f'][i]; g.fillRect(0, 0, 120, 90); g.fillStyle = '#7a3a1d'; g.beginPath(); g.arc(60, 45, 30, 0, 7); g.fill();
    return c.toDataURL('image/jpeg', 0.7); };
  const day = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
  const rec = (id, dish, n) => ({ id, dish, date: day(n), duration: 200, train: false, mark: true, mime: 'video/mp4',
    steps: ['재료 손질하기', '양파 볶기', '고기 넣고 볶기', '그릇에 담기'].map((label, i) => ({ label, start: i * 50, end: i * 50 + 50, thumb: thumb(i) })) });
  localStorage.setItem('cooking-app-v1', JSON.stringify({ points: 300, badges: ['first'], records: [rec('dt-b', '김치볶음밥', 1), rec('dt-a', '불고기', 0)] }));
  localStorage.setItem('recipick-onboarded', '1');
  return true;
})()`;

// controls that cannot be used but do not look it: disabled, yet drawn at (nearly) full strength — the bug that started
// this check (the web reminder switch looked like any other switch and silently did nothing)
const LOOKS_LIVE = `(() => {
  const strength = (e) => { let o = 1; for (let n = e; n && n !== document.body; n = n.parentElement) o *= +getComputedStyle(n).opacity; return o; };
  return [...document.querySelectorAll('[role=button],[role=switch],[role=tab],button,input[type=checkbox],[aria-disabled=true]')]
    .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (e.disabled || e.getAttribute('aria-disabled') === 'true'); })
    .filter((e) => strength(e) > 0.6)
    .map((e) => (e.getAttribute('aria-label') || e.innerText || e.getAttribute('role') || e.tagName).trim().replace(/\s+/g, ' ').slice(0, 30));
})()`;

const report = [];
try {
  await connect();
  await send("Page.enable"); await send("Runtime.enable");
  await send("Page.setInterceptFileChooserDialog", { enabled: true });
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  // window.alert/confirm would block the page; count them as a reaction instead
  await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__dlg = 0; window.alert = window.confirm = () => { window.__dlg++; return false; }; window.open = () => { window.__dlg++; return null; };" });
  await open("/"); await evaluate(SEED);
  for (const route of ROUTES) {
    await open(route);
    for (const label of await evaluate(LOOKS_LIVE)) report.push({ route, label, result: "looks-live" });
    const controls = await evaluate(CONTROLS);
    for (const c of controls) {
      if (SKIP.test(c.label)) { report.push({ route, label: c.label, result: "skipped" }); continue; }
      if (c.selected) { report.push({ route, label: c.label, result: "selected" }); continue; }
      await open(route);
      const at = await evaluate(`(() => { ${LIST}
        const hit = list().filter((x) => x.label === ${JSON.stringify(c.label)})[${c.nth}]; if (!hit) return null; const e = hit.e;
        e.scrollIntoView({ block: 'center', inline: 'center' });
        const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
        const top = document.elementFromPoint(x, y);
        return { x, y, covered: !(top && (top === e || e.contains(top) || top.contains(e))), by: top ? (top.getAttribute('aria-label') || top.innerText || top.tagName).trim().slice(0, 30) : '' };
      })()`);
      if (!at) { report.push({ route, label: c.label, result: "gone" }); continue; }
      await sleep(250);
      const before = await evaluate(SIGNATURE);
      const chooser = events.length;
      for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: at.x, y: at.y, button: "left", clickCount: 1 });
      await sleep(1200);
      const after = await evaluate(SIGNATURE).catch(() => "navigated");
      const dialogs = await evaluate("window.__dlg || 0").catch(() => 0);
      const picked = events.slice(chooser).some((e) => e.method === "Page.fileChooserOpened");
      const result = at.covered ? "covered" : before !== after || dialogs || picked ? "ok" : "dead";
      report.push({ route, label: c.label, result, by: at.covered ? at.by : undefined });
    }
  }
  await send("DOM.enable");
  await flows();
  if (!keep) await evaluate("localStorage.clear(), true").catch(() => {});
} finally {
  try { ws?.close(); } catch { /* closed */ }
  proc.kill();
  await sleep(500);
  if (!keep) try { rmSync(profile, { recursive: true, force: true }); } catch { /* the browser may still hold a file */ }
}

// ---------- flows (-390): what a person does, start to finish ----------
async function pressLabel(label) {
  const at = await evaluate(`(() => { ${LIST} const hit = list().find((x) => x.label.includes(${JSON.stringify(label)})); if (!hit) return null;
    hit.e.scrollIntoView({ block: 'center' }); const r = hit.e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  if (!at) throw new Error(`no "${label}" on ${await where()}`);
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: at.x, y: at.y, button: "left", clickCount: 1 });
}
function where() { return evaluate("location.pathname + location.search"); }
function shown(text) { return evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`); }
async function waitFor(test, ms = 12000) { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await test().catch(() => false)) return true; await sleep(200); } return false; }
// presses a "pick a video" control and answers the browser's file chooser with a file from disk
async function pickFile(label, file) {
  const mark = events.length;
  await pressLabel(label);
  let ev = null;
  for (let i = 0; i < 40 && !ev; i++) { ev = events.slice(mark).find((e) => e.method === "Page.fileChooserOpened"); if (!ev) await sleep(100); }
  if (!ev) throw new Error("no file chooser opened");
  await send("DOM.setFileInputFiles", { files: [file], backendNodeId: ev.params.backendNodeId });
}
async function flows() {
  const json = join(profile, "recipe.json"), renamed = join(profile, "renamed.mp4"), video = join(profile, "cooking.webm");
  writeFileSync(json, JSON.stringify({ not: "a video" }));
  writeFileSync(renamed, JSON.stringify({ not: "a video either" }));
  // a real 4-second video, recorded in the page from a canvas
  await open("/");
  const b64 = await evaluate(`(async () => { const c = document.createElement('canvas'); c.width = 320; c.height = 180; const g = c.getContext('2d');
    const rec = new MediaRecorder(c.captureStream(15), { mimeType: 'video/webm' }); const parts = []; rec.ondataavailable = (e) => parts.push(e.data); rec.start();
    let f = 0; const iv = setInterval(() => { g.fillStyle = 'hsl(' + (f * 9) + ',70%,50%)'; g.fillRect(0, 0, 320, 180); f++; }, 66);
    await new Promise((r) => setTimeout(r, 4200)); clearInterval(iv); rec.stop(); await new Promise((r) => (rec.onstop = r));
    const buf = new Uint8Array(await new Blob(parts).arrayBuffer()); let s = ''; for (const x of buf) s += String.fromCharCode(x); return btoa(s); })()`);
  writeFileSync(video, Buffer.from(b64, "base64"));

  const run = async (name, steps) => {
    try { await steps(); report.push({ route: "flows", label: name, result: "ok" }); }
    catch (e) { report.push({ route: "flows", label: `${name} — ${e.message}`, result: "failed" }); }
  };
  const expect = async (cond, what) => { if (!(await cond())) throw new Error(what); };
  await run("JSON 파일을 고르면 이유를 알리고 홈에 머묾", async () => {
    await open("/"); await pickFile("찍어 둔 영상 고르기", json);
    await expect(() => waitFor(() => shown("영상 파일만 올릴 수 있어요"), 5000), "no message");
    await expect(async () => (await where()) === "/", "left home");
  });
  await run("확장자만 .mp4로 바꾼 파일은 열리지 않는다고 알림", async () => {
    await open("/"); await pickFile("찍어 둔 영상 고르기", renamed);
    await expect(() => waitFor(() => shown("영상으로 열리지 않아요"), 10000), "no message");
    await expect(async () => (await where()) === "/", "left home");
  });
  // -510: without a login the web cannot read the video, so it arrives as one unnamed step: the card must give the
  // reason instead of share buttons (a post about nothing). Share → back on a real recipe is the /card?id=dt-a flow below.
  await run("진짜 영상: 고르기 → 단계 하나 → 카드에 공유 대신 이유", async () => {
    await open("/"); await pickFile("찍어 둔 영상 고르기", video);
    await expect(() => waitFor(async () => (await where()).startsWith("/analyze")), "analyze did not open");
    await pressLabel("단계 나누기");
    await expect(() => waitFor(async () => (await where()) === "/result", 30000), "result did not open");
    await pressLabel("모두 맞아요");
    await expect(() => waitFor(async () => (await where()).startsWith("/card")), "card did not open");
    await expect(() => waitFor(() => shown("공유 글을 만들 수 없어요")), "no reason shown");
    await expect(async () => !(await evaluate(`(() => { ${LIST} return list().some((x) => x.label.includes('블로그 글에 공유')); })()`)), "share buttons still there");
  });
  // -392: two quick taps on the save button must save once and add the points once
  await run("저장 버튼을 두 번 빨리 눌러도 포인트는 한 번", async () => {
    // the /settings pass above may have pressed the 학습 동의 switch; this flow is about the first-time question
    await open("/"); await evaluate("localStorage.removeItem('cooking-train-default')"); await pickFile("찍어 둔 영상 고르기", video);
    await expect(() => waitFor(async () => (await where()).startsWith("/analyze")), "analyze did not open");
    await pressLabel("단계 나누기");
    await expect(() => waitFor(async () => (await where()) === "/result", 30000), "result did not open");
    await pressLabel("모두 맞아요");
    await expect(() => waitFor(async () => (await where()).startsWith("/card")), "card did not open");
    const store = () => evaluate("JSON.parse(localStorage.getItem('cooking-app-v1') || '{}')");
    const before = await store();
    const at = await evaluate(`(() => { ${LIST} const hit = list().find((x) => x.label.includes('내 요리에 저장하기')); hit.e.scrollIntoView({ block: 'center' }); const r = hit.e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
    for (let k = 0; k < 2; k++) for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: at.x, y: at.y, button: "left", clickCount: 1 });
    // -510: the first save asks about 학습 동의 once; the second quick tap must not close that question unanswered
    await expect(() => waitFor(() => shown("단계 나누기 개선에 써도 될까요")), "consent question did not open");
    await sleep(800);
    await expect(() => shown("단계 나누기 개선에 써도 될까요"), "the second tap closed the consent question");
    if ((((await store()).records?.length) ?? 0) !== (before.records?.length ?? 0)) throw new Error("saved before the question was answered");
    await pressLabel("동의하고 저장");
    await expect(() => waitFor(() => shown("내 요리에 저장했어요")), "not saved");
    await sleep(1500);
    const after = await store();
    const gain = Number((await evaluate("(document.body.innerText.match(/내 요리에 저장했어요\\s*\\+(\\d+)(?:P|점)/) || [])[1] || 0")));   // -510: the score reads 점 now
    if ((after.records?.length ?? 0) - (before.records?.length ?? 0) !== 1) throw new Error(`records +${(after.records?.length ?? 0) - (before.records?.length ?? 0)}`);
    if ((after.points ?? 0) - (before.points ?? 0) !== gain) throw new Error(`points +${(after.points ?? 0) - (before.points ?? 0)}, shown +${gain}`);
    const added = after.records.find((r) => !(before.records ?? []).some((b) => b.id === r.id));
    if (!added?.train) throw new Error("agreed, but the record was saved without 학습 동의");
    if (await evaluate("localStorage.getItem('cooking-train-default')") !== "1") throw new Error("the answer was not remembered");
  });
  for (const [from, press, to, back] of [
    ["/me", "레시피 카드 열기", "/card", "뒤로 · 레시피 카드"],
    ["/me", "주간 랭킹 보기", "/ranking", "뒤로 · 주간 랭킹"],
    ["/card?id=dt-a", "블로그 글에 공유", "/share/blog", "뒤로 · 공유 글 만들기"],
  ]) {
    await run(`${from} → ${to} → 뒤로 = ${from.split("?")[0]}`, async () => {
      await open(from); await pressLabel(press);
      await expect(() => waitFor(async () => (await where()).startsWith(to)), `${to} did not open`);
      await pressLabel(back);
      await expect(() => waitFor(async () => (await where()).split("?")[0] === from.split("?")[0]), `back went to ${await where()}`);
    });
  }
}

// -392: errors the page threw while being pressed (a crash a person may not see, like "Rendered fewer hooks")
const thrown = [...new Set(errors)];
for (const e of thrown) report.push({ route: "errors", label: e, result: "error" });

const BAD = ["dead", "covered", "looks-live", "failed", "error"];
const bad = report.filter((r) => BAD.includes(r.result));
for (const route of [...ROUTES, "flows", "errors"]) {
  const rows = report.filter((r) => r.route === route);
  const n = (k) => rows.filter((r) => r.result === k).length;
  if (route === "errors") { console.log(`
page errors  ${rows.length}`); for (const r of rows) console.log(`  error      ${r.label}`); continue; }
  if (route === "flows") { console.log(`\nflows  ok ${n("ok")} · failed ${n("failed")}`); for (const r of rows.filter((x) => x.result === "failed")) console.log(`  failed     ${r.label}`); continue; }
  console.log(`\n${route}  ok ${n("ok")} · dead ${n("dead")} · covered ${n("covered")} · looks usable but disabled ${n("looks-live")} · already chosen ${n("selected")} · skipped ${n("skipped")}`);
  for (const r of rows.filter((x) => BAD.includes(x.result))) console.log(`  ${r.result.padEnd(10)} ${r.label}${r.by ? `  (under: ${r.by})` : ""}`);
}
console.log(`\n${bad.length ? `${bad.length} control(s) need a look` : "every control answered"}`);
process.exit(bad.length ? 1 : 0);
