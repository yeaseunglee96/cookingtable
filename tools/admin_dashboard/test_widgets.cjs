'use strict';
// 위젯 에셋(widgets.js)과 서버 '한눈에' 화면이 값·표시 약속을 지키는지 본다. 브라우저 없이 node --test로 돈다.
const test = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const here = __dirname;
function load(...files) {
  const ctx = { window: {}, console, matchMedia: () => ({ matches: false }) };
  vm.createContext(ctx);
  for (const f of files) vm.runInContext(fs.readFileSync(path.join(here, f), 'utf8'), ctx, { filename: f });
  return ctx.window;
}

test('카드는 예시 값이면 예시 표시를 붙이고 제목을 이스케이프한다', () => {
  const W = load('widgets.js').Widgets;
  const html = W.card({ title: '<메모리>', example: true, state: 'warn' }, '');
  assert.match(html, /&lt;메모리&gt;/);
  assert.match(html, /class="w-ex">예시</);
  assert.match(html, /w-state warn/);
  assert.doesNotMatch(W.card({ title: '실제 값' }, ''), /w-ex/);
});

test('게이지와 미터는 0~1 밖의 값을 잘라 그린다', () => {
  const W = load('widgets.js').Widgets;
  assert.match(W.gauge(1.7, { safe: 0.4 }), /data-w-gauge="1" data-w-safe="0.4"/);
  assert.match(W.gauge(-2), /data-w-gauge="0"/);
  assert.match(W.meters([{ name: 'a', value: 'x', frac: 3, thr: 0.8 }]), /--w:100\.0%.*left:80%/);
});

