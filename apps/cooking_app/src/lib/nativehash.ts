// S15P31E109-882: the sha256 of one upload piece (16 MiB) made by the phone's own crypto (expo-crypto: java.security.MessageDigest / CommonCrypto) instead of
// the JS one in sha256.ts. Hermes has no JIT and hashed about 5 MB/s, so every piece held the JS thread for around 3 seconds (taps and redraws waited) and a
// 100 MB video spent as long hashing its pieces as it spent on the network. Natively a piece takes a few tens of milliseconds.
// Kept apart from chunkcore.ts (pure, unit tested) because it needs the phone's module. chunkcore drops it for the rest of the upload if it ever throws or
// answers something that is not a sha256, and the first use checks it against the JS hash on a tiny piece that does not start at the buffer's start.
import * as Crypto from "expo-crypto";
import { sha256hex } from "./sha256";

const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");

let probe: Promise<boolean> | null = null;
function works(): Promise<boolean> {
  probe ??= (async () => {
    try {
      const sample = new Uint8Array(48).map((_, i) => (i * 7 + 3) & 255).subarray(5, 43);   // a view with an offset, like a slice of a bigger buffer
      return hex(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, sample)) === sha256hex(sample);
    } catch { return false; }
  })();
  return probe;
}

/** sha256 (lowercase hex) of the bytes; throws when the phone's digest is missing or wrong, so the caller falls back to the JS hash */
export async function nativePartHash(bytes: Uint8Array): Promise<string> {
  if (!(await works())) throw new Error("native sha256 is not available");
  return hex(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, bytes as unknown as BufferSource));
}
