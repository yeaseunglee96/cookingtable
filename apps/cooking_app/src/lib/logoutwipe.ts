// S15P31E109-936 (장효준 결정 11/17, "여지를 만들지 말자"): 로그아웃하면 이 휴대폰의 앱 데이터를 모두 지운다. 계정별로 숨겨 두지 않는다.
// 기록·카드·단계(다른 계정 보관분과 로그인 없이 만든 것 포함), 영상·표지·사진, 보내기 대기열, 작성 중 초안, 순위·피드·포인트 캐시, 평가·의견
// 대기열이 지워진다. 서버에 올린 기록은 같은 계정으로 다시 로그인하면 돌아온다.
// 계정 삭제(설정 → 계정 삭제)도 성공한 뒤 똑같이 비운다(S15P31E109-938). 그때는 서버 기록도 없어 다시 로그인해도 돌아올 것이 없다.
// 남기는 것은 사람이 아니라 이 휴대폰에 붙은 설정과 서버 쪽 정리 작업뿐이다(아래 KEEP). 로그인 토큰과 로그아웃 재전송 목록은 SecureStore에 있어
// 여기서 다루지 않는다(Auth.logout이 지우고, 재전송 목록은 남는다). 순수 함수라 tests/logoutwipe.test.ts에서 시험한다.

/** 지우지 않는 AsyncStorage 키 */
export const KEEP = new Set([
  "cooking-app-v1",                 // 기록 저장소 자체: 지우는 대신 빈 값으로 다시 쓴다(state.tsx wipeForLogout)
  "cooking-app-service",            // 팀 서버 연결 설정(닉네임·가입 표시는 설정 화면이 로그아웃 때 비운다)
  "cooking-app-upload",             // 영상 보내기 설정
  "recipick-guest-id",              // 이 기기의 손님 id
  "recipick-onboarded",             // 첫 안내를 봤는지(이 기기)
  "recipick-capture-spot",          // 마지막 촬영 위치(이 기기)
  "recipick-share-style",           // 공유 카드 모양
  "recipick-blog-design",           // 블로그 스타일 10가지 중 고른 것(S15P31E109-978, blogdesign.ts BLOG_DESIGN_KEY)
  "recipick-short-voice",           // 숏폼 목소리 선택
  "recipick-upload-purge-queue-v1", // 서버에 남은 원본을 지우라고 다시 알릴 목록: 지우면 서버 쪽 정리가 멈춘다
]);
/** 이 접두어로 시작하는 키도 남긴다(화면별 소리 켜기, lib/soundpref.ts) */
export const KEEP_PREFIX = ["recipick-sound-"];

/** 앱이 쓰는 키 가운데 지울 것. 다른 라이브러리의 키(앱 접두어가 아닌 것)는 건드리지 않는다 */
export function keysToWipe(all: readonly string[]): string[] {
  return all.filter((k) => (k.startsWith("cooking-") || k.startsWith("recipick-")) && !KEEP.has(k) && !KEEP_PREFIX.some((p) => k.startsWith(p)));
}

/** 로그아웃 확인 창 문구: 사실대로. 아직 서버에 올리지 못한 기록이 있으면 그 수도 말한다 */
export function logoutBody(unsent: number): string {
  // S15P31E109-938 (장효준 11/17): 무엇이 지워지고 무엇이 남는지 적는다
  return "이 휴대폰에 저장된 요리 영상·사진과 작성 중인 기록이 지워져요. 계정과 서버에 올린 기록·포인트는 다시 로그인하면 그대로 돌아와요."
    + (unsent > 0 ? `\n아직 서버에 올리지 못한 기록 ${unsent}개는 사라져요.` : "");
}

/** 계정 삭제 확인 창 문구(S15P31E109-938, 장효준 11/17): 사실대로. 서버와 이 휴대폰 모두에서 지워지고 되돌릴 수 없다.
 *  모집 리워드를 지급받은 사람은 그 기록이 지급 증거로 서버에 남는다(이름은 지워진다, 서버 AppApi.purgeUserRows) */
export function deleteAccountBody(paidRewards: boolean): string {
  return "서버와 이 휴대폰에 있는 기록·영상·사진이 모두 지워지고 되돌릴 수 없어요."
    + (paidRewards ? "\n받은 리워드 기록은 지급 증거로 남아요(이름은 지워져요)." : "");
}

/** 설정 › 계정 삭제 아래 한 줄 설명(S15P31E109-970). 확인 창(deleteAccountBody)과 같은 사실: 서버와 이 휴대폰 모두에서 지워지고 되돌릴 수 없다.
 *  전에는 "서버에 저장된 기록을 삭제해요. 휴대폰 속 기록은 남아요."였지만, 계정 삭제가 끝나면 휴대폰도 로그아웃처럼 비운다(S15P31E109-938, 실기기 확인: 기록 0개·영상 0MB) */
export const DELETE_ACCOUNT_NOTE = "서버와 이 휴대폰에 저장된 기록·영상·사진을 모두 삭제해요. 삭제한 데이터는 복구할 수 없어요.";

/** 모집 리워드를 지급(paid)받았거나 보냄(sent)까지 끝난 영상이 하나라도 있는가. 답을 못 받았으면(null) 없다고 본다 */
export function hasPaidRewards(r: { totals: { paid: number; sent: number }; items: readonly { state: string }[] } | null): boolean {
  if (!r) return false;
  return r.totals.paid + r.totals.sent > 0 || r.items.some((i) => i.state === "paid" || i.state === "sent");
}
