// A picture that never shows as an empty square (S15P31E109-692). A record's photo is a file on the phone, and the file can be gone (the
// cache was emptied, an older record still points at it): the placeholder is drawn instead of a blank box. The file is looked at before it is
// drawn, and a picture that fails to load while it is on screen is swapped for the placeholder as well.
import { useMemo, useState, type ReactNode } from "react";
import { Image, type ImageContentFit, type ImageProps } from "expo-image";
import { photoAlive } from "../lib/store";

// S15P31E109-916: pictures are drawn by expo-image, which keeps what it has decoded so a list scrolled back does not load and decode it again.
// A picture from the internet is also kept on the disk. A file on the phone is kept in memory only: some are written again at the same address
// (a step photo copied into its slot again), and a disk copy would keep showing the old picture after the app is opened again.
/** how expo-image keeps the picture at this address (see above) */
export const keepIn = (uri: string | undefined): ImageProps["cachePolicy"] => (uri && /^https?:/i.test(uri) ? "memory-disk" : "memory");

/** the address when there is a picture to draw, else undefined; `onError` is for the Image that draws it */
export function usePhoto(uri: string | undefined): { uri: string | undefined; onError: () => void } {
  const [bad, setBad] = useState<string | null>(null);
  const here = useMemo(() => (uri && photoAlive(uri) ? uri : undefined), [uri]);
  return { uri: here && bad !== here ? here : undefined, onError: () => setBad(here ?? null) };
}

// S15P31E109-888: a picture fills its box cut at the middle and keeps its own shape unless a screen asks for another mode (cover is also what an Image does
// without one; it is written out so that a picture of the cover, a thumbnail on home or on 기록장 can never be stretched to a box of another shape)
export function Photo({ uri, style, placeholder, contentFit = "cover" }: { uri: string | undefined; style?: ImageProps["style"]; placeholder?: ReactNode; contentFit?: ImageContentFit }) {
  const p = usePhoto(uri);
  if (!p.uri) return <>{placeholder ?? null}</>;
  return <Image source={{ uri: p.uri }} style={style} contentFit={contentFit} cachePolicy={keepIn(p.uri)} onError={p.onError} />;
}
