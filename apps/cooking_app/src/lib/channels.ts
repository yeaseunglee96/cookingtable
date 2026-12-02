// 공유 채널 (S15P31E109-889, 11/16 결정): 앱이 보여 주는 게시 대상은 유튜브 숏폼 · 인스타그램 릴스 · 블로그(Blogger) 세 곳이다.
// 네이버 카페 후기, 인스타그램 카드뉴스(SNS 카드), 인스타그램 스토리는 만드는 코드와 서버 요청을 그대로 두고 화면에서만 숨긴다.
// 다시 보이게 하려면 아래 값만 바꾼다(화면마다 따로 고칠 곳이 없다). 순수한 값과 함수만 있어 단위 시험이 된다(tests/scopecleanup.test.ts).

export type ShareKind = "blog" | "sns" | "cafe" | "video";

/** 레시피 카드의 공유 버튼과 공유 화면의 탭에 나오는 종류(순서대로): blog = 블로그 글, video = 숏폼(유튜브 숏츠와 인스타그램 릴스) */
export const SHOWN_SHARE_KINDS: readonly ShareKind[] = ["blog", "video"];

/** 숏폼 화면의 인스타그램 "스토리로 올리기" 버튼. 세 곳(릴스·숏츠·블로그)에 들지 않아 숨긴다 */
export const SHOW_INSTAGRAM_STORY = false;

/** 설정 › 자동 게시의 "네이버 카페" 연결 줄 */
export const SHOW_NAVER_CAFE_LINK = false;

export const isShownKind = (kind: unknown): kind is ShareKind => SHOWN_SHARE_KINDS.some((k) => k === kind);

/** 공유 화면이 여는 탭. 숨긴 종류나 모르는 값(예전에 저장한 /share/cafe 링크, 잘못 쓴 주소)은 첫 탭(블로그 글)으로 간다 */
export const shownKind = (kind: unknown): ShareKind => (isShownKind(kind) ? kind : SHOWN_SHARE_KINDS[0]);
