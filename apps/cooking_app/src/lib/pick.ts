// Pick an existing cooking video from the phone gallery and send it to the analyze screen.
import { useRouter } from "expo-router";
import * as ImagePicker from "expo-image-picker";
import { toast } from "../components/ui";
import { useApp } from "./state";
import { checkVideo, notVideo } from "./videocheck";
import { rememberPicked } from "./webvideo";
import { splitJobs } from "./splitJobStore";
import { blocksNewVideo, INPUT_BUSY } from "./splitJob";

// a video the person picked and that passed the checks: where it is, the picker's length in milliseconds (0 = unknown), its type and size
export type PickedVideo = { uri: string; ms: number; mime: string; bytes: number };

/**
 * Opens the gallery and answers the checked video, or null when nothing was picked or the file is not a usable video (the reason is
 * already on screen). It only picks: no screen is opened and no draft is touched, so a caller that needs the video for something else
 * (S15P31E109-696: making a record's photos again) shares the same checks as the normal pick below.
 */
export async function pickVideoAsset(): Promise<PickedVideo | null> {
  // the web picker throws on a file that is neither image nor video (a JSON, a PDF); that used to end silently
  let r: ImagePicker.ImagePickerResult;
  try { r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["videos"], quality: 1 }); }
  catch { const n = notVideo(); if (!n.ok) toast(n.title, { sub: n.why, tone: "error" }); return null; }
  if (r.canceled || !r.assets[0]) return null;
  const a = r.assets[0];
  // -390: a file that is not a video, or does not open as one, stops here with the reason instead of a black screen later
  const ok = await checkVideo(a.uri, a.fileName, a.mimeType);
  if (!ok.ok) { toast(ok.title, { sub: ok.why, tone: "error" }); return null; }
  // web: hold the picked File so it is sliced and kept as it is, never copied whole (webvideo.ts)
  rememberPicked(a.uri, a.file);
  return { uri: a.uri, ms: a.duration || 0, mime: a.mimeType || "video/mp4", bytes: a.fileSize || 0 };
}

export function usePickVideo() {
  const router = useRouter();
  const { setDraft, confirmReplaceDraft } = useApp();
  return async () => {
    if (blocksNewVideo(splitJobs.get())) { toast(INPUT_BUSY); return; }
    const a = await pickVideoAsset();
    if (!a) return;
    if (!(await confirmReplaceDraft())) return;
    setDraft(null, a.uri);
    router.push({ pathname: "/analyze", params: { ms: String(a.ms), mime: a.mime, bytes: String(a.bytes) } });
  };
}
