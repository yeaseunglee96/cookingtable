// S15P31E109-852: 서버가 거절했던 확인 완료를 결과 화면 밖(앱이 앞으로 올 때, 다시 온라인, 동기화 뒤)에서 다시 보낸다.
// reviewqueue.integration.test.cjs와 같은 방식으로 실제 reviewqueue.ts를 묶고 저장소와 서버 호출만 바꿔 끼운다.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const esbuild = require('esbuild');
const Module = require('node:module');
const path = require('node:path');

async function harness() {
  const values = new Map(), requests = [];
  let id = 0, offline = false, owner = 'owner', identity = 'ok';
  const refusals = [];   // { part, status, times, only, code }: 주소에 part가 든 요청을 times번 거절한다
  global.__reviewMock = {
    storage: { getItem: async k => values.get(k) ?? null, setItem: async (k, v) => { values.set(k, v); } },
    uuid: () => `00000000-0000-4000-8000-${String(++id).padStart(12, '0')}`,
    sourceRecovery: () => identity,   // S15P31E109-857: "conflict"면 다른 기기가 먼저 연 첫 검수와 영상이 다른 경우다
    call: async (url, opts = {}) => {
      if (offline) throw new TypeError('Network request failed');   // fetch가 서버에 닿지 못하면 status가 없다
      const body = opts.body ? JSON.parse(opts.body) : null; requests.push({ url, body });
      const refusal = refusals.find(x => x.times > 0 && url.includes(x.part) && (!x.only || x.only(body)));
      if (refusal) { refusal.times--; throw Object.assign(new Error(`앱 서비스 오류(${refusal.status})`), { status: refusal.status, code: refusal.code }); }
      if (url === '/me') return { user_id: owner };
      if (url.endsWith('/draft')) return {};
      if (url.endsWith('/reviews/initial')) return { review_id: 'prior-review', video_sha256: null, video_size_bytes: null, events: [] };
      if (url.endsWith('/reviews')) return { review_id: `server-review-${body.client_review_id}` };
      if (url.endsWith('/revisions')) return { review_revision_id: `server-revision-${body.client_revision_id}` };
      if (url.includes('/events')) return { event_id: `event-${body.client_event_id}` };
      if (url.includes('/reviews/')) return { revision_audit_version: 1, timestamp_audit_version: 1, events: [] };
      throw Error(`예상하지 못한 요청 ${url}`);
    },
  };
  const mocks = {
    '@react-native-async-storage/async-storage': 'export default globalThis.__reviewMock.storage',
    'expo-crypto': 'export const randomUUID = () => globalThis.__reviewMock.uuid()',
    'react-native': 'export const Platform = { OS: "web" }',
    './appsvc': 'export const call = (...args) => globalThis.__reviewMock.call(...args)',
    './readtrail': 'export const draftBody = () => ({})',
    './chunksource': 'export const fileSource = () => { throw Error("unused") }',
    './chunkcore': 'export const hashSource = () => { throw Error("unused") }',
    './reviewdecision': 'export const sourceRecovery = (...args) => globalThis.__reviewMock.sourceRecovery(...args)',
  };
  const built = await esbuild.build({ entryPoints: [path.resolve('src/lib/reviewqueue.ts')], bundle: true, platform: 'node', format: 'cjs', write: false,
    plugins: [{ name: 'mocks', setup(build) { build.onResolve({ filter: /.*/ }, args => mocks[args.path] ? { path: args.path, namespace: 'mock' } : null); build.onLoad({ filter: /.*/, namespace: 'mock' }, args => ({ contents: mocks[args.path], loader: 'js' })); } }] });
  const mod = new Module(path.resolve('reviewresend-test.cjs'), module); mod.filename = path.resolve('reviewresend-test.cjs'); mod.paths = module.paths; mod._compile(built.outputFiles[0].text, mod.filename);
  const rec = (n) => { const step = { label: '썰기', start: 0, end: 10 }; return { id: `rec-${n}`, readId: `read-${n}`, origin: 'read', duration: 10, steps: [step], firstSteps: [step] }; };
  return { api: mod.exports, rec, requests, values, refuse: (part, status, times = 1, only, code) => refusals.push({ part, status, times, only, code }), setOffline: v => { offline = v; }, setOwner: v => { owner = v; }, setIdentity: v => { identity = v; } };
}
const events = h => h.requests.filter(x => x.url.includes('/events'));
const lookup = (...recs) => id => recs.find(r => r.id === id);
// S15P31E109-857: 간격을 시계로 시험한다. opts 를 flushPendingReviews 에 넘기고 advance 로 시간을 보낸다.
const clock = () => { const c = { t: 1_700_000_000_000, advance: ms => { c.t += ms; } }; c.opts = { now: () => c.t }; return c; };
const KEY = 'cooking-review-queue-v1';

