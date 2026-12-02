// 뒤로 (S15P31E109-346): a page opened from a link, a refresh or a new tab has nothing behind it, so router.back()
// did nothing and the 뒤로 / 닫기 buttons looked broken. Go to a sensible screen instead.
import type { Href, useRouter } from "expo-router";

export function goBack(router: ReturnType<typeof useRouter>, fallback: Href = "/") {
  if (router.canGoBack()) router.back();
  else router.replace(fallback);
}

// S15P31E109-760: go to a tab screen (홈, 기록장) from a screen that was pushed on top of the tabs. router.replace("/") put a second copy of
// the tabs on top of the stack (and left the finished result screen between them), so the back key took two presses to get out of the app.
// dismissTo goes back to the tabs that are already there and drops what was above them. Falls back to replace when the router has nothing to
// pop to (a page opened from a link).
export function backToTab(router: ReturnType<typeof useRouter>, tab: Href = "/") {
  try {
    if (router.canDismiss()) { router.dismissTo(tab); return; }
  } catch { /* use replace below */ }
  router.replace(tab);
}

// Where the login screen goes when it is done (S15P31E109-760, 제품 책임자 결정 11-13): straight back to where it was opened from (?next=),
// home by default. After a login the app used to open the recruitment participation page first (/participation, added by 장효준 in
// a17b10f9c1 on top of 83800ffefd, 6d797006e2 and 017f5a57cf); people who just wanted to log in were put in front of a consent form.
// That page stays (설정 › 참여와 활용 동의 opens it) but nothing sends a person there by itself. A path that is not inside the app
// ("//host") is not followed.
export function afterLoginTarget(next?: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}
