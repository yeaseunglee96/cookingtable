// 영상 파일 확인 (S15P31E109-390, 컨설턴트 피드백 2026-11-02): a JSON picked from the file list went nowhere without a word,
// and the same JSON renamed to .mp4 went on to the next screen with a black video. Before a picked file goes anywhere,
// check that it says it is a video and that the browser can actually open it as one; if not, say which formats work.
// Phones only offer videos from the gallery, so there the check is the opening part only.
import { Platform } from "react-native";
import { claimsVideo, FORMATS } from "./videoname";

export type BadVideo = { ok: false; title: string; why: string };
export type VideoCheck = { ok: true; duration: number } | BadVideo;

// S15P31E109-895: a video from the phone's own gallery that cannot be opened (the picker failed on it, or it has no readable length). It is not a file
// somebody renamed, so it does not use the words of `unreadable`; a video that is only in the cloud and was never downloaded is one of the usual reasons
export const cannotOpen: BadVideo = { ok: false, title: "이 영상을 열지 못했어요", why: "휴대폰에서 재생되지 않거나, 아직 내려받지 못한 영상일 수 있어요. 다른 영상을 골라 주세요." };

export function notVideo(name?: string | null): VideoCheck {
  // a phone's gallery offers only videos, so there a pick that fails is a video that did not open; only the web can be handed a file that is not a video
  // (S15P31E109-895: the picker's failure on a phone used to be answered with "영상 파일만 올릴 수 있어요")
  if (Platform.OS !== "web") return cannotOpen;
  return { ok: false, title: "영상 파일만 올릴 수 있어요", why: `${name ? `'${name}'은(는) 영상이 아니에요. ` : ""}${FORMATS} 같은 요리 영상을 골라 주세요.` };
}
export const unreadable: BadVideo = { ok: false, title: "이 파일은 영상으로 열리지 않아요", why: "확장자만 바꾼 파일이거나 망가진 영상일 수 있어요. 휴대폰으로 찍은 요리 영상을 골라 주세요." };
export const tooShort: VideoCheck = { ok: false, title: "영상이 너무 짧아요", why: "3초 이상 찍은 요리 영상을 골라 주세요." };

// opens the file as a video (web): metadata must load with a length and a picture size
export async function checkVideo(uri: string, name?: string | null, mime?: string | null): Promise<VideoCheck> {
  if (Platform.OS === "web" && !claimsVideo(name, mime)) return notVideo(name);
  if (Platform.OS !== "web") return { ok: true, duration: 0 };
  const meta = await new Promise<{ duration: number; width: number } | null>((resolve) => {
    const v = document.createElement("video");
    const done = (r: { duration: number; width: number } | null) => { clearTimeout(t); v.removeAttribute("src"); v.load(); resolve(r); };
    const t = setTimeout(() => done(null), 8000);
    v.preload = "metadata"; v.muted = true;
    v.onloadedmetadata = () => done({ duration: v.duration, width: v.videoWidth });
    v.onerror = () => done(null);
    v.src = uri;
  });
  if (!meta || !(meta.width > 0)) return unreadable;
  // a recorded webm reports Infinity until it is read through; that is still a real video
  if (Number.isFinite(meta.duration) && meta.duration < 3) return tooShort;
  return { ok: true, duration: Number.isFinite(meta.duration) ? meta.duration : 0 };
}