test('결과 화면에서 422로 거절된 확인 완료를 화면 밖에서 같은 client_event_id로 다시 보낸다', async () => {
  const h = await harness(), r = h.rec(1);
  await h.api.observeReview(r); await h.api.completeReview(r);
  h.refuse('/events', 422);
  await assert.rejects(h.api.flushReview(r));   // 결과 화면: "서버 접수 여부를 확인하지 못했어요"
  assert.equal(await h.api.flushPendingReviews(lookup(r)), 1);
  const sent = events(h);
  assert.equal(sent.length, 2);
  assert.deepEqual(sent[1].body, sent[0].body);   // 서버는 같은 확인 완료를 한 번만 남긴다
  assert.equal(sent[1].body.kind, 'accepted_unchanged');
  const before = h.requests.length;
  assert.equal(await h.api.flushPendingReviews(lookup(r)), 0);
  assert.equal(h.requests.length, before);   // 기다리는 것이 없으면 서버에 묻지도 않는다
});

test('고친 단계의 확인 완료는 수정 이력과 함께 다시 보내고 이미 들어간 이력은 다시 만들지 않는다', async () => {
  const h = await harness(), r = h.rec(1);
  await h.api.observeReview(r);
  const after = [{ ...r.steps[0], label: '다지기' }];
  await h.api.recordReviewChange(r, r.steps, after, 'label_change'); r.steps = after;
  await h.api.completeReview(r);
  h.refuse('/events', 422);
  await assert.rejects(h.api.flushReview(r));
  assert.equal(await h.api.flushPendingReviews(lookup(r)), 1);
  assert.equal(h.requests.filter(x => x.url.endsWith('/revisions')).length, 1);
  const sent = events(h);
  assert.equal(sent.length, 2); assert.equal(sent[1].body.kind, 'corrected');
  assert.equal(sent[1].body.review_revision_id, sent[0].body.review_revision_id);
});

test('지운 기록과 판독이 바뀐 기록은 보내지 않고 기기에 남긴다', async () => {
  const h = await harness(), [a, b, c] = [h.rec(1), h.rec(2), h.rec(3)];
  for (const r of [a, b, c]) { await h.api.observeReview(r); await h.api.completeReview(r); }
  assert.equal(await h.api.flushPendingReviews(lookup(a, { ...c, readId: 'read-9' })), 1);   // b는 지웠고 c는 다른 판독이 됐다
  assert.deepEqual(h.requests.filter(x => x.url.endsWith('/draft')).map(x => x.url), ['/reads/read-1/draft']);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b, c)), 2);   // 남아 있던 두 기록은 다음 기회에 들어간다
});

test('서버가 한 기록을 거절해도 다음 기록은 보내고, 거절된 기록은 첫 간격(1분)이 지난 다음 차례에 보낸다', async () => {
  const h = await harness(), [a, b] = [h.rec(1), h.rec(2)], t = clock();
  for (const r of [a, b]) { await h.api.observeReview(r); await h.api.completeReview(r); }
  h.refuse('/events', 422);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);
  t.advance(61_000);   // S15P31E109-857: 거절된 기록은 간격이 지나야 다시 보낸다(아래 시험들)
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);
  const sent = events(h);   // a(거절), b, a(다시)
  assert.equal(sent.length, 3);
  assert.deepEqual(sent[2].body, sent[0].body);
  assert.notEqual(sent[1].body.client_event_id, sent[0].body.client_event_id);
});

test('서버에 닿지 않으면 이번 차례는 멈추고 기기 사본은 그대로 둔다', async () => {
  const h = await harness(), [a, b] = [h.rec(1), h.rec(2)];
  for (const r of [a, b]) { await h.api.observeReview(r); await h.api.completeReview(r); }
  h.setOffline(true);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b)), 0);
  h.setOffline(false);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b)), 2);
  assert.equal(events(h).length, 2);
});

