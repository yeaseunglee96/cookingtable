// Reads a local video one piece at a time, so a 400 MB file never sits in memory whole.
// Web: Blob.slice of the picked file. Phones: an expo-file-system handle with an offset.
import { File } from "expo-file-system";
import { Platform } from "react-native";
import type { Source } from "./chunkcore";
import { pickedBlob } from "./webvideo";
import { nativePartHash } from "./nativehash";

export async function fileSource(uri: string): Promise<Source> {
  if (Platform.OS === "web") {
    // the picked File itself when there is one: fetch(blob:) can read the whole video into memory on iPhone (webvideo.ts)
    const blob = pickedBlob(uri) ?? await (await fetch(uri)).blob();
    return { size: blob.size, read: async (o, l) => new Uint8Array(await blob.slice(o, o + l).arrayBuffer()) };
  }
  const f = new File(uri);
  const size = f.size ?? 0;
  return {
    size,
    // S15P31E109-882: the whole-file hash is made natively, off the JS thread (java.security.MessageDigest / CryptoKit). Hashing 100 MB in JS took
    // about 19 s on a Galaxy Z Fold3 with the app unable to answer a tap; a failure here only means the pieces are read and hashed in JS (chunkcore.hashSource)
    digest: () => f.digest("SHA-256"),
    // and each 16 MiB piece by expo-crypto (nativehash.ts), which also checks itself against the JS hash before its first use
    partHash: nativePartHash,
    read: async (o, l) => {
      const h = f.open();
      // -556 phone QA: readBytes is async in expo-file-system 58; without await the finally closed the handle first and
      // every read of a phone video failed ("영상을 보내지 못했어요" before anything reached the server)
      try { h.offset = o; return await h.readBytes(l); } finally { h.close(); }
    },
  };
}
