import type { VideoSource } from "expo-video";

/** Keep request identity and explicit cache choices. Default disk caching stays off until logout cleanup is verified. */
export function playbackVideoSource(source: VideoSource): VideoSource {
  if (typeof source === "string") return /^https?:\/\//i.test(source) ? { uri: source, useCaching: false } : source;
  if (!source || typeof source !== "object" || !source.uri || !/^https?:\/\//i.test(source.uri) || source.drm) return source;
  return source.useCaching === undefined ? { ...source, useCaching: false } : source;
}

export const PLAYBACK_BUFFER = { preferredForwardBufferDuration: 5, maxBufferBytes: 8 * 1024 * 1024 };

/** A covered screen cannot restart its player through a seek, loop or delayed event. */
// Android fullscreen is a separate native Activity: React's AppState becomes background while the video is still visible.
// Expo's FullscreenPlayerActivity.onPause owns actual Home/lock pausing with staysActiveInBackground=false.
export const mayPlay = (focused: boolean, appActive: boolean, requested = true, androidFullscreen = false) => focused && (appActive || androidFullscreen) && requested;

/** Wait for this record's local lookup instead of starting a remote download and replacing it a moment later. */
export function resolveCardVideo(remote: VideoSource, recordId: string | undefined, local: { id: string; uri: string | null } | null): { source: VideoSource; ready: boolean } {
  if (!recordId) return { source: remote, ready: true };
  if (local?.id !== recordId) return { source: null, ready: false };
  return { source: local.uri ?? remote, ready: true };
}
