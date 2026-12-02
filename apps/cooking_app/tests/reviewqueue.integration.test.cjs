const { test } = require('node:test');
const assert = require('node:assert/strict');
const esbuild = require('esbuild');
const Module = require('node:module');
const path = require('node:path');

async function harness() {
  const values = new Map(), requests = [], revisions = new Map();
  let id = 0, owner = 'owner', failRevisionAt = 0, loseFirst = false, revisionCalls = 0, failWrite = false, capability = 1, timestampCapability = 1;
  global.__reviewMock = {
    storage: { getItem: async k => values.get(k) ?? null, setItem: async (k,v) => { if (failWrite) throw Error("저장 실패"); values.set(k,v); } },
    uuid: () => `00000000-0000-4000-8000-${String(++id).padStart(12,'0')}`,
    call: async (url, opts = {}) => {
      const body = opts.body ? JSON.parse(opts.body) : null; requests.push({url, body});
      if (url === '/me') return { user_id: owner };
      if (url.endsWith('/draft')) return {};
      if (url.endsWith('/reviews')) return { review_id: `server-review-${body.client_review_id}` };
      if (url.endsWith('/revisions')) {
        revisionCalls++;
        const key = body.client_revision_id;
        if (!revisions.has(key)) revisions.set(key, `server-revision-${key}`);
        if (loseFirst && revisionCalls === 1) throw Error('응답 유실');
        if (failRevisionAt === revisionCalls) throw Error('연결 실패');
        return { review_revision_id: revisions.get(key) };
      }
      if (url.includes('/events')) return { event_id: 'event-1' };
      if (url.includes('/reviews/')) return { revision_audit_version: capability, timestamp_audit_version: timestampCapability, events: [] };
      throw Error(`예상하지 못한 요청 ${url}`);
    }
  };
  const mocks = {
    '@react-native-async-storage/async-storage': 'export default globalThis.__reviewMock.storage',
    'expo-crypto': 'export const randomUUID = () => globalThis.__reviewMock.uuid()',
    'react-native': 'export const Platform = { OS: "web" }',
    './appsvc': 'export const call = (...args) => globalThis.__reviewMock.call(...args)',
    './readtrail': 'export const draftBody = () => ({})',
    './chunksource': 'export const fileSource = () => { throw Error("unused") }',
    './chunkcore': 'export const hashSource = () => { throw Error("unused") }',
    './reviewdecision': 'export const sourceRecovery = () => "ok"',
  };
  const built = await esbuild.build({entryPoints:[path.resolve('src/lib/reviewqueue.ts')], bundle:true, platform:'node', format:'cjs', write:false,
    plugins:[{name:'mocks',setup(build){build.onResolve({filter:/.*/}, args => mocks[args.path] ? {path:args.path,namespace:'mock'} : null);build.onLoad({filter:/.*/,namespace:'mock'}, args => ({contents:mocks[args.path],loader:'js'}));}}]});
  const mod = new Module(path.resolve('reviewqueue-test.cjs'), module); mod.filename = path.resolve('reviewqueue-test.cjs'); mod.paths = module.paths; mod._compile(built.outputFiles[0].text, mod.filename);
  const step = {label:'썰기', start:0, end:10};
  const r = {id:'rec-1', readId:'read-1', origin:'read', duration:10, steps:[step], firstSteps:[step]};
  return { api:mod.exports, r, requests, revisions, setOwner:v=>owner=v, failAt:v=>failRevisionAt=v, lose:()=>loseFirst=true, setFailWrite:v=>failWrite=v, setCapability:v=>capability=v, setTimestampCapability:v=>timestampCapability=v };
}
async function change(h, before, label) {
 const after = before.map((x,i) => i ? x : {...x,label});
 await h.api.recordReviewChange(h.r,before,after,'label_change'); h.r.steps=after; return after;
}
test('오프라인 연속 확인은 이전 완료 뒤 후속 검수의 부모를 연결한다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); let st=h.r.steps;
 st=await change(h,st,'자르기'); await h.api.completeReview(h.r);
 st=await change(h,st,'다지기'); await h.api.completeReview(h.r);
 assert.equal(await h.api.flushReview(h.r),'sent');
 const rev=h.requests.filter(x=>x.url.endsWith('/revisions'));
 assert.equal(rev.length,2); assert.equal(rev[1].body.parent_revision_id, `server-revision-${rev[0].body.client_revision_id}`);
 const reviews=h.requests.filter(x=>x.url.endsWith('/reviews'));
 assert.equal(reviews[1].body.previous_review_id,`server-review-${reviews[0].body.client_review_id}`);
});
test('서버 접수 후 응답 유실은 같은 revision 식별자로 재전송한다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); await change(h,h.r.steps,'자르기'); await h.api.completeReview(h.r); h.lose();
 await assert.rejects(h.api.flushReview(h.r)); assert.equal(await h.api.flushReview(h.r),'sent');
 const rev=h.requests.filter(x=>x.url.endsWith('/revisions')); assert.equal(rev.length,2); assert.deepEqual(rev[0].body,rev[1].body); assert.equal(h.revisions.size,1);
});
test('계정이 바뀌면 이전 계정의 대기 수정은 보내지 않는다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); await change(h,h.r.steps,'자르기'); await h.api.completeReview(h.r); h.failAt(1);
 await assert.rejects(h.api.flushReview(h.r)); h.setOwner('other'); const before=h.requests.length;
 assert.equal(await h.api.flushReview(h.r),'local'); assert.deepEqual(h.requests.slice(before).map(x=>x.url),['/me']);
});
test('101건 중 두 번째 revision 실패 후 첫 번째를 재생성하지 않는다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); let st=h.r.steps;
 for(let i=0;i<101;i++) st=await change(h,st,`단계 ${i}`);
 await h.api.completeReview(h.r); h.failAt(2); await assert.rejects(h.api.flushReview(h.r)); h.failAt(0);
 assert.equal(await h.api.flushReview(h.r),'sent');
 const rev=h.requests.filter(x=>x.url.endsWith('/revisions')); assert.deepEqual(rev.map(x=>x.body.changes.length),[100,1,1]);
 assert.deepEqual(rev[1].body,rev[2].body); assert.equal(rev[1].body.parent_revision_id,`server-revision-${rev[0].body.client_revision_id}`);
});

