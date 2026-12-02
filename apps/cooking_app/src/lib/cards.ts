// Turning a Card into things screens can show: its cover image and a playable video source.
import type { VideoSource } from "expo-video";
import { useEffect, useState } from "react";
import type { ImageSourcePropType } from "react-native";
import * as Store from "./store";
import type { Card } from "./types";
import { resolveCardVideo } from "./playerpolicy";

export const coverSource = (c: Card): ImageSourcePropType | undefined =>
  c.cover === undefined || c.cover === "" ? undefined : typeof c.cover === "string" ? { uri: c.cover } : c.cover;

// team videos are bundled assets; my records come from the device store; samples have none
export function useCardVideo(c: Card | undefined): { source: VideoSource | null; ready: boolean } {
  const [local, setLocal] = useState<{ id: string; uri: string | null } | null>(null);
  useEffect(() => {
    if (!c?.recId) return;
    let alive = true;
    const id = c.recId;
    let owned: string | null = null;
    const release = (uri: string | null) => { if (uri?.startsWith("blob:")) URL.revokeObjectURL(uri); };
    Store.videoUri(id).then((uri) => {
      if (!alive) { release(uri); return; }
      owned = uri; setLocal({ id, uri });
    }, () => { if (alive) setLocal({ id, uri: null }); });
    return () => { alive = false; release(owned); };
  }, [c?.recId]);
  if (!c) return { source: null, ready: true };
  return resolveCardVideo(c.video ?? null, c.recId, local);
}
