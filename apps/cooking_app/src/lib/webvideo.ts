// Web only: a picked video is never read whole into memory nor copied into IndexedDB when it is large.
// On iPhone Safari/Chrome (WebKit) a 333 MB, 15 min video read with fetch(blob:) and put into IndexedDB killed the tab, which reopened
// on the first screen with nothing sent. The picked File is held as it is: the upload slices it 16 MiB at a time (chunksource.ts) and a
// large video is kept for its record id in this page only, so it is gone after the page is opened again (the server's resumable
// upload still continues; reviewing needs the video picked again).

/** a video larger than this is not copied into IndexedDB, only kept by reference in this page */
export const WEB_KEEP_MAX_BYTES = 64 * 1024 * 1024;

const picked = new Map<string, Blob>();   // blob: URL of a picked video -> its File
const kept = new Map<string, Blob>();     // record id -> video kept in this page only

export function rememberPicked(uri: string, file: Blob | null | undefined) {
  if (uri && file) picked.set(uri, file);
}

/** the File the picker gave for this URL, or null (a camera recording, or after the page was opened again) */
export function pickedBlob(uri: string): Blob | null {
  return picked.get(uri) ?? null;
}

/** may a video of this size be copied into IndexedDB */
export function fitsWebStore(bytes: number): boolean {
  return bytes <= WEB_KEEP_MAX_BYTES;
}

export function keepInPage(id: string, blob: Blob) { kept.set(id, blob); }
export function keptInPage(id: string): Blob | null { return kept.get(id) ?? null; }
export function forgetInPage(id: string) { kept.delete(id); }
