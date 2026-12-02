// S15P31E109-882: what the person is told when sending the original video stops (QA 11/16: "실패 안내 없음", "최대 파일 크기 정책 확인")
import assert from "node:assert/strict";
import { test } from "node:test";
import { LIMITS } from "../src/lib/limits";
import { deviceError, failView, limitError } from "../src/lib/uploadfail";

const status = (n: number, code?: string) => Object.assign(new Error(`HTTP ${n}`), { status: n, ...(code ? { code } : {}) });
const GB = 1073741824, MB = 1048576;

test("no connection: the phone's fetch errors, an aborted request and the app's own time limits all say the connection was lost", () => {
  for (const e of [new TypeError("Network request failed"), new Error("fetch failed: connect ETIMEDOUT"), Object.assign(new Error("network"), { status: 0 }),
    Object.assign(new Error("The operation was aborted"), { name: "AbortError" }), new Error("연결 시간이 지났어요. 다시 확인해 주세요"), new Error("서버에 연결할 수 없어요"),
    new Error("응답을 확인하지 못했어요. 다시 확인해 주세요")]) {
    const v = failView(e);
    assert.equal(v.kind, "network", String(e));
    assert.equal(v.title, "인터넷 연결이 끊겼어요");
    assert.equal(v.retry, true);
    assert.match(v.why, /이어서 올려요/, "says that what is already up is kept");
  }
});

test("login: a 401, a lost login and an account that changed", () => {
  for (const e of [status(401), new Error("로그인 후 다시 시도해 주세요"), new Error("계정이 바뀌었어요. 원래 계정으로 다시 로그인해 주세요"), new Error("계정을 확인하지 못했어요. 다시 확인해 주세요")]) {
    const v = failView(e);
    assert.equal(v.kind, "login", String(e));
    assert.equal(v.title, "로그인이 필요해요");
    assert.equal(v.retry, true);
  }
});

test("the same 413 is two different things, and the one about the video's size states the limit", () => {
  const big = failView(status(413, "media_too_large"));
  assert.equal(big.kind, "too_large");
  assert.equal(big.retry, false);
  assert.match(big.why, new RegExp(`${LIMITS.bytes / GB}GB 이하`), "the limit of the server, in GB");
  const quota = failView(status(413, "media_retained_quota"));
  assert.equal(quota.kind, "quota");
  assert.equal(quota.retry, true);
  assert.match(quota.title, /보관 공간/);
  // a 413 with no code (an old server, a proxy): the limit and the video's own size are both said
  const bare = failView(status(413), { bytes: 5 * GB });
  assert.equal(bare.kind, "too_large");
  assert.match(bare.why, /4GB 이하/);
  assert.match(bare.why, /이 영상은 5GB/);
});

test("a recording over the limits is told with the limit and its own numbers", () => {
  const size = failView(limitError([{ kind: "size", limit: 4 * GB, actual: 5.5 * GB }]));
  assert.deepEqual([size.kind, size.title, size.retry], ["too_large", "영상이 너무 커요", false]);
  assert.match(size.why, /4GB 이하예요/);
  assert.match(size.why, /5\.5GB/);
  const len = failView(limitError([{ kind: "length", limit: 3600, actual: 4500 }]));
  assert.equal(len.title, "영상이 너무 길어요");
  assert.match(len.why, /60분 이하예요/);
  assert.match(len.why, /75분/);
  const analysis = failView(limitError([{ kind: "length", limit: 1290, actual: 1500, analysis: true }]));
  assert.match(analysis.why, /자동으로 단계를 나눌 수 있는 영상은 21\.5분 이하/);
  const type = failView(limitError([{ kind: "type", type: "video/webm" }]));
  assert.equal(type.kind, "refused");
  assert.match(type.why, /WEBM/);
  assert.equal(limitError([{ kind: "size", limit: 4 * GB, actual: 5 * GB }]).message, "보낼 수 없어요: 4GB 이하만 받아요(이 영상 5GB)", "the message of the thrown error keeps the old form");
});

