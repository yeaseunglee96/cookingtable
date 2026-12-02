// Phones (Android·iOS): there is no browser canvas, so the share screen draws the 4:5 cards as views (SnsCardViews.tsx) and captures them
// with react-native-view-shot instead (see SnsCards.tsx). The web build draws them in snscards.web.ts.
import type { Tone } from "./stylecore";
import type { Rec } from "./types";

export type CardImage = { uri: string; name: string };
export type Frames = unknown;
export const drawsCards = false;
export async function loadFrames(_rec: Rec, _videoUri: string | null): Promise<Frames> {
  return null;
}
export async function makeCards(_rec: Rec, _frames: Frames, _tone: Tone): Promise<CardImage[]> {
  return [];
}