test('구서버에서는 상세 이력을 전송하지 않고 기기에 남긴다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); await change(h,h.r.steps,'자르기'); await h.api.completeReview(h.r); h.setCapability(undefined);
 assert.equal(await h.api.flushReview(h.r),'local');
 assert.equal(h.requests.filter(x=>x.url.endsWith('/revisions')).length,0);
 assert.equal((await h.api.recoverReviewDraft(h.r)).conflict,false);
});
test('저널 저장 후 초안 반영 전 종료하면 다음 진입에서 복구한다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const before=h.r.steps; await change(h,before,'자르기');
 const recovered=await h.api.recoverReviewDraft({...h.r, steps:before});
 assert.equal(recovered.conflict,false); assert.equal(recovered.steps[0].label,'자르기');
 const conflict=await h.api.recoverReviewDraft({...h.r,steps:[{...before[0],label:'다른 값'}]});
 assert.equal(conflict.conflict,true);
});
test('저널 저장 실패는 수정 성공으로 반환하지 않는다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); h.setFailWrite(true);
 await assert.rejects(h.api.recordReviewChange(h.r,h.r.steps,[{...h.r.steps[0],label:'자르기'}],'label_change'));
 h.setFailWrite(false); assert.equal((await h.api.recoverReviewDraft(h.r)).steps[0].label,'썰기');
});

