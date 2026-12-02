// Phones (Android·iOS): no canvas recording, so the 9:16 short will be made by the team server
// once request-service is running (decision 2026-10-27, S15P31E109-248). The web build uses short.web.ts.
import type { Rec } from "./types";

export type Short = { uri: string; mime: string; name: string };
export const shortSupported = () => false;
export async function makeShort(_rec: Rec, _uri: string, _onProgress?: (i: number, n: number) => void, _tone?: string, _fit?: "contain" | "cover"): Promise<Short | null> {
  return null;
}
