// 공유 글 취향 (S15P31E109-384, 747): the style (스타일) picked on the share screen, remembered on this device so the next post comes out in the same style.
// One style drives the short, the blog post, the cafe review, the SNS caption and the SNS cards (the card theme it used to come with was folded into it).
// No model call. 스타일 8가지(S15P31E109-747: 서버가 그리는 승인된 시안)와 옛 값 옮기기는 stylecore.ts(저장소 없는 순수 코드)에 있다.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { BLOG_DESIGN_KEY, DEFAULT_BLOG_DESIGN, migrateBlogDesign, serializeBlogDesign, type BlogDesign } from "./blogdesign";
import { DEFAULT_STYLE, migrateStyle, type ShareStyle } from "./stylecore";

export * from "./stylecore";
export { BLOG_DESIGNS, BLOG_DESIGN_INFO, DEFAULT_BLOG_DESIGN, blogDesignOf, type BlogDesign } from "./blogdesign";

const KEY = "recipick-share-style";

// 저장된 스타일. 옛 값(speed·vlog·diet·meme·info·story, 그 전의 warm·clean·fun)이면 같은 느낌의 새 스타일로 옮겨 다시 저장한다:
// 다음 실행에도 그 새 스타일이 그대로 기억되고, 읽을 수 없는 값은 기본값으로 돌아간다.
export async function loadStyle(): Promise<ShareStyle> {
  try {
    const { style, changed } = migrateStyle(await AsyncStorage.getItem(KEY));
    if (changed) await saveStyle(style);
    return style;
  } catch {
    return { ...DEFAULT_STYLE };
  }
}
export async function saveStyle(s: ShareStyle) {
  try { await AsyncStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked: the choice lasts this visit */ }
}

// 블로그 스타일 (S15P31E109-978): the ten blog designs (blogdesign.ts) are picked on their own and kept apart from the short-form style above,
// under their own key. Nothing is saved yet → the default design; a value this build does not know (an older or a broken one) is written back as the default.
// Only this device keeps it (like the style above, the server has no copy), and a logout does not clear it (logoutwipe.ts KEEP).
export async function loadBlogDesign(): Promise<BlogDesign> {
  try {
    const { design, changed } = migrateBlogDesign(await AsyncStorage.getItem(BLOG_DESIGN_KEY));
    if (changed) await saveBlogDesign(design);
    return design;
  } catch {
    return DEFAULT_BLOG_DESIGN;
  }
}
export async function saveBlogDesign(design: BlogDesign) {
  try { await AsyncStorage.setItem(BLOG_DESIGN_KEY, serializeBlogDesign(design)); } catch { /* storage blocked: the choice lasts this visit */ }
}
