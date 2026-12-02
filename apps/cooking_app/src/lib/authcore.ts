// Login token keeper (pure, unit tested; S15P31E109-290). Holds the short access token in memory only and asks the
// login service for a new one shortly before it expires. auth-service rotates refresh tokens and ends the whole login
// when a used one comes back, so two refreshes at once would log the user out: every caller shares one refresh in flight.

export type Fresh = { access_token: string; expires_in: number };   // seconds
export type Refresh = () => Promise<Fresh | null>;                  // null = not logged in (401)

export const MARGIN_S = 60;                                          // renew a minute early (contract clock skew)

export function tokenKeeper(refresh: Refresh, now: () => number = Date.now) {
  let token: string | null = null, until = 0;
  let inflight: Promise<string | null> | null = null;

  function renew(): Promise<string | null> {
    if (!inflight) {
      inflight = refresh()
        .then((f) => {
          token = f ? f.access_token : null;
          until = f ? now() + (f.expires_in - MARGIN_S) * 1000 : 0;
          return token;
        })
        .finally(() => { inflight = null; });
    }
    return inflight;
  }

  return {
    // a valid access token, or null when logged out; network errors reach the caller
    token: (): Promise<string | null> => (token && now() < until ? Promise.resolve(token) : renew()),
    // after a 401 from a service: drop the token and renew once (still one refresh for everyone)
    renew,
    forget() { token = null; until = 0; },
  };
}

// ---------- a refresh that is never answered (S15P31E109-733) ----------
// The phone's fetch has no time limit of its own: React Native builds its OkHttp client with connect, read and write timeouts of 0, and Expo's
// fetch uses that client. On a network that takes a request and gives nothing back (Wi-Fi without internet, private DNS still validating just after
// Wi-Fi came back) the one shared refresh above could sit unanswered for as long as the system's own timeouts allow, and every request that needed a
// token waited behind it, also after the network was fine again. The login service answers in well under a second, so a refresh that has not been
// answered after REFRESH_WAIT_MS is cut: its promise settles as "no answer" (status 0) and the next call starts a new refresh.
// The limit is on the wait for the answer to arrive; once it is in, reading it is not cut short. It is not free: a refresh cut after the server
// had handled it leaves the phone with a refresh token the server has already rotated, and auth-service ends the login when a used one comes
// back. A connection that drops at that moment does the same today, and 15 s is long for a call that is answered in well under a second.
export const REFRESH_WAIT_MS = 15_000;

/** Runs `run` with a signal that aborts after `ms`; the call settles with a status 0 error then, also when `run` keeps waiting on a native request. */
export function abortAfter<T>(ms: number, run: (signal?: AbortSignal) => Promise<T>): Promise<T> {
  const control = typeof AbortController === "function" ? new AbortController() : null;
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => { control?.abort(); reject(Object.assign(new Error("timeout"), { status: 0 })); }, ms);
    run(control?.signal).then((v) => { clearTimeout(timer); resolve(v); }, (e) => { clearTimeout(timer); reject(e); });
  });
}

// S15P31E109-881: a token refresh is never thrown away. auth-service rotates the refresh token as soon as it answers, so a refresh
// whose answer came after REFRESH_WAIT_MS used to leave the phone holding the retired token; the next refresh sent it back, the server
// read that as a stolen copy and ended the login (QA 11/16: logged out after an update, the gap was always ~21 s or until next launch).
// This waits at most `ms` like abortAfter, but does not abort the request: an answer that arrives later still goes to `late`.
export function waitButKeep<T>(ms: number, run: () => Promise<T>, late: (v: T) => unknown): { answer: Promise<T>; settled: Promise<void> } {
  const work = run();
  // `settled` ends once the request is over and a late answer has been handed to `late`; the next refresh waits for it so it sends
  // the newest token instead of the one this request already retired
  let lateValue = false;
  const answer = new Promise<T>((resolve, reject) => {
    let over = false;
    const timer = setTimeout(() => { over = true; lateValue = true; reject(Object.assign(new Error("timeout"), { status: 0 })); }, ms);
    work.then((v) => { if (!over) { clearTimeout(timer); resolve(v); } }, (e) => { if (!over) { clearTimeout(timer); reject(e); } });
  });
  const settled = work.then(async (v) => { if (lateValue) await late(v); }, () => {}).then(() => {}, () => {});
  return { answer, settled };
}

// A service answered 401 for the token we sent (S15P31E109-557): one shared refresh, then one more try with the new token.
// When the refresh gives no token the login is over. There is nothing to try with, so the first 401 stands: it used to go
// out again with an empty X-Owner-Id header (and the join-again step sent "Bearer null"), requests that could only fail.
// Answers the response to use and the token that goes with it (null once the login is gone).
export async function retryAfter401<R extends { status: number }>(
  first: R, token: string | null, renew: () => Promise<string | null>, send: (t: string | null) => Promise<R>,
): Promise<{ res: R; token: string | null }> {
  if (first.status !== 401 || !token) return { res: first, token };
  const fresh = await renew();
  return fresh ? { res: await send(fresh), token: fresh } : { res: first, token: null };
}

// What appsvc.call() throws, before it sends anything, when the team service is off or there is no login token to send (S15P31E109-715).
// A signed-in phone has no token while it is offline (the short token lives in memory and cannot be renewed without a connection), so a
// screen that must tell "offline" from "not signed in" asks isNoLogin() and then auth hasLogin(). The marker is a property of its own, not a
// `code`: the reward and admin screens read `.code` as the server's refusal, and this one was never sent.
export const noLoginError = (): Error & { noLogin: true } => Object.assign(new Error("앱 서비스 연결이 꺼져 있어요"), { noLogin: true as const });
export const isNoLogin = (e: unknown): boolean => ((e ?? {}) as { noLogin?: unknown }).noLogin === true;
