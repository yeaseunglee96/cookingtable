// S15P31E109-882 (QA 11/16: "올리는 시간이 매우 김", "% 진행률·분석 상태가 안 보임"): the words and numbers of the upload line. Pure, so it is unit tested.
// sendRecipeAnalysis reports plain text through the split job's `detail`, and the 분석 screen, the home card, the status-bar notice and the web 보내기 screen
// all read that same text (bgnotice.parseDetail, sendflow.progressOf), so the first `n%` and the keywords 확인 / 올리는 / 요청 keep their meaning:
//   원본 확인 중… (영상 102.8MB)                                    the phone reads the file to make its fingerprint; no number to show
//   원본 확인 중… 18%                                              the same when it has to be done in JS
//   원본 영상 올리는 중… 37% · 38.0/102.8MB · 약 1분 남음 · 다시 연결 2회   the pieces going up; the time left is measured from this run's own pace
//   분석 요청 중…                                                  the video is there; the analysis is being asked for
const MIB = 1048576, GIB = 1073741824;

/** "38.0/102.8MB", or "0.9/4.2GB" from 1 GiB up: one unit for both numbers, chosen by the total */
export function amountText(sent: number, size: number): string {
  const unit = size >= GIB ? GIB : MIB, name = size >= GIB ? "GB" : "MB";
  return `${(Math.max(0, Math.min(sent, size)) / unit).toFixed(1)}/${(size / unit).toFixed(1)}${name}`;
}

/** "102.8MB" / "4.2GB" */
export function sizeText(size: number): string {
  return size >= GIB ? `${(size / GIB).toFixed(1)}GB` : `${(size / MIB).toFixed(1)}MB`;
}

/** how long is left, rounded the way a person says it; "" when it cannot be told yet */
export function leftText(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) return "";
  if (seconds < 10) return "곧 끝나요";
  if (seconds < 50) return `약 ${Math.ceil(seconds / 10) * 10}초 남음`;
  if (seconds < 90) return "약 1분 남음";
  const min = Math.ceil(seconds / 60);
  if (min < 60) return `약 ${min}분 남음`;
  const h = Math.floor(min / 60), m = min % 60;
  return `약 ${h}시간${m ? ` ${m}분` : ""} 남음`;
}

/** the line while the file is being read for its fingerprint (done = 0: no number is known) */
export function checkLine(done: number, size: number): string {
  if (!(done > 0) || !(size > 0)) return `원본 확인 중… (영상 ${sizeText(size)})`;
  return `원본 확인 중… ${Math.min(100, Math.floor((done / size) * 100))}%`;
}

/** the line while the pieces go up */
export function uploadLine(p: { sent: number; size: number; retries?: number; etaS?: number | null }): string {
  const pct = p.size > 0 ? Math.min(100, Math.floor((p.sent / p.size) * 100)) : 0;
  const parts = [`원본 영상 올리는 중… ${pct}%`, amountText(p.sent, p.size)];
  const left = leftText(p.etaS);
  if (left) parts.push(left);
  if (p.retries) parts.push(`다시 연결 ${p.retries}회`);
  return parts.join(" · ");
}

/**
 * the sentence under the ring on the 분석 screen, from the phase (bgnotice.parseDetail) and the line itself.
 * S15P31E109-968: "prepare" is the time after 단계 나누기 was pressed and before the first line of progress (the login token, the check for a stopped send, the
 * server's capabilities...): nothing is being sent yet, so the screen says it is getting ready instead of "보내고 있어요".
 */
export function sentenceOf(phase: "check" | "upload" | "request" | "other" | "prepare", detail: string): string {
  if (phase === "prepare") return "시작을 준비하고 있어요";
  if (phase === "check") return "보낼 영상을 확인하고 있어요";
  if (phase === "request") return "서버에 분석을 맡기고 있어요";
  if (/보관/.test(detail)) return "영상을 이 휴대폰에 보관하고 있어요";
  if (/이어서 올릴 준비/.test(detail)) return "멈춘 곳에서 이어서 올릴 준비를 하고 있어요";
  return "영상을 서버로 보내고 있어요";
}

/** what the screens show besides the percent: "38.0/102.8MB", "약 1분 남음", how many times the connection had to be made again, the size while checking */
export function extraOf(detail: string): { amount: string; left: string; retries: number; size: string } {
  const amount = /(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)(MB|GB)/.exec(detail);
  const left = /(곧 끝나요|약 [^·]*? 남음)/.exec(detail);
  const retries = /다시 연결 (\d+)회/.exec(detail);
  const size = /\(영상 (\d+(?:\.\d+)?(?:MB|GB))\)/.exec(detail);
  return { amount: amount ? `${amount[1]} / ${amount[2]}${amount[3]}` : "", left: left ? left[1] : "", retries: retries ? Number(retries[1]) : 0, size: size ? size[1] : "" };
}
