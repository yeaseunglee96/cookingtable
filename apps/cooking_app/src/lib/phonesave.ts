// 휴대폰에 저장 (S15P31E109-891): a record's video lives in the app's own folder (lib/store.ts) and nowhere else on the phone. The 기록장 menu
// copies it to the phone's gallery only when the person asks; nothing is copied by itself. Pure logic with the device calls handed in, so it is
// unit tested (tests/phonesave.test.ts); app/(tabs)/me.tsx hands in expo-media-library, with the same permission and call the SNS cards and
// the 숏폼 save use. The video is looked for first: a record that has none must not ask for a permission it cannot use.
import { NO_VIDEO_WHY } from "./novideo";
export type PhoneSaveIO = {
  video: () => Promise<string | null>;   // the record's video file on this phone, null when it is gone
  allow: () => Promise<boolean>;         // may the app write to the gallery (asks the person when it has to)
  save: (uri: string) => Promise<void>;  // copies the video into the gallery
};
export type PhoneSave = { kind: "saved" | "no-video" | "denied" } | { kind: "failed"; why: string };

export async function savePhoneVideo(io: PhoneSaveIO): Promise<PhoneSave> {
  try {
    const uri = await io.video();
    if (!uri) return { kind: "no-video" };
    if (!(await io.allow())) return { kind: "denied" };
    await io.save(uri);
    return { kind: "saved" };
  } catch (e) {
    return { kind: "failed", why: String((e as Error)?.message ?? e) };
  }
}

// what the toast says for each outcome
export function phoneSaveNote(r: PhoneSave): { text: string; sub?: string; tone: "ok" | "error" } {
  switch (r.kind) {
    case "saved": return { text: "휴대폰에 저장했어요", sub: "갤러리에서 볼 수 있어요", tone: "ok" };
    case "no-video": return { text: "이 휴대폰에는 영상이 없어요", sub: NO_VIDEO_WHY, tone: "error" };
    case "denied": return { text: "사진 보관함 저장을 허용해 주세요", sub: "휴대폰 설정에서 허용하면 저장할 수 있어요", tone: "error" };
    default: return { text: "저장하지 못했어요", sub: "저장 공간이 부족할 수 있어요. 잠시 뒤 다시 해 주세요", tone: "error" };
  }
}

// the menu row: only on the phone (the web has no gallery to save to), and not for a record that is only a recipe brought back from another
// phone or the sample, which have no video here
export const phoneSaveAvailable = (r: { restored?: boolean; sample?: boolean } | null | undefined, os: string): boolean =>
  !!r && os !== "web" && !r.restored && !r.sample;