test('여러 곳에서 동시에 불러도 한 번만 보낸다', async () => {
  const h = await harness(), r = h.rec(1);
  await h.api.observeReview(r); await h.api.completeReview(r);
  const first = h.api.flushPendingReviews(lookup(r)), second = h.api.flushPendingReviews(lookup(r));
  assert.equal(first, second);
  assert.equal(await first, 1);
  assert.equal(events(h).length, 1);
});

// ---------- S15P31E109-857: 이전 빌드가 남긴 줄, 간격, 한 기록의 실패, 기록 남기기, 후속 답변·요청 ----------
test('-852 이전 빌드가 남긴 저장 줄(S22 기록과 같은 모양)을 글자 그대로 넣어도 같은 검수 세션에 같은 본문으로 보낸다', async () => {
  const h = await harness();
  // 확인 완료가 422로 거절된 채 기기에 남은 줄: 서버 검수 세션은 이미 열려 있고(reviewId) 확인 완료만 sent 없이 남았다. 저장 형식은 -852 와 이 Task 가 바꾸지 않았다.
  const row = { recordId: 'rmwikfeet', readId: 'c0ef7e20-read', clientId: 'review-aaaa', observedAt: '2026-11-16T03:10:00.000Z', duration: 120.163,
    completion: { clientId: 'review-bbbb', kind: 'accepted_unchanged', steps: [{ label: '끓이기', start_s: 0, end_s: 121 }] }, ownerId: 'owner', reviewId: '02a50e9c-review' };
  h.values.set(KEY, JSON.stringify([row]));
  const record = { id: 'rmwikfeet', readId: 'c0ef7e20-read', origin: 'read', duration: 120.163, steps: [{ label: '끓이기', start: 0, end: 120.163 }], firstSteps: [] };
  assert.equal(await h.api.flushPendingReviews(lookup(record)), 1);
  assert.deepEqual(h.requests.map(x => x.url), ['/me', '/reviews/02a50e9c-review/events']);   // 새 검수 세션도, 초안 다시 올리기도 없다
  assert.deepEqual(h.requests[1].body, { client_event_id: 'review-bbbb', kind: 'accepted_unchanged', accepted_steps: row.completion.steps });
  assert.equal(JSON.parse(h.values.get(KEY))[0].completion.sent, true);
  assert.equal(await h.api.flushPendingReviews(lookup(record)), 0);
});

test('거절된 기록은 1분, 5분, 30분, 2시간(반복) 간격으로만 다시 보내고, 들어가면 간격을 잊는다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await h.api.observeReview(r); await h.api.completeReview(r);
  h.refuse('/events', 422, 5);
  const posts = () => events(h).length, pass = () => h.api.flushPendingReviews(lookup(r), t.opts);
  assert.equal(await pass(), 0); assert.equal(posts(), 1);                         // 처음에는 바로 보낸다(거절 1)
  t.advance(59_000); await pass(); assert.equal(posts(), 1);                       // 1분 안: 서버에 묻지도 않는다
  const idle = h.requests.length; await pass(); assert.equal(h.requests.length, idle);
  t.advance(1_000); await pass(); assert.equal(posts(), 2);                        // 1분(거절 2) → 다음은 5분
  t.advance(299_000); await pass(); assert.equal(posts(), 2);
  t.advance(1_000); await pass(); assert.equal(posts(), 3);                        // 5분(거절 3) → 다음은 30분
  t.advance(1_799_000); await pass(); assert.equal(posts(), 3);
  t.advance(1_000); await pass(); assert.equal(posts(), 4);                        // 30분(거절 4) → 다음은 2시간
  t.advance(7_199_000); await pass(); assert.equal(posts(), 4);
  t.advance(1_000); await pass(); assert.equal(posts(), 5);                        // 2시간(거절 5) → 2시간 반복
  t.advance(7_200_000); assert.equal(await pass(), 1); assert.equal(posts(), 6);   // 거절이 끝나 들어간다
  assert.equal(await pass(), 0); assert.equal(posts(), 6);
  assert.ok(events(h).every(x => x.body.client_event_id === events(h)[0].body.client_event_id));   // 내내 같은 ID
});

