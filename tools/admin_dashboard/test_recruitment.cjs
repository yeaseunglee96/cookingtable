const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

async function runCase(apiStatus, body, routes = {}) {
  const requests = [];
  const content = { innerHTML: '' };
  const root = { querySelector: (selector) => selector === '#recruitment-content' ? content : null, addEventListener() {}, removeEventListener() {} };
  const main = { querySelector: () => root };
  const window = { confirm: () => true };
  const fetch = async (url, options) => {
    requests.push({ url, options });
    const status = routes[url] ?? apiStatus;
    return { status, ok: status === 200, json: async () => (url === '/api/auth/token/refresh' ? { access_token: 'fixture-token' } : body) };
  };
  vm.runInNewContext(fs.readFileSync(__dirname + '/recruitment.js', 'utf8'), { window, fetch, AbortController, Date, Number, String, Array, JSON, encodeURIComponent, Error });
  const dispose = window.RecruitmentView.bind(main);
  for (let i = 0; i < 8 && content.innerHTML.includes('읽고 있습니다'); i++) await new Promise((resolve) => setImmediate(resolve));
  const result = { markup: content.innerHTML, requests };
  dispose();
  return result;
}

(async () => {
  const denied = await runCase(403, {});
  assert.match(denied.markup, /대시보드 인증 연결을 확인/);
  assert.doesNotMatch(denied.markup, /010-1234/);
  assert.equal(denied.requests.length, 1);
  assert.equal(denied.requests[0].url, '/admin/api/participation');
  assert.equal(denied.requests[0].options.headers.Authorization, undefined);

  const campaignId = 'ssafy-20261113-online';
  const registrations = [{ id: 'other', campaign_id: campaignId, user_id: 'other', name: '합성 참여자', phone: '010-1234-5678', email: 'fixture@example.com', planned_video_count: 1, linked_count: 1 }];
  registrations.push(...Array.from({ length: 5 }, (_, i) => ({ id: `selected-${i}`, campaign_id: campaignId, user_id: `user-${i}`, name: null, phone: null, email: null, planned_video_count: 2, linked_count: 1, selected_at: '2026-11-12T00:00:00Z' })));
  registrations.push({ id: 'other-campaign', campaign_id: 'older', user_id: 'older', name: '다른 모집 참여자', phone: '010-9999-9999', email: 'older@example.com', planned_video_count: 3, linked_count: 0, selected_at: '2026-11-12T00:00:00Z' });
  const allowed = await runCase(200, { campaigns: [{ campaign_id: 'older', capacity: 90, reserved_count: 3, remaining_count: 87 }, { campaign_id: campaignId, capacity: 90, reserved_count: 11, remaining_count: 79 }], registrations, records: [], ratings: [{ registration_id: 'other', record_id: 'video-1', rating_id: 'rating-1', segment_score: 5, label_score: 4, edits: [] }], reviews: [] });
  assert.match(allowed.markup, /남은 영상/);
  assert.match(allowed.markup, /79편/);
  assert.match(allowed.markup, /010-1234-5678/);
  assert.doesNotMatch(allowed.markup, /010-9999-9999/);
  assert.match(allowed.markup, /5 \/ 5명/);
  assert.match(allowed.markup, /data-recruitment-select="other" disabled/);
  assert.equal(allowed.requests[0].options.cache, 'no-store');
  assert.equal(allowed.requests.length, 1);
  assert.equal(allowed.requests[0].options.credentials, 'same-origin');
  const unavailable = await runCase(503, {});
  assert.match(unavailable.markup, /모집 현황을 읽지 못했습니다/);
  assert.doesNotMatch(unavailable.markup, /010-1234/);
  // 이행 기간: 프록시가 아직 없으면(404) 예전 앱 운영자 로그인 경로로 한 번 더 읽는다
  const legacy = await runCase(200, { campaigns: [], registrations: [] }, { '/admin/api/participation': 404 });
  assert.deepEqual(legacy.requests.map((r) => r.url), ['/admin/api/participation', '/api/auth/token/refresh', '/api/app/v1/admin/participation']);
  assert.equal(legacy.requests[2].options.headers.Authorization, 'Bearer fixture-token');
  // 프록시가 있으면 401·403에서 예전 경로로 넘어가지 않는다(인증 우회 금지)
  const refused = await runCase(403, {}, {});
  assert.equal(refused.requests.length, 1);
  const neither = await runCase(503, {}, { '/api/auth/token/refresh': 401 });
  assert.match(neither.markup, /아직 준비되지 않았습니다\(응답 503\)/);
  console.log('참여 모집 관리자 화면: 권한 거부, 예약 현황, 우수 5명 상한 통과');
})().catch((error) => { console.error(error); process.exitCode = 1; });
