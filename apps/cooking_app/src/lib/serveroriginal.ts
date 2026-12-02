// 서버에 남은 내 기록 원본 영상을 휴대폰 기록 영상으로 다시 받아 두기 (S15P31E109-938). 읽는 규칙은 originalcore.ts.
import { File, Paths } from "expo-file-system";
import { Platform } from "react-native";
import { call, serviceRoot } from "./appsvc";
import { originOf } from "./explorelist";
import { fetchingText, readOriginal, type ServerOriginal } from "./originalcore";
import { totalOf } from "./originalfetch";
import * as Store from "./store";

/** 서버가 이 기록의 원본을 갖고 있는지(로그인 필요). 묻지 못하면 throw */
export async function serverOriginal(clientId: string): Promise<ServerOriginal> {
  const json = await call(`/records/${encodeURIComponent(clientId)}/original`);
  return readOriginal(json, originOf(await serviceRoot()));
}

/** 받는 화면(app/original.tsx)이 넘기는 것: 받은 양(바이트)과 전체 크기(모르면 0), 그만 받기 */
export type FetchOpts = { onProgress?: (got: number, total: number) => void; signal?: AbortSignal };

/** 휴대폰에 영상이 없을 때 서버 원본을 받아 그 기록의 영상으로 다시 둔다. 받은 영상 주소, 서버에도 없으면 null. 받기 실패·그만 받기는 throw.
 *  받는 동안 받은 임시 파일은 성공·실패·그만 받기 모두 지운다 */
export async function restoreVideo(recId: string, say?: (line: string) => void, opts?: FetchOpts): Promise<string | null> {
  const here = await Store.videoUri(recId);
  if (here) return here;
  const o = await serverOriginal(recId);
  if (o.state !== "ready") return null;
  if (opts?.signal?.aborted) throw new Error("aborted");
  say?.(fetchingText(o.size));
  opts?.onProgress?.(0, o.size);
  if (Platform.OS === "web") {
    await Store.putVideo(recId, o.url);   // the web store fetches the URL itself (signed: no login header needed)
  } else {
    const tmp = new File(Paths.cache, `original_${recId.replace(/[^A-Za-z0-9_-]/g, "_")}.mp4`);
    try { if (tmp.exists) tmp.delete(); } catch { /* a leftover is overwritten below */ }
    // -938 B안: expo-file-system 58 downloadFileAsync gives progress (onProgress) and stops on an AbortSignal; nothing native is added
    const onProgress = opts?.onProgress ? (p: { bytesWritten: number; totalBytes: number }) => opts.onProgress?.(p.bytesWritten, totalOf(o.size, p.totalBytes)) : undefined;
    let got: File | null = null;
    try {
      got = await File.downloadFileAsync(o.url, tmp, { idempotent: true, onProgress, signal: opts?.signal });
      if (opts?.signal?.aborted) throw new Error("aborted");
      await Store.putVideo(recId, got.uri);
    } finally {
      for (const f of [got, tmp]) { try { if (f?.exists) f.delete(); } catch { /* the cache is cleared by the system */ } }
    }
  }
  return Store.videoUri(recId);
}