test('결과 화면의 버튼(flushReview)은 간격과 상관없이 바로 보내고, 그 뒤 자동 재전송은 보낼 것이 없다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await h.api.observeReview(r); await h.api.completeReview(r);
  h.refuse('/events', 422);
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0);   // 거절 → 1분 기다림
  assert.equal(await h.api.flushReview(r), 'sent');                       // 버튼은 기다리지 않는다
  const before = h.requests.length;
  t.advance(10 * 60_000);
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0);
  assert.equal(h.requests.length, before);
});

test('서버에 닿지 못한 것은 간격을 두지 않는다: 연결이 돌아오면 바로 보낸다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await h.api.observeReview(r); await h.api.completeReview(r);
  h.setOffline(true);
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0);
  h.setOffline(false);   // 시계는 그대로: 기다릴 것이 없다
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 1);
});

test('한 기록이 앱 안에서 실패해도(상태 코드 없음) 뒤의 기록은 보내고, 그 기록은 간격 없이 다음 차례에 다시 해 본다', async () => {
  const h = await harness(), [a, b] = [h.rec(1), h.rec(2)], t = clock(), logged = [];
  t.opts.log = (...args) => logged.push(args);
  for (const r of [a, b]) { await h.api.observeReview(r); await h.api.completeReview(r); }
  h.refuse('/reads/read-1/reviews', 409, 1, body => !!body?.client_review_id);   // 다른 기기가 이 판독의 첫 검수를 먼저 열었고
  h.setIdentity('conflict');                                                      // 그 영상이 이 기기의 원본과 다르다: 앱이 스스로 멈춘다(상태 코드 없음)
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);        // -852 는 여기서 이번 차례를 멈춰 b 가 못 갔다
  const reviewOf = recordId => JSON.parse(h.values.get(KEY)).find(x => x.recordId === recordId).reviewId;
  assert.deepEqual(events(h).map(x => x.url), [`/reviews/${reviewOf('rec-2')}/events`]);
  assert.deepEqual(logged, []);                                                   // 앱 안 보류는 서버 거절이 아니라 남기지 않는다
  h.setIdentity('ok');                                                            // 시계는 그대로: 간격이 없다
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);
  assert.equal(events(h).length, 2);                                              // b 는 다시 보내지 않았다
});

test('서버의 거절은 상태·코드·횟수만 바뀔 때 한 번씩 남기고, 닿지 못한 것은 남기지 않는다', async () => {
  const h = await harness(), r = h.rec(1), t = clock(), logged = [];
  t.opts.log = (...args) => logged.push(args);
  await h.api.observeReview(r); await h.api.completeReview(r);
  h.setOffline(true); await h.api.flushPendingReviews(lookup(r), t.opts); h.setOffline(false);
  assert.deepEqual(logged, []);
  h.refuse('/events', 422, 2, undefined, 'bad_request'); h.refuse('/events', 500, 1);
  await h.api.flushPendingReviews(lookup(r), t.opts);                              // 거절 1: 422
  t.advance(61_000); await h.api.flushPendingReviews(lookup(r), t.opts);           // 거절 2: 같은 상태·코드라 또 남기지 않는다
  t.advance(5 * 60_000); await h.api.flushPendingReviews(lookup(r), t.opts);       // 거절 3: 500 이라 다시 남긴다
  assert.deepEqual(logged, [
    ['review.resend', 'review status=422 code=bad_request tries=1 pause=60s', { recordId: 'rec-1', status: 422 }],
    ['review.resend', 'review status=500 code=- tries=3 pause=1800s', { recordId: 'rec-1', status: 500 }],
  ]);
  assert.ok(!JSON.stringify(logged).includes('썰기'));   // 단계 내용은 보내지 않는다
});

test('남기는 함수가 던지거나 거절돼도 재전송은 계속된다', async () => {
  const h = await harness(), [a, b] = [h.rec(1), h.rec(2)], t = clock();
  t.opts.log = () => { throw new Error('log failed'); };
  for (const r of [a, b]) { await h.api.observeReview(r); await h.api.completeReview(r); }
  h.refuse('/events', 422);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);   // a 거절을 남기다 던져도 b 는 들어간다
  t.opts.log = async () => { throw new Error('async log failed'); };
  h.refuse('/events', 500);
  t.advance(61_000);
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 0);   // 거절 뒤 남기려다 비동기로 실패해도 던지지 않는다
});

