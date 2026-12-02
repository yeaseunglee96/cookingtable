// Links that open the phone app (S15P31E109-333). The login return link cooking-record://auth?code=... is not a screen:
// Google may come back through the system instead of the in-app browser, and expo-router then showed "Unmatched Route".
// Keep the link for auth.native.ts to finish the login, and land on app/auth.tsx, which steps back to the waiting login screen.
import { authReturned } from "../lib/authlink";

export function redirectSystemPath({ path }: { path: string; initial: boolean }) {
  if (/^(cooking-record:\/\/)?\/?auth(\?|$)/.test(path)) { authReturned("cooking-record://auth" + path.slice(path.indexOf("auth") + 4)); return "/auth"; }
  // 네이버 카페 연결에서 돌아오는 링크 (S15P31E109-391): the in-app browser normally catches it; if the system opens the app
  // with it instead, show the settings screen rather than "Unmatched Route"
  // -950 (QA 11/18): Google connect from a post screen came back to 설정 instead of the post; app/publish.tsx steps back to the screen underneath
  if (/^(cooking-record:\/\/)?\/?publish(\?|$)/.test(path)) return "/publish";
  return path;
}