test('조작 시각을 보존하지 못하는 서버에는 새 이력을 전송하지 않는다', async () => {
 const h=await harness();await h.api.observeReview(h.r);await change(h,h.r.steps,'다지기');await h.api.completeReview(h.r);h.setTimestampCapability(undefined);
 assert.equal(await h.api.flushReview(h.r),'local');assert.equal(h.requests.filter(x=>x.url.endsWith('/revisions')).length,0);
 h.setTimestampCapability(1);assert.equal(await h.api.flushReview(h.r),'sent');const revision=h.requests.find(x=>x.url.endsWith('/revisions'));
 assert.ok(Number.isFinite(Date.parse(revision.body.changes[0].client_changed_at)));assert.deepEqual(revision.body.changes[0].before,[{label:'썰기',start_s:0,end_s:10}]);
});

// ---- 되돌리기 (S15P31E109-760): taking changes back out of the journal after an undo ----
test('되돌리기: 마지막 변경을 저널에서 빼도 이력이 이어지고, 이어서 고치고 보낼 수 있다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps;
 const s1=await change(h,s0,'자르기'); const s2=await change(h,s1,'다지기');
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s1,after:s2}]),true);
 h.r.steps=s1;                                                   // the screen shows the list it had after the first change
 const recovered=await h.api.recoverReviewDraft(h.r); assert.equal(recovered.conflict,false); assert.equal(recovered.steps[0].label,'자르기');
 const s3=await change(h,s1,'썰기2');                            // the journal goes on from the list on screen: no "편집 이력이 이어지지 않아요"
 await h.api.completeReview(h.r); assert.equal(await h.api.flushReview(h.r),'sent');
 const rev=h.requests.filter(x=>x.url.endsWith('/revisions'));
 assert.equal(rev.length,1); assert.deepEqual(rev[0].body.changes.map(c=>c.after[0].label),['자르기','썰기2']);
 assert.deepEqual(rev[0].body.steps,[{label:'썰기2',start_s:0,end_s:10}]); assert.ok(s3);
});
test('되돌리기: 이어 붙인 여러 변경은 순서대로 한꺼번에 뺀다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps;
 const s1=await change(h,s0,'a'); const s2=await change(h,s1,'b'); const s3=await change(h,s2,'c');
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s0,after:s1},{before:s1,after:s2},{before:s2,after:s3}]),true);
 h.r.steps=s0; const r=await h.api.recoverReviewDraft(h.r); assert.equal(r.conflict,false); assert.equal(r.steps[0].label,'썰기');
 await change(h,s0,'새로');                                      // an empty journal accepts a first change again
 await h.api.completeReview(h.r); assert.equal(await h.api.flushReview(h.r),'sent');
 assert.equal(h.requests.filter(x=>x.url.endsWith('/revisions'))[0].body.changes.length,1);
});
test('되돌리기: 저널 끝이 같은 변경이 아니면 아무것도 빼지 않고 false', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps; const s1=await change(h,s0,'a'); const s2=await change(h,s1,'b');
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s0,after:s1}]),false);                          // not the last one
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s1,after:[{...s2[0],label:'다름'}]}]),false);   // the last one, but not these steps
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s0,after:s1},{before:s1,after:s2},{before:s0,after:s1}]),false);   // more than there are
 h.r.steps=s2; const r=await h.api.recoverReviewDraft(h.r); assert.equal(r.conflict,false); assert.equal(r.steps[0].label,'b');
});
test('되돌리기: 이미 확인을 마친(완료) 검수에서는 빼지 않는다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps; const s1=await change(h,s0,'a');
 await h.api.completeReview(h.r);
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s0,after:s1}]),false);
 assert.equal(await h.api.flushReview(h.r),'sent');            // the completed review still goes out as it was
 assert.deepEqual(h.requests.filter(x=>x.url.endsWith('/revisions'))[0].body.changes.map(c=>c.after[0].label),['a']);
});
test('되돌리기: 확인을 마친 뒤 새로 고친 변경은 새 검수에서 뺄 수 있다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps; const s1=await change(h,s0,'a'); await h.api.completeReview(h.r);
 const s2=await change(h,s1,'b');                                // starts a follow-up review
 assert.equal(await h.api.retractReviewChanges(h.r,[{before:s1,after:s2}]),true);
 h.r.steps=s1; assert.equal((await h.api.recoverReviewDraft(h.r)).conflict,false);
 assert.equal(await h.api.flushReview(h.r),'sent');            // the first review goes out; the follow-up has nothing to send
 assert.deepEqual(h.requests.filter(x=>x.url.endsWith('/revisions'))[0].body.changes.map(c=>c.after[0].label),['a']);
});
test('되돌리기: 자동 판독이 아닌 초안과 빈 목록은 저널을 건드리지 않고 true', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps; const s1=await change(h,s0,'a');
 assert.equal(await h.api.retractReviewChanges({...h.r,origin:'manual'},[{before:s0,after:s1}]),true);
 assert.equal(await h.api.retractReviewChanges({...h.r,sample:true},[{before:s0,after:s1}]),true);
 assert.equal(await h.api.retractReviewChanges(h.r,[]),true);
 h.r.steps=s1; assert.equal((await h.api.recoverReviewDraft(h.r)).steps[0].label,'a');     // the journal still holds the change
});
test('되돌리기: 저널 저장이 실패하면 예외로 알리고 이력은 그대로다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps; const s1=await change(h,s0,'a');
 h.setFailWrite(true); await assert.rejects(h.api.retractReviewChanges(h.r,[{before:s0,after:s1}])); h.setFailWrite(false);
 h.r.steps=s1; assert.equal((await h.api.recoverReviewDraft(h.r)).steps[0].label,'a');
});

