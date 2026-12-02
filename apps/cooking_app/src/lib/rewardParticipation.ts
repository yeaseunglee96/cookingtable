import { Platform } from "react-native";
import { svcConfig } from "./appsvc";
import { accessToken } from "./auth";
import type { RewardSubmitted } from "./cashpoints";

type Dependencies = {
  token: () => Promise<string | null>;
  campaign: (token: string) => Promise<{ id: string; consent_basis?: string } | null>;
  submit: (token: string, recordId: string, campaignId: string) => Promise<RewardSubmitted>;
};

// 모집 정책만 확인하며 개인 동의 여부를 기록하거나 추정하지 않는다.
export async function checkParticipationAndSubmit(recordId: string, campaignId: string, deps: Dependencies): Promise<RewardSubmitted> {
  const token = await deps.token();
  if (!token) throw new Error("account");
  const campaign = await deps.campaign(token);
  if (token !== await deps.token()) throw new Error("account");
  if (!campaign || campaign.id !== campaignId || campaign.consent_basis !== "recruitment_only") throw new Error("campaign_unavailable");
  return deps.submit(token, recordId, campaignId);
}

type SubmissionHooks = { beforeSubmit?: (expired: () => boolean) => Promise<void>; check?: () => void; onStarted?: () => void; onUnsent?: () => Promise<void> };
// 정책 확인부터 신청까지 같은 계정 토큰을 사용하며, 시작 여부를 호출자에게 남긴다.
export async function applyWithParticipation(recordId: string, campaignId: string, timeoutMs = 10000, expectedOwnerId?: string, hooks: SubmissionHooks = {}): Promise<RewardSubmitted> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const ensureActive = () => { if (controller.signal.aborted) throw new Error("timeout"); };
  let started = false;
  const work = async (): Promise<RewardSubmitted> => {
    try {
    const cfg = await svcConfig();
    ensureActive();
    if (!cfg.enabled) throw new Error("service disabled");
    const base = cfg.base ? cfg.base.replace(/\/+$/, "") : Platform.OS === "web" ? `${location.origin}/api/app/v1` : "https://k15e109.p.ssafy.io/api/app/v1";
    async function request(token: string, path: string, init: RequestInit = {}) {
      ensureActive();
      const response = await fetch(base + path, { ...init, signal: controller.signal, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` } });
      if (!response.ok) {
        let code: string | undefined;
        try { code = (await response.json())?.error; } catch { /* 서버가 JSON을 보내지 않음 */ }
        ensureActive();
        throw Object.assign(new Error("service error"), { status: response.status, code });
      }
      const body = await response.json();
      ensureActive();
      return body;
    }
    return await checkParticipationAndSubmit(recordId, campaignId, {
      token: async () => { const token = await accessToken(); ensureActive(); return token; },
      campaign: async token => {
        if (expectedOwnerId && (await request(token, "/me")).user_id !== expectedOwnerId) throw new Error("원래 계정으로 다시 확인해 주세요");
        return (await request(token, "/rewards/me")).campaign;
      },
      submit: async (token, clientId, id) => {
        if (hooks.beforeSubmit) await hooks.beforeSubmit(() => controller.signal.aborted);
        ensureActive(); hooks.check?.();
        const current = await accessToken(); ensureActive(); hooks.check?.();
        if(current !== token) throw new Error("원래 계정으로 다시 확인해 주세요");
        started = true; hooks.onStarted?.();
        return request(token, "/rewards/submissions", { method: "POST", body: JSON.stringify({ client_id: clientId, campaign_id: id }) });
      },
    });
    } finally { if (!started && hooks.onUnsent) await hooks.onUnsent(); }
  };
  try {
    return await Promise.race([work(), new Promise<never>((_, reject) => {
      timer = setTimeout(() => { controller.abort(); reject(new Error("timeout")); }, timeoutMs);
    })]);
  } finally { if (timer) clearTimeout(timer); }
}

// v2 재전송은 같은 신청을 다시 보내는 동작이다. 서버에 최초 요청이 없으면 신청이 새로 생성될 수 있다.
export async function submitRewardV2(recordId: string, campaignId: string, submissionId: string, ownerId: string, replay: boolean, expected: { requestId: string; stepRevision: number }, hooks: SubmissionHooks = {}, timeoutMs = 10000): Promise<RewardSubmitted> {
  const controller = new AbortController();
  let started = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const check = () => { if (controller.signal.aborted) throw new Error("timeout"); hooks.check?.(); };
  const work = async () => {
    try {
      const cfg = await svcConfig(); check();
      if (!cfg.enabled) throw new Error("service disabled");
      const base = cfg.base ? cfg.base.replace(/\/+$/, "") : Platform.OS === "web" ? `${location.origin}/api/app/v1` : "https://k15e109.p.ssafy.io/api/app/v1";
      const token = await accessToken(); check();
      if (!token) throw new Error("account");
      const request = async (path: string, init: RequestInit = {}) => {
        check(); const response = await fetch(base + path, { ...init, signal: controller.signal, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` } });
        const body = await response.json(); check();
        if (!response.ok) throw Object.assign(new Error("service error"), {status: response.status, code: body?.error});
        return body;
      };
      if ((await request("/me")).user_id !== ownerId) throw new Error("원래 계정으로 다시 확인해 주세요");
      const info = await request("/rewards/me");
      if (info.submission_idempotency !== "v2") throw new Error("신청 재확인을 지원하지 않아요. 내역을 확인해 주세요.");
      if (!expected.requestId || !Number.isInteger(expected.stepRevision) || expected.stepRevision < 1) throw new Error("신청할 원본을 확인할 수 없어요. 기록을 확인해 주세요.");
      if (!replay && (!info.campaign || info.campaign.id !== campaignId || info.campaign.consent_basis !== "recruitment_only")) throw new Error("campaign_unavailable");
      if (hooks.beforeSubmit) await hooks.beforeSubmit(() => controller.signal.aborted);
      check(); if (await accessToken() !== token) throw new Error("원래 계정으로 다시 확인해 주세요"); check();
      started = true; hooks.onStarted?.();
      return await request("/rewards/submissions", {method:"POST", body:JSON.stringify({client_id:recordId,campaign_id:campaignId,submission_id:submissionId,submission_contract:"v2",expected_request_id:expected.requestId,expected_step_revision:expected.stepRevision})}) as RewardSubmitted;
    } finally { if (!started && hooks.onUnsent) await hooks.onUnsent(); }
  };
  try { return await Promise.race([work(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(new Error("timeout"));},timeoutMs);})]); }
  finally { if (timer) clearTimeout(timer); }
}
