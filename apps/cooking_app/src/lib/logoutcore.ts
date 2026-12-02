// A logout that could not reach the server (S15P31E109-766, QA C-14). Pure and unit tested: no React, no device APIs.
// Logging out ends the login on the phone first and then tells the login service (POST /api/auth/logout) to end the login there.
// In airplane mode that second step failed, the failure was ignored and nothing sent it again, so the server kept the login
// (the refresh token stayed usable until it expired, 14 days) while the screen said "로그아웃했어요" as usual.
// Now the phone keeps what it still has to send, sends it when it can, and the settings screen says the server part comes later.
// The login service answers 204 for any token, also an unknown or already ended one, so sending again is always safe.

export type LogoutResult = "done" | "later";   // the server ended the login now / it will be told when the phone is online

export const LOGOUT_WAIT_MS = 5_000;   // the login service answers in well under a second; the phone is already logged out meanwhile
export const RETRY_MS = 60_000;        // while the app is open, try again this often until the server has been told
export const MAX_PENDING = 5;          // logins kept to end later (a phone logged in and out offline many times keeps the last ones)

/** whether a /logout answer leaves nothing more to send: any answer the server gave, except "busy" (429) and its own failure (5xx).
 *  status 0 = no answer (offline, cut by the time limit). */
export function finished(status: number): boolean {
  return status > 0 && status < 500 && status !== 429;
}

/** the logins still to end on the server, with this one added last (once) */
export function addPending(list: readonly string[], token: string): string[] {
  return [...list.filter((t) => t !== token), token].slice(-MAX_PENDING);
}

/** sends each kept logout in turn. Stops at the first one that got no answer (the phone is offline: the rest would fail the same way).
 *  `send` resolves the HTTP status, 0 for no answer; a throw counts as no answer. */
export async function finishAll(list: readonly string[], send: (token: string) => Promise<number>): Promise<{ done: string[]; left: string[] }> {
  const done: string[] = [];
  for (let i = 0; i < list.length; i++) {
    let status = 0;
    try { status = await send(list[i]); } catch { status = 0; }
    if (finished(status)) { done.push(list[i]); continue; }
    return { done, left: list.slice(i) };
  }
  return { done, left: [] };
}

/** what is still to send after a round: what is kept now (a logout may have been added while the round ran) without the ones it finished */
export const stillPending = (now: readonly string[], done: readonly string[]): string[] => now.filter((t) => !done.includes(t));

/** what the person is told when the server's part comes later (a toast on the settings screen: its message line sits in the folded lab section) */
export const LATER_NOTE = "인터넷에 연결되면 서버에서도 로그인을 끝낼게요";
/** the settings screen's line after logging out */
export const logoutLine = (r: LogoutResult): string => (r === "later" ? `로그아웃했어요. ${LATER_NOTE}` : "로그아웃했어요");
