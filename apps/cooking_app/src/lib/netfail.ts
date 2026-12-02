// Did a request get no answer at all? (S15P31E109-733) Pure and unit tested: no React, no device APIs.
//
// What a failed fetch throws depends on who runs it:
//  - a browser, and React Native's own fetch: a TypeError ("Failed to fetch", "Network request failed")
//  - the phone's global fetch, which is Expo's (expo/src/winter/fetch): a FetchError, an `Error` subclass whose message is "fetch failed: <cause>".
//    It is not a TypeError (the ranking screen showed "순위를 불러오지 못했어요" instead of the offline line on a Galaxy S22 because of that).
//    A release build's minifier may rename the class and it sets no `name`, so it is recognised by that message, not by its class
//  - this app's own XMLHttpRequest path and its time limits (withTimeout, abortAfter): an Error with status 0
// A server that answered, even with a refusal, left a status above 0 on its error, and an error that has a status is never "no answer".
const FETCH_FAILED = /^fetch failed/;

export function noAnswer(e: unknown): boolean {
  const status = ((e ?? {}) as { status?: unknown }).status;
  if (typeof status === "number") return status === 0;
  return e instanceof TypeError || (e instanceof Error && FETCH_FAILED.test(e.message));
}