// 다시 판독을 요청해 서버가 접수한 검수(reviewId·ownerId, relabel_requested 접수)까지 만든다
async function relabelled(h, r) {
  await h.api.observeReview(r);
  await h.api.addReviewFeedback(r, { problem_seconds: [], comment: '다시 나눠 주세요', relabel: true });
  assert.equal(await h.api.flushReview(r), 'sent');
}
const answers = h => events(h).filter(x => x.body.kind === 'followup_satisfaction');

test('보내지 못한 후속 답변은 화면 밖에서 같은 client_event_id로 다시 보낸다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await relabelled(h, r);
  h.refuse('/events', 503);
  await assert.rejects(h.api.sendFollowup(r, 'result-1', 'satisfied'));   // 결과 화면: "답변을 보내지 못했어요"
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 1);
  const sent = answers(h);
  assert.equal(sent.length, 2);
  assert.deepEqual(sent[1].body, sent[0].body);
  assert.deepEqual({ ...sent[1].body, client_event_id: undefined }, { client_event_id: undefined, kind: 'followup_satisfaction', reference_event_id: 'result-1', satisfaction: 'satisfied' });
  const before = h.requests.length;
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0);
  assert.equal(h.requests.length, before);   // 들어간 답변은 다시 묻지도 않는다
});

test('다시 나누기 요청이 첫 단계에서 멈췄으면 나머지만 이어서 같은 ID로 보낸다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await relabelled(h, r);
  h.refuse('/events', 422, 1, body => body.kind === 'relabel_requested');
  await assert.rejects(h.api.requestRepeatRelabel(r, 'result-1', '구간을 다시 나눠 주세요'));   // 불만족 사유는 들어갔고 요청은 거절됐다
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 1);
  const feedback = events(h).filter(x => x.body.kind === 'dissatisfied' && x.body.reference_event_id === 'result-1');
  const requests = events(h).filter(x => x.body.kind === 'relabel_requested' && x.body.reference_event_id === `event-${feedback[0].body.client_event_id}`);
  assert.equal(feedback.length, 1);   // 이미 들어간 불만족 사유는 다시 보내지 않는다
  assert.equal(requests.length, 2); assert.deepEqual(requests[1].body, requests[0].body);
});

test('서버가 거절한 후속 답변도 첫 간격(1분)이 지나야 다시 보낸다', async () => {
  const h = await harness(), r = h.rec(1), t = clock();
  await relabelled(h, r);
  h.refuse('/events', 409, 2);
  await assert.rejects(h.api.sendFollowup(r, 'result-1', 'satisfied'));      // 화면에서 거절 1
  assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0);       // 자동 재전송도 거절 2 → 1분 기다림
  const before = h.requests.length;
  t.advance(30_000); assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 0); assert.equal(h.requests.length, before);
  t.advance(30_000); assert.equal(await h.api.flushPendingReviews(lookup(r), t.opts), 1);
});

test('다른 계정의 후속 답변은 보내지 않고 다른 기록을 막지 않으며, 그 계정으로 돌아오면 간격 없이 보낸다', async () => {
  const h = await harness(), [a, b] = [h.rec(1), h.rec(2)], t = clock();
  await relabelled(h, a); h.refuse('/events', 503); await assert.rejects(h.api.sendFollowup(a, 'result-a', 'satisfied'));      // 계정 owner 의 답변
  h.setOwner('other');
  await relabelled(h, b); h.refuse('/events', 503); await assert.rejects(h.api.sendFollowup(b, 'result-b', 'dissatisfied'));   // 계정 other 의 답변
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);   // 지금은 other: a 는 건너뛰고 b 는 들어간다
  assert.equal(answers(h).filter(x => x.body.reference_event_id === 'result-a').length, 1);   // a 는 처음 거절된 한 번뿐
  assert.equal(answers(h).filter(x => x.body.reference_event_id === 'result-b').length, 2);
  h.setOwner('owner');   // 시계는 그대로
  assert.equal(await h.api.flushPendingReviews(lookup(a, b), t.opts), 1);
  const resent = answers(h).filter(x => x.body.reference_event_id === 'result-a');
  assert.equal(resent.length, 2); assert.deepEqual(resent[1].body, resent[0].body);
});
