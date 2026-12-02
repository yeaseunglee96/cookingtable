// 공개 빌드는 기본 비활성이다. 종이 안내문을 제출한 사람에게만 주는 테스트 빌드에서 명시한다.
export const PAPER_TEST_MODE = process.env.EXPO_PUBLIC_PAPER_TEST_MODE === "1";
export const PAPER_TEST_CAMPAIGN = process.env.EXPO_PUBLIC_PAPER_TEST_CAMPAIGN ?? "";
export type PaperPolicy = {active: true; campaign_id: string; consent_evidence_basis: "paper_recruitment"; effective_consents: true; individual_confirmation: "unknown"; training_export: false; retention: "indefinite"; ends_at: string};
export function validPaperPolicy(value: unknown, campaignId: string): value is PaperPolicy {
  if (!value || typeof value !== "object" || !/^[A-Za-z0-9_.-]{1,40}$/.test(campaignId)) return false;
  const x=value as Partial<PaperPolicy>;
  return x.active===true && x.campaign_id===campaignId && x.consent_evidence_basis==="paper_recruitment" && x.effective_consents===true && x.individual_confirmation==="unknown" && x.training_export===false && x.retention==="indefinite" && typeof x.ends_at==="string" && Number.isFinite(Date.parse(x.ends_at)) && Date.parse(x.ends_at)>Date.now();
}
// 타임아웃에는 네트워크뿐 아니라 응답 본문 처리도 포함된다.
export async function getPaperPolicy(base: string, campaignId: string, fetcher: typeof fetch = fetch, timeoutMs = 10000): Promise<PaperPolicy> {
  const controller=new AbortController(); let timer:ReturnType<typeof setTimeout> | undefined;
  const work=async()=>{
    if(!/^[A-Za-z0-9_.-]{1,40}$/.test(campaignId)) throw new Error("정책 확인 실패");
    const response=await fetcher(`${base.replace(/\/+$/, "")}/rewards/paper-test-policy?campaign_id=${encodeURIComponent(campaignId)}`,{method:"GET",cache:"no-store",signal:controller.signal});
    if(!response.ok) throw new Error("정책 확인 실패");
    const value:unknown=await response.json();
    if(controller.signal.aborted || !validPaperPolicy(value,campaignId)) throw new Error("정책 확인 실패");
    return value;
  };
  try { return await Promise.race([work(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(new Error("정책 확인 시간 초과"));},timeoutMs);})]); }
  finally { if(timer)clearTimeout(timer); }
}

// 목소리 파일 등록은 사용자가 누른 경우에만 진행하며, 종이 정책을 개인 클릭으로 기록하지 않는다.
export function voiceConsentFields(mode: boolean, campaignId: string): {consent: "true" | "false"; paper_test_campaign_id?: string} {
  return mode ? {consent:"false",paper_test_campaign_id:campaignId} : {consent:"true"};
}

export function voiceStatusPath(mode: boolean, campaignId: string): string {
  return mode ? `/publish/voice/mine?paper_test_campaign_id=${encodeURIComponent(campaignId)}` : "/publish/voice/mine";
}
