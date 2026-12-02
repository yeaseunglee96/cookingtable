// 리워드 화면(S15P31E109-931) 시험: 사람별 묶기·상태 개수·CSV 만들기, 실제 API 호출 모양, 지급 성공·3편 상한 처리, 목업은 이 PC에서만.
// 실행: node tools/admin_dashboard/test_rewards.cjs  (합성 자료만 씀, 서버·네트워크 없음)
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(__dirname + '/rewards.js', 'utf8');

function load({ fetch, location = { hostname: 'k15e109.p.ssafy.io', search: '' }, confirm = () => true, prompt = () => '', alerts = [] } = {}) {
  const document = { addEventListener() {}, removeEventListener() {}, body: { classList: { add() {}, remove() {} }, appendChild() {} }, activeElement: null, createElement: () => ({ innerHTML: '', dataset: {}, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, removeEventListener() {}, remove() {} }) };
  const window = { fetch, location, confirm, prompt, alert: (m) => alerts.push(m) };
  vm.runInNewContext(SOURCE, { window, document, AbortController, URL, URLSearchParams, Intl, Date, Number, String, Array, JSON, Math, Map, Set, Promise, Error, encodeURIComponent, decodeURIComponent, setTimeout, Blob: class {} });
  return window.RewardsView;
}
function fakeRoot() {
  const content = { innerHTML: '' };
  const review = { innerHTML: '', dataset: {}, querySelector: () => null, querySelectorAll: () => [] };
  const listeners = {};
  const root = {
    querySelector: (sel) => (sel === '#rewards-content' ? content : sel === '#rewards-review' ? review : null),
    querySelectorAll: () => [],
    addEventListener: (type, fn) => { listeners[type] = fn; },
    removeEventListener() {},
  };
  return { main: { querySelector: () => root }, content, listeners };
}
const tick = async (n = 10) => { for (let i = 0; i < n; i++) await new Promise((r) => setImmediate(r)); };
const target = (attrs) => ({ closest: (sel) => { const m = sel.match(/^\[data-([a-z-]+)\]$/); if (!m || !(m[1] in attrs)) return null; const ds = {}; for (const [k, v] of Object.entries(attrs)) ds[k.replace(/-([a-z])/g, (_, c) => c.toUpperCase()).replace(/^rw([A-Z])/, (_, c) => 'rw' + c)] = v; return { dataset: ds }; } });

const item = (over) => ({ record_id: 'r1', user_id: 'u1', registration_id: 'g1', nickname: '요리왕', name: '김OO', phone: '010-1234-5678', dish: '제육볶음', duration_s: 552, created_at: '2026-11-17T01:41:00Z', steps: [{ label: '재료 손질', start_s: 0, end_s: 40 }], nth: 1, person_paid: 0, video_url: null, cover_url: null, state: 'queue', amount_won: 10000, ...over });

