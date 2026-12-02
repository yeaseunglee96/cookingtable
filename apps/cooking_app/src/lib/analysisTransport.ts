// Account-bound access to request-service's durable jobs. No token or result is cached here.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Platform } from "react-native";
import { accessToken, renewAfter401 } from "./auth";
import { abortAfter, retryAfter401 } from "./authcore";
import { noAnswer } from "./netfail";
import { tokenSubject } from "./ratingcore";
import type { PointerStore, RequestApi, RequestStatus } from "./durableAnalysis";
import { registerAnalysisNotifications } from "./analysisNotifications";
import { limitError } from "./uploadfail";

export const analysisPointers: PointerStore = AsyncStorage;
const root = () => Platform.OS === "web" ? `${location.origin}/api/v1` : "https://k15e109.p.ssafy.io/api/v1";

/** S15P31E109-968: how long the capabilities answer is waited for. The phone's fetch has no time limit of its own (authcore.ts REFRESH_WAIT_MS says why), and this is the
 *  first question the 분석 screen asks after 단계 나누기 is pressed: an answer that never came left the screen on one picture for minutes. */
export const CAPS_WAIT_MS = 10_000;

/** What the server says about the automatic step split (GET /v1/capabilities): whether it is on, and the longest video it has verified
 *  (`maxS`, seconds; null when it has verified none, which is also what "off" looks like). null when it could not be asked (no login for
 *  this account) or the server answered but not with a usable answer (not ok, not JSON). No answer at all throws: none within `waitMs` (the status 0
 *  error of abortAfter), or a connection that fails at once (a TypeError, or Expo's "fetch failed": netfail.noAnswer). uploadfail.failView shows both as
 *  인터넷 연결이 끊겼어요. Both used to be null here (S15P31E109-968 made the wait that never ends throw, S15P31E109-976 the connection that fails at once),
 *  which the 분석 screen showed as "자동 단계 나누기가 꺼져 있어요" with no 다시 시도. */
export type RecipeCaps = { available: boolean; maxS: number | null };
export async function recipeStepsCaps(owner: string, waitMs = CAPS_WAIT_MS): Promise<RecipeCaps | null> {
  const token = await accessToken();
  if (!token || tokenSubject(token) !== owner) return null;
  try {
    // the whole exchange (the request and reading its body) is inside the limit; a request that was not ok or an account that changed answers undefined
    const answer = await abortAfter(waitMs, async (signal) => {
      const response = await fetch(`${root()}/capabilities`, { headers: { Authorization: `Bearer ${token}` }, signal });
      if (!response.ok || tokenSubject(await accessToken()) !== owner) return undefined;
      return { caps: await response.json() };
    });
    if (!answer || tokenSubject(await accessToken()) !== owner) return null;
    const max = answer.caps?.recipe_steps_verified_max_duration_s;
    return { available: answer.caps?.recipe_steps_available === true, maxS: typeof max === "number" && max > 0 ? max : null };
  } catch (e) {
    // no answer at all (abortAfter's "no answer in time", or a fetch that failed at once) is a lost connection and is thrown on; a body that is not JSON or any
    // other failure keeps answering null: the server did answer (or there was nothing to ask), so "not available" is what is known
    if (noAnswer(e)) throw e;
    return null;
  }
}

/**
 * Can the server split a video of `minimumDurationSeconds` automatically? false when it cannot be asked or the split is off.
 * S15P31E109-906: when it is on but has verified only shorter videos, this says so as what it is (the same "자동 단계 나누기는 N분 이하만
 * 받아요" the upload's own check gives), by throwing the limit error before the video is copied, saved or sent. It used to answer false,
 * which the 분석 screen showed as "자동 단계 나누기가 꺼져 있어요" for a video that was only too long.
 * S15P31E109-968, -976: no answer at all (none within `waitMs`, or a connection that fails at once) throws recipeStepsCaps' error instead of answering false (see there).
 */
export async function recipeStepsAvailable(owner: string, minimumDurationSeconds = 600, waitMs = CAPS_WAIT_MS): Promise<boolean> {
  const caps = await recipeStepsCaps(owner, waitMs);
  if (!caps || !caps.available || caps.maxS === null) return false;
  if (caps.maxS < minimumDurationSeconds) throw limitError([{ kind: "length", limit: caps.maxS, actual: minimumDurationSeconds, analysis: true }]);
  return true;
}

async function request(path: string, owner: string, init: RequestInit = {}): Promise<RequestStatus> {
  const firstToken = await accessToken();
  if (!firstToken || tokenSubject(firstToken) !== owner) throw new Error("원래 계정으로 다시 로그인해 주세요");
  const send = (token: string | null) => fetch(root() + path, {
    ...init,
    headers: { ...(init.body ? { "Content-Type": "application/json" } : {}), ...((init.headers as Record<string, string>) || {}), Authorization: `Bearer ${token}` },
  });
  const first = await send(firstToken);
  const retried = await retryAfter401(first, firstToken, async () => {
    const renewed = await renewAfter401();
    return tokenSubject(renewed) === owner ? renewed : null;
  }, send);
  // A result arriving after logout/account switch must never be displayed or persisted.
  if (tokenSubject(await accessToken()) !== owner) throw new Error("계정이 바뀌었어요. 다시 확인해 주세요");
  if (!retried.res.ok) throw Object.assign(new Error(`분석 서버 오류(${retried.res.status})`), { status: retried.res.status });
  const body = await retried.res.json();
  if (tokenSubject(await accessToken()) !== owner) throw new Error("계정이 바뀌었어요. 다시 확인해 주세요");
  return body as RequestStatus;
}

export function requestApi(owner: string): RequestApi & { retry: (requestId: string, actionKey: string) => Promise<RequestStatus> } {
  return {
    create: async (inputRef, idempotencyKey, recordClientId) => {
      // A quick completion only reaches devices registered before the job is created.
      // Permission is asked on the explicit submit screen; recovery never prompts again.
      await Promise.race([registerAnalysisNotifications(false), new Promise(resolve => setTimeout(resolve, 5000))]).catch(() => {});
      return request("/requests", owner, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ input_ref: inputRef, result_kind: "recipe-steps-v1", record_client_id: recordClientId }) });
    },
    status: requestId => request(`/requests/${encodeURIComponent(requestId)}`, owner),
    retry: (requestId, actionKey) => request(`/requests/${encodeURIComponent(requestId)}/retry`, owner, { method: "POST", headers: { "Idempotency-Key": actionKey } }),
  };
}