test('눈금 링은 비율만큼 파란 눈금, 경고 위치에 빨간 눈금 하나', () => {
  const W = load('widgets.js').Widgets;
  const html = W.ring(0.72, '', { thr: 0.8 });
  assert.equal((html.match(/<line class="hit/g) || []).length, 43);
  assert.equal((html.match(/thr/g) || []).length, 1);
  assert.match(html, /data-w-ring="43"/);
});

test('막대는 가장 큰 값 기준 높이이고 마지막 칸만 지금 표시', () => {
  const W = load('widgets.js').Widgets;
  const html = W.bars([50, 100, 25], ['', '', '지금']);
  assert.match(html, /--h:50\.0%/);
  assert.match(html, /--h:100\.0%/);
  assert.equal((html.match(/w-bar now/g) || []).length, 1);
  assert.ok(html.lastIndexOf('w-bar now') > html.lastIndexOf('--h:100.0%'));
});

// S15P31E109-847: 서버 화면은 수집기의 live/server.json 실제 값만 쓴다. 아래는 그 파일 모양을 흉내 낸 시험 값이다
const NOW = Date.parse('2026-11-16T04:00:00Z');
function sample() {
  const history = [];
  for (let k = 0; k < 24; k++) history.push({ t: new Date(NOW - (24 - k) * 300e3).toISOString(), cpu: 10 + k, cpu_max: k === 3 ? 85 : 20, steal: 0, mem: 33, disk: 15 });
  return {
    generated_at: new Date(NOW - 20e3).toISOString(),
    host: { state: 'ok', cpu_pct: 12.5, steal_pct: 0, ncpu: 4, load1: 0.11, uptime_s: 99, mem_total_gb: 15.41, mem_used_gb: 5.17, mem_pct: 33.5, swap_used_gb: 0, disk_total_gb: 309, disk_used_gb: 44, disk_free_gb: 266, disk_pct: 14.2, history, bucket_s: 300 },
    reader: {
      probe: { state: 'ok', up: true, code: 401, ms: 610, reason: null }, pod_id: 'r1',
      pods: { state: 'error', error: '서버에 Runpod 읽기 키가 없음' },
      billing: { state: 'error', error: '서버에 Runpod 읽기 키가 없음' },
      gpu: { state: 'ok', util_pct: 87, mem_bw_pct: 41, temp_c: 61, power_w: 250, age_s: 30 },
    },
    processing: { state: 'ok', running: 1, succeeded: 16, failed: 15,
      new_path: { by_state: { succeeded: 16, failed: 12, running: 1 }, failed_by_code: { recipe_process_uncertain: 12 }, today: { succeeded: 2, failed: 1 },
        running: [{ state: 'running', stage: 'reading', done: 3, total: 9, accepted_at: '2026-11-16T03:58:00Z' }],
        recent: [{ state: 'failed', error: 'recipe_process_uncertain', accepted_at: '2026-11-16T03:00:00Z', finished_at: '2026-11-16T03:05:00Z', wall_s: 300 }] },
      legacy: { ok: 0, empty: 0, unread: 3, running: 0 }, speed: { n: 16, median_s_per_min: 110.4, recent: [] } },
  };
}

test('서버 화면은 실제 값으로 그리고 예시 표시를 붙이지 않는다', () => {
  const win = load('widgets.js', 'server_view.js'), B = win.ServerBento;
  const S = B.prepare(sample(), null, NOW);
  const glance = B.widgets(S, NOW), detail = B.html(S, NOW);
  for (const html of [glance, detail]) {
    assert.doesNotMatch(html, /예시/);
    assert.match(html, /<b>15<\/b><small>건/, '새 경로 실패 12건과 이전 판독 실패 3건을 더해 15건');
    assert.match(html, /recipe_process_uncertain/);
    assert.match(html, /수집 실패: 서버에 Runpod 읽기 키가 없음/);
    assert.match(html, /영상 1분당 약 110초/);
  }
  assert.equal(glance.match(/<section class="w-card/g).length, 9);
  for (const html of [glance, detail]) {
    assert.match(html, /메모리 대역폭 사용률 41%/);
    assert.match(html, /VRAM 점유량은 판독 서버 측 수집 필요\(평가 뒤\)/);
  }
  const noGpu = sample(); noGpu.reader.gpu = { state: 'error', error: 'Runpod GraphQL 오류(키에 GraphQL 읽기 권한이 없거나 질의가 거부됨)' };
  assert.match(B.widgets(B.prepare(noGpu, null, NOW), NOW), /수집 실패: Runpod GraphQL 오류/);
  assert.match(glance, /켜짐/);
  assert.match(B.caption(S, 'glance'), /^<p class="sv-cap">그림 1\. .* · 11\/16 12:59 수집 기준<\/p>$/);
});

test('밝은 테마 위젯 색은 개요 그림과 같은 app.css 토큰만 쓴다(누런 중립색 금지)', () => {
  const css = fs.readFileSync(path.join(here, 'widgets.css'), 'utf8');
  const light = css.slice(css.indexOf(':root {'), css.indexOf(':root[data-theme="dark"]'));
  for (const old of ['#f7f6f3', '#efede8', '#5e5d58', '#6b6964', '#e4e2dc', '#e9e7e2']) assert.ok(!light.includes(old), old);
  assert.match(light, /--w-card: var\(--surface\)/);
  assert.match(light, /--w-panel: var\(--sc-low\)/);
  assert.match(light, /--w-accent: var\(--primary\)/);
  assert.doesNotMatch(light, /#[0-9a-fA-F]{3,6}/, '밝은 테마에 새 색을 지어내지 않는다');
});

test('수집기가 멈추거나 파일이 없으면 모든 칸이 수집 실패와 이유를 보인다', () => {
  const B = load('widgets.js', 'server_view.js').ServerBento;
  const old = sample(); old.generated_at = new Date(NOW - 3600e3).toISOString();
  const stale = B.prepare(old, null, NOW);
  assert.equal(stale.ok, false);
  assert.match(B.widgets(stale, NOW), /수집 실패: 수집기가 1시간 0분째 값을 쓰지 않음/);
  const none = B.prepare(null, 'live/server.json이 없음', NOW);
  const html = B.html(none, NOW);
  assert.match(html, /수집 실패<\/b> live\/server.json이 없음/);
  assert.doesNotMatch(html, /\d+<small>%/, '값이 없으면 숫자를 지어내지 않는다');
});

test('24시간 CPU는 30분 칸 48개이고 기록이 없는 칸은 비워 둔다', () => {
  const B = load('widgets.js', 'server_view.js').ServerBento;
  const cells = B.halfHours(sample().host, NOW);
  assert.equal(cells.length, 48);
  assert.equal(cells[0].v, null);
  assert.ok(cells[47].v > 0);
  assert.equal(Math.max(...cells.filter((c) => c.peak != null).map((c) => c.peak)), 85);
});

test('판독 Pod가 응답하지 않으면 지금 볼 것에 위험으로 올린다', () => {
  const B = load('widgets.js', 'server_view.js').ServerBento;
  const d = sample(); d.reader.probe = { state: 'ok', up: false, code: 404, ms: 100, reason: '응답 404(Pod가 없거나 꺼짐)' };
  const al = B.alerts(B.prepare(d, null, NOW));
  assert.equal(al[0].s, 'bad');
  assert.match(al[0].t, /응답 404/);
});

test('배포 목록과 화면이 위젯 파일을 함께 싣는다', () => {
  const deploy = fs.readFileSync(path.join(here, 'deploy.sh'), 'utf8'), index = fs.readFileSync(path.join(here, 'index.html'), 'utf8');
  assert.match(deploy, /widgets\.css widgets\.js/);
  assert.ok(index.indexOf('widgets.js') < index.indexOf('server_view.js'), 'widgets.js가 server_view.js보다 먼저 읽혀야 한다');
  assert.match(index, /href="widgets\.css"/);
});