// ---- S15P31E109-882: a draft that differs from the saved edit history takes its steps from the history instead of waiting for an operator ----
test('초안이 저널과 다르면(서버 결과를 다시 연 경우) 저널의 마지막 단계로 맞추고 저널은 그대로 둔다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); const s0=h.r.steps;
 assert.equal(await h.api.journalSteps(h.r),null);                  // nothing edited yet: nothing to follow
 const s1=await change(h,s0,'자르기'); const s2=await change(h,s1,'다지기');
 // the result is opened again from the server: the draft is the server's first steps, two edits behind the journal
 const fresh={...h.r,steps:[{...s0[0]}]};
 const recovered=await h.api.recoverReviewDraft(fresh); assert.equal(recovered.conflict,true);   // the old answer is unchanged; the screen decides what to do
 const saved=await h.api.journalSteps(fresh);
 assert.deepEqual(saved.map(x=>[x.label,x.start,x.end]),[['다지기',0,10]]);
 assert.equal(saved[0].edited,true); assert.equal(saved[0].confirmed,false);
 // with those steps there is no conflict any more, and the person can go on editing: the journal still chains
 const again={...h.r,steps:saved}; assert.equal((await h.api.recoverReviewDraft(again)).conflict,false);
 const s3=saved.map((x,i)=>i?x:{...x,label:'썰기2'});
 await h.api.recordReviewChange(again,saved,s3,'label_change');
 await h.api.completeReview({...again,steps:s3}); assert.equal(await h.api.flushReview({...again,steps:s3}),'sent');
 const rev=h.requests.filter(x=>x.url.endsWith('/revisions'));
 assert.deepEqual(rev[0].body.changes.map(c=>c.after[0].label),['자르기','다지기','썰기2']);   // nothing of the history was dropped
 assert.ok(s2);
});
test('저널이 비었거나 다른 결과의 것이면 맞출 단계가 없다', async () => {
 const h=await harness(); await h.api.observeReview(h.r); await change(h,h.r.steps,'자르기');
 assert.equal(await h.api.journalSteps({...h.r,readId:'other-read'}),null);
 assert.equal(await h.api.journalSteps({...h.r,id:'other-record'}),null);
});
