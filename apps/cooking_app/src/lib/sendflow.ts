// S15P31E109-804: what the web 보내기 screen (send.tsx) shows while the original goes up. Pure, so it is unit tested.
// sendRecipeAnalysis reports plain text ("원본 확인 중… 37%", "원본 영상 올리는 중… 62%", "분석 요청 중…"); this turns it into one big number for
// the 5060 participants: checking the file is the first 10%, the upload 10-98%, asking for the analysis 99%.

export type SendPhase = "check" | "upload" | "request" | "start";
export type SendProgress = { phase: SendPhase; pct: number };

export function progressOf(detail: string | null | undefined): SendProgress {
  const text = detail || "";
  const n = /(\d{1,3})%/.exec(text);
  const p = n ? Math.min(100, Math.max(0, Number(n[1]))) : 0;
  if (/분석 요청/.test(text)) return { phase: "request", pct: 99 };
  if (/올리는/.test(text)) return { phase: "upload", pct: 10 + Math.floor(p * 0.88) };
  if (/확인/.test(text)) return { phase: "check", pct: Math.floor(p * 0.1) };
  return { phase: "start", pct: 0 };
}

export const PHASE_LINE: Record<SendPhase, string> = {
  start: "보낼 준비를 하고 있어요",
  check: "영상을 확인하고 있어요",
  upload: "영상을 보내고 있어요",
  request: "거의 다 됐어요",
};

// "약 3분 남았어요" from where the number was a while ago; null while there is too little to go on (under 8 seconds or under 2 points)
export function remainingText(from: { t: number; pct: number } | null, now: { t: number; pct: number }): string | null {
  if (!from) return null;
  const dt = (now.t - from.t) / 1000, dp = now.pct - from.pct;
  if (dt < 8 || dp < 2 || now.pct >= 99) return null;
  const left = (100 - now.pct) * dt / dp;
  if (left < 60) return "1분 안에 끝나요";
  const min = Math.ceil(left / 60);
  return min > 90 ? "1시간 넘게 걸릴 수 있어요" : `약 ${min}분 남았어요`;
}

// S15P31E109-888 (QA 11/16: the "화면을 끄지 마세요" notice is unnecessary): the Android app keeps the original going with the screen off or in another app (the
// keep-alive service of S15P31E109-795, docs/background-upload.md), so telling its users to keep the screen on is not true there. A web page (Safari, Chrome)
// and iOS are paused by the phone: for them the notice stays, and send.tsx shows it only while the video is really going up.
export const screenOffStopsSend = (os: string): boolean => os !== "android";

// how a stopped send is told: a phone that slept or went to another app vs. a connection lost vs. anything else
// S15P31E109-976: "timeout" is the message of the app's own time limits (authcore.abortAfter, which the capabilities question of S15P31E109-968 runs under): no answer in
// time, the same as a lost connection (uploadfail.failView), so it is told as one instead of "보내기가 멈췄어요"
export function stopReason(message: string, wasHidden: boolean): { title: string; body: string } {
  if (wasHidden) return { title: "보내기가 잠시 멈췄어요", body: "화면이 꺼지거나 다른 앱으로 가서 멈췄어요. 보낸 부분은 그대로 있으니 이어서 보내면 돼요." };
  if (/network|fetch|timeout|연결|offline|Failed to fetch|Load failed/i.test(message))
    return { title: "인터넷 연결이 끊겼어요", body: "와이파이나 데이터가 켜져 있는지 확인해 주세요. 보낸 부분은 그대로 있으니 이어서 보내면 돼요." };
  return { title: "보내기가 멈췄어요", body: "잠시 뒤 이어서 보내 주세요. 같은 문제가 계속되면 운영팀이 확인할 수 있게 기록해 두었어요." };
}

export function mmssKo(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  if (h) return `${h}시간 ${m}분`;
  return m ? (r ? `${m}분 ${r}초` : `${m}분`) : `${r}초`;
}

// the shortest cooking video the 분석 screen takes (analyze.tsx MIN_COOK_S, S15P31E109-486): shorter cannot hold more than one step
export const MIN_SEND_S = 30;