(async () => {
  // 1) 순수 계산
  const { logic } = load({ fetch: async () => ({}) });
  const paid = [
    item({ record_id: 'a', state: 'paid', dish: '제육볶음' }),
    item({ record_id: 'b', state: 'paid', dish: '김치찌개' }),
    item({ record_id: 'c', state: 'paid', user_id: 'u2', registration_id: 'g2', name: null, nickname: '된장', phone: null, dish: '된장찌개' }),
    item({ record_id: 'd', state: 'queue', dish: '대기 중이라 빠져야 함' }),
  ];
  const groups = logic.groupForSend(paid, 10000);
  assert.equal(groups.length, 2);
  assert.deepEqual(Array.from(groups[0].records), ['a', 'b']);
  assert.equal(groups[0].total, 20000);
  assert.deepEqual(Array.from(groups[0].dishes), ['제육볶음', '김치찌개']);
  assert.equal(groups[1].phone, null);

  const counts = logic.stateCounts({ reading: 2, queue: 42, held: 0, paid: 3, sent: 1, rejected: 0, people: 14 });
  assert.deepEqual(Array.from(counts).map((c) => c.state), ['reading', 'unread', 'queue', 'held', 'paid', 'sent', 'rejected']);
  assert.deepEqual(Array.from(counts).map((c) => c.n), [2, null, 42, 0, 3, 1, 0], '옛 서버(요리 아님·실패 없음)는 0이 아니라 null');
  const split = logic.stateCounts({ reading: 0, not_cooking: 1, read_failed: 12, queue: 0 });
  assert.equal(split[1].n, 13, '요리 아님·실패 칸은 두 값을 더한다');
  assert.equal(split[0].n, 0);
  assert.equal(logic.stateCounts(null)[0].n, null, '못 읽은 개수는 0이 아니라 null');

  const csv = logic.toCsv(groups.concat([{ name: '=HYPERLINK("x")', phone: '010', dishes: ['쉼표, 들어간 요리'], total: 10000 }]));
  assert.ok(csv.startsWith('﻿이름,전화,영상,금액\r\n'));
  assert.match(csv, /김OO,010-1234-5678,제육볶음 \/ 김치찌개,20000/);
  assert.match(csv, /된장,연락처 삭제됨,된장찌개,10000/);
  assert.match(csv, /"'=HYPERLINK\(""x""\)"/, '수식 칸은 막고 따옴표는 이스케이프');
  assert.match(csv, /"쉼표, 들어간 요리"/);

  const segs = logic.bars([{ label: 'a', start_s: 0, end_s: 30 }, { label: 'b', start_s: 30, end_s: 60 }, { label: '잘못', start_s: 5, end_s: 5 }], 120);
  assert.equal(segs.length, 2);
  assert.equal(segs[1].left, 25); assert.equal(segs[1].width, 25);
  assert.equal(logic.clock(552), '9:12'); assert.equal(logic.clock(3725), '1:02:05');
  assert.equal(logic.payNote(item({ person_paid: 2 }), 3).tone, 'warn');
  assert.equal(logic.payNote(item({ person_paid: 3 }), 3).tone, 'bad');

  // 2) 운영: 실제 API만, 같은 출처·no-store, 지급 성공 시 목록에서 빠지고 개수 갱신
  const requests = [];
  const state = { queue: [item({}), item({ record_id: 'r2', dish: '어묵탕', user_id: 'u3', registration_id: 'g3', name: '이OO' })], paid: [] };
  const summary = () => ({ reading: 1, queue: state.queue.length, held: 0, rejected: 0, paid: state.paid.length, sent: 0, people: 2 });
  const routes = async (url, options = {}) => {
    requests.push({ url, options });
    const m = url.match(/^\/admin\/api\/rewards\?state=(\w+)$/);
    if (m) return { status: 200, ok: true, json: async () => ({ amount_won: 10000, max_per_person: 3, summary: summary(), items: state[m[1]] || [] }) };
    if (url === '/admin/api/rewards/r1/pay') { state.paid.push({ ...state.queue.shift(), state: 'paid' }); return { status: 200, ok: true, json: async () => ({ record_id: 'r1', state: 'paid' }) }; }
    if (url === '/admin/api/rewards/r2/pay') return { status: 409, ok: false, json: async () => ({ error: 'cap_reached', message: 'cap' }) };
    return { status: 404, ok: false, json: async () => ({}) };
  };
  const alerts = [];
  const confirms = [];
  const view = load({ fetch: routes, alerts, confirm: (m) => { confirms.push(m); return true; } });
  const { main, content, listeners } = fakeRoot();
  const dispose = view.bind(main);
  await tick();
  assert.deepEqual(requests.map((r) => r.url).sort(), ['/admin/api/rewards?state=paid', '/admin/api/rewards?state=queue']);
  requests.forEach((r) => { assert.equal(r.options.credentials, 'same-origin'); assert.equal(r.options.cache, 'no-store'); assert.equal(r.options.headers.Authorization, undefined); });
  assert.match(content.innerHTML, /지급 대기 2편/);
  assert.match(content.innerHTML, /모집 참여자 2명/);
  assert.match(content.innerHTML, /1편 10,000원 · 1인 최대 3편/);
  assert.doesNotMatch(content.innerHTML, /목업/);

  listeners.click({ target: target({ 'rw-act': 'pay', 'rw-id': 'r1' }) });
  await tick();
  assert.equal(confirms[0], '김OO님께 10,000원을 지급할까요? 바로 앱에 반영돼요');
  const pay = requests.find((r) => r.url === '/admin/api/rewards/r1/pay');
  assert.equal(pay.options.method, 'POST'); assert.equal(pay.options.body, '{}');
  assert.match(content.innerHTML, /지급 대기 1편/);
  assert.doesNotMatch(content.innerHTML, /data-rw-id="r1"/);
  assert.match(content.innerHTML, /data-rw-sent="g1"/, '지급한 사람이 보낼 것에 나타남');

  listeners.click({ target: target({ 'rw-act': 'pay', 'rw-id': 'r2' }) });
  await tick();
  assert.equal(alerts[0], '이 사람은 이미 3편을 받았어요.');
  assert.match(content.innerHTML, /data-rw-id="r2"/, '실패하면 카드가 남는다');
  dispose();

  // 3) 권한 거부면 연락처 없이 안내
  const denied = load({ fetch: async () => ({ status: 403, ok: false, json: async () => ({}) }) });
  const d = fakeRoot(); const off = denied.bind(d.main); await tick();
  assert.match(d.content.innerHTML, /대시보드 인증 연결을 확인/); off();

  // 4) 목업: 이 PC + ?mock=rewards 일 때만. 운영 주소에서는 ?mock이 있어도 실제 API
  let realCalls = 0;
  const realFetch = async () => { realCalls++; return { status: 503, ok: false, json: async () => ({}) }; };
  const prod = load({ fetch: realFetch, location: { hostname: 'k15e109.p.ssafy.io', search: '?mock=rewards' } });
  const p = fakeRoot(); const offP = prod.bind(p.main); await tick();
  assert.ok(realCalls >= 1); assert.match(p.content.innerHTML, /읽지 못했습니다/); offP();
  realCalls = 0;
  const local = load({ fetch: realFetch, location: { hostname: '127.0.0.1', search: '?mock=rewards' } });
  const l = fakeRoot(); const offL = local.bind(l.main); await tick();
  assert.equal(realCalls, 0);
  assert.match(l.content.innerHTML, /목업/);
  assert.match(l.content.innerHTML, /지급 대기 6편/);
  assert.match(l.content.innerHTML, /연락처 삭제됨|010-4444-5555/);
  offL();

  // 5) 목업 서버도 계약 규칙(3편 상한·거절 사유 필수)을 따른다
  const mock = logic.mockServer();
  const post = (id, a, body) => mock(`/admin/api/rewards/${id}/${a}`, { method: 'POST', body: JSON.stringify(body || {}) });
  assert.equal((await post('m-5', 'pay')).status, 200, '최O는 2편 받은 상태 → 3편째 지급 가능');
  const choi = await (await mock('/admin/api/rewards?state=paid')).json();
  assert.equal(choi.summary.paid, 3);
  assert.equal((await post('m-2', 'reject', {})).status, 400);
  assert.equal((await post('m-2', 'reject', { note: '요리 영상이 아님' })).status, 200);
  console.log('리워드 화면: 묶기·상태 개수·CSV, 실제 API 호출, 지급 성공·3편 상한, 권한 거부, 목업 제한 통과');
})().catch((error) => { console.error(error); process.exitCode = 1; });