test("busy, broken and refused servers each get their own line, and the ones that can be tried again say that the upload goes on", () => {
  for (const n of [429, 502, 503, 504]) { const v = failView(status(n)); assert.equal(v.kind, "busy", String(n)); assert.equal(v.retry, true); }
  assert.equal(failView(status(500)).kind, "server");
  assert.equal(failView(status(500)).retry, true);
  assert.equal(failView(status(507, "input_storage_full")).kind, "server");
  assert.equal(failView(status(429, "media_capacity_busy")).kind, "busy");
  for (const e of [status(422), status(415), status(422, "unsupported_media_content"), status(422, "video_stream_required"), status(422, "media_probe_failed")]) {
    const v = failView(e);
    assert.equal(v.kind, "refused");
    assert.equal(v.retry, false, "another video has to be chosen");
    assert.match(v.title, /읽지 못했어요/);
  }
  assert.equal(failView(status(422, "media_limit_exceeded")).kind, "too_large");
  for (const e of [status(410), status(410, "upload_expired"), status(404, "upload_expired")]) {
    const v = failView(e);
    assert.equal(v.title, "올린 지 오래되어 만료됐어요", String(e));
    assert.equal(v.retry, true);
  }
  assert.equal(failView(status(409, "part_conflict")).kind, "server");
  assert.equal(failView(status(403)).kind, "refused");
});

test("the phone could not read or keep the video: another video has to be chosen", () => {
  for (const e of [deviceError("영상을 이 휴대폰에 보관하지 못했어요"), new Error("ENOSPC: no space left on device"), new Error("Failed to copy file")]) {
    const v = failView(e);
    assert.equal(v.kind, "device", String(e));
    assert.equal(v.retry, false);
    assert.match(v.why, /저장 공간/);
  }
});

test("anything else is said in Korean, never with an English message or a status code", () => {
  const all = [new Error("boom"), status(418), new Error("분석 서버를 확인하지 못했어요"), new Error("현재 서버에서 이 길이의 27B 분석을 시작할 수 없어요"), new Error("원본 영상 확인 결과가 달라요"),
    undefined, null, "text", { status: "x" }, status(0), status(500, "service_error")];
  for (const e of all) {
    const v = failView(e);
    assert.match(v.title, /^[가-힣 ]+$/, JSON.stringify(e));
    assert.ok(/[가-힣]/.test(v.why), JSON.stringify(e));
    assert.ok(!/HTTP|\b[45]\d\d\b|undefined|\[object/.test(`${v.title} ${v.why}`), JSON.stringify(e));
    assert.ok(["network", "login", "too_large", "quota", "busy", "server", "refused", "device", "other"].includes(v.kind));
  }
  assert.equal(failView(new Error("boom")).kind, "other");
  assert.equal(failView(new Error("분석 서버를 확인하지 못했어요")).kind, "server");
  assert.equal(failView(status(418)).kind, "refused");
});

test("the limit the server advertised is the one that is told", () => {
  const was = LIMITS.bytes;
  try {
    LIMITS.bytes = 400 * MB;
    assert.match(failView(status(413, "media_too_large")).why, /400MB 이하/);
  } finally { LIMITS.bytes = was; }
});

// S15P31E109-869: pieces that do not make the declared file cannot be patched; the screen says it starts over (upload.ts empties the server's pieces)
import { isIntegrityFailure } from "../src/lib/uploadfail";
test("a fingerprint mismatch starts over instead of going on from the same pieces", () => {
  for (const code of ["input_integrity_error", "part_sha256_mismatch", "part_size_mismatch", "part_conflict"]) {
    const e = Object.assign(new Error("x"), { status: 409, code });
    assert.equal(isIntegrityFailure(e), true, code);
    const v = failView(e);
    assert.equal(v.fresh, true, code);
    assert.equal(v.retry, true, code);
    assert.match(v.why, /처음부터 올려요/);
    assert.doesNotMatch(v.why, /멈춘 곳부터/);
  }
  assert.equal(isIntegrityFailure(Object.assign(new Error("x"), { status: 503, code: "media_capacity_busy" })), false);
  assert.equal(isIntegrityFailure(null), false);
  assert.equal(failView(Object.assign(new Error("x"), { status: 503 })).fresh, undefined);
});
