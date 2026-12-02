// Device storage. Records (small JSON) go to AsyncStorage; videos stay on the device:
// native -> the app's document directory, web -> IndexedDB. Nothing here talks to a server.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { createStorageBarrier } from "./storageBarrier";
import { Directory, File, Paths } from "expo-file-system";
import { Platform } from "react-native";
import type { KeptDraft } from "./origin";
import type { Pending } from "./syncqueue";
import type { Rec } from "./types";
import { fitsWebStore, forgetInPage, keepInPage, keptInPage, pickedBlob } from "./webvideo";
import { keepVideoCopy } from "./videocopy";

const KEY = "cooking-app-v1";
// pending: records waiting to be sent again to the team app service; badges: earned badge ids, missions: rewarded "week:id" keys (points are added once); remind: daily reminder settings
// deleted (S15P31E109-557): ids of records deleted on this phone, so 기록 되살리기 does not bring them back from the server
// deleting (S15P31E109-639): the ones among them deleted one by one that the server has not been told yet; told again until it has them
export type Data = { records: Rec[]; points: number; markDefault: boolean; badges: string[]; badgeAt?: Record<string, string>; missions: string[]; remind: { on: boolean; hour: number; minute?: number }; pending: Pending[]; deleted: string[]; deleting: string[];
  // S15P31E109-744: the server user the points, badges and missions belong to (none until the first login)
  pointsOf?: string;
  // S15P31E109-757: records of other accounts kept on this phone, not shown and never sent, with their waiting sends; they come back
  // when their account logs in again ("" = an account whose id the phone never knew: records from before this change)
  others?: Record<string, { records: Rec[]; pending: Pending[] }>;
  // the server account the shown records were last sorted for; sends wait until this is the logged-in account
  sortedFor?: string };
const EMPTY: Data = { records: [], points: 0, markDefault: true, badges: [], missions: [], remind: { on: false, hour: 18 }, pending: [], deleted: [], deleting: [] };

export async function load(): Promise<Data> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? { ...EMPTY, ...JSON.parse(raw) } : { ...EMPTY };
  } catch {
    return { ...EMPTY };
  }
}
// 동일 키의 전체 스냅샷은 시작 순서대로 저장한다. 멈춘 쓰기 뒤의 쓰기는 앞서 실행되지 않는다.
const recordsStorage = createStorageBarrier();
export function save(d: Data): Promise<boolean> {
  let raw: string;
  try { raw = JSON.stringify(d); } catch { return Promise.resolve(false); }
  return recordsStorage.run(async () => { try { await AsyncStorage.setItem(KEY, raw); return true; } catch { return false; } });
}
// 확인용 읽기는 앞선 모든 쓰기 뒤에 실행하고 오류를 빈 기록으로 바꾸지 않는다.
export function loadStrict(): Promise<Data> {
  return recordsStorage.run(async () => {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? { ...EMPTY, ...JSON.parse(raw) } : { ...EMPTY };
  });
}

// ---------- the draft being fixed (-511) ----------
// kept on every change so a closed or killed app reopens it; cleared once saved or thrown away
const DRAFT_KEY = "cooking-app-draft-v1";
let draftWrite: Promise<boolean> = Promise.resolve(true);
export function keepDraft(k: KeptDraft | null): Promise<boolean> {
  const write = async () => { try { if (k) await AsyncStorage.setItem(DRAFT_KEY, JSON.stringify(k)); else await AsyncStorage.removeItem(DRAFT_KEY); return true; } catch { return false; } };
  draftWrite = draftWrite.then(write, write);
  return draftWrite;
}
export async function keptDraft(): Promise<KeptDraft | null> {
  try { const raw = await AsyncStorage.getItem(DRAFT_KEY); return raw ? (JSON.parse(raw) as KeptDraft) : null; } catch { return null; }
}
// the picked/recorded video is still where the draft points (it lives in the app cache until saved)
export function videoExists(uri: string): boolean {
  if (Platform.OS === "web") return !uri.startsWith("blob:"); // a blob URL dies with the page
  // only a file:// path can be checked here; a content:// pick from the gallery is kept by the system, so trust it
  if (!uri.startsWith("file:")) return true;
  try { return new File(uri).exists; } catch { return true; }
}

// ---------- videos ----------
const videoDir = () => new Directory(Paths.document, "videos");

function idb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open("cooking-app", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("videos");
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}
async function idbDo<T>(mode: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await idb();
  return new Promise((resolve, reject) => {
    const req = f(db.transaction("videos", mode).objectStore("videos"));
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

// keep a copy of the picked/recorded video under the record id
export async function putVideo(id: string, uri: string) {
  if (Platform.OS === "web") {
    // a large picked video stays the picked File, kept for this page only (webvideo.ts: copying it killed the iPhone tab)
    const file = pickedBlob(uri);
    if (file && !fitsWebStore(file.size)) { keepInPage(id, file); return; }
    const blob = file ?? await (await fetch(uri)).blob();
    if (!fitsWebStore(blob.size)) { keepInPage(id, blob); return; }
    await idbDo("readwrite", (s) => s.put(blob, id));
    return;
  }
  const dir = videoDir();
  if (!dir.exists) dir.create({ intermediates: true });
  // S15P31E109-882: the copy is asynchronous (expo-file-system 58) and used to be left running unwaited, so a full phone or a closed app left a record with no
  // video and no word of it. Now it is waited for, a copy that is already there is kept as it is, and a short one is removed and told as an error.
  const from = new File(uri), to = new File(dir, `${id}.mp4`);
  const bytes = (f: File) => { try { return f.exists ? (f.size ?? null) : null; } catch { return null; } };
  try {
    await keepVideoCopy({ srcUri: from.uri, destUri: to.uri, size: (w) => bytes(w === "src" ? from : to), copy: () => from.copy(to, { overwrite: true }), removeDest: () => { if (to.exists) to.delete(); } });
  } catch (e) { throw Object.assign(new Error("영상을 이 휴대폰에 보관하지 못했어요"), { kind: "device", cause: e }); }
}

// a playable URI for the record's video, or null when it is gone
export async function videoUri(id: string): Promise<string | null> {
  if (Platform.OS === "web") {
    // a fresh object URL each time: callers revoke what they get
    const inPage = keptInPage(id);
    if (inPage) return URL.createObjectURL(inPage);
    try {
      const blob = await idbDo<Blob | undefined>("readonly", (s) => s.get(id) as IDBRequest<Blob | undefined>);
      return blob ? URL.createObjectURL(blob) : null;
    } catch {
      return null;
    }
  }
  const f = new File(videoDir(), `${id}.mp4`);
  return f.exists ? f.uri : null;
}

// S15P31E109-882: is the record's video on this phone? Cheap and without side effects (videoUri makes an object URL on the web), so a screen can say it before
// it offers something that needs the video (the step review of an analysis result)
export async function hasVideo(id: string): Promise<boolean> {
  if (Platform.OS === "web") {
    if (keptInPage(id)) return true;   // a large video kept in this page only (webvideo.ts)
    try { return (await idbDo<number>("readonly", (s) => s.count(id))) > 0; } catch { return false; }
  }
  try { const f = new File(videoDir(), `${id}.mp4`); return f.exists && (f.size ?? 1) > 0; } catch { return false; }
}

export async function deleteVideo(id: string) {
  if (Platform.OS === "web") {
    forgetInPage(id);
    try { await idbDo("readwrite", (s) => s.delete(id)); } catch { /* already gone */ }
    return;
  }
  const f = new File(videoDir(), `${id}.mp4`);
  if (f.exists) f.delete();
}

// 표지 사진 (-389): an album photo kept for the record's cover. On the web it is shrunk to 960px and kept as a JPEG
// data URL with the record (like the step photos); on the phone it is copied next to the videos, because the picker's
// own file can be cleared by the system.
export async function putCoverPhoto(id: string, uri: string): Promise<string> {
  if (Platform.OS === "web") {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => { const i = new window.Image(); i.onload = () => resolve(i); i.onerror = reject; i.src = uri; });
    const k = Math.min(1, 960 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
    c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.82);
  }
  const dir = new Directory(Paths.document, "covers");
  if (!dir.exists) dir.create({ intermediates: true });
  const out = new File(dir, `${id}-${Date.now()}.jpg`);
  await new File(uri).copy(out);   // -692: wait for the copy (it is asynchronous): the card looks at the file as soon as it gets the address
  return out.uri;
}

// ---------- pictures that stay (S15P31E109-692) ----------
// A step's photo is made into the CACHE folder, which Android may empty at any time. A saved record keeps its own copies in
// thumbs/<record id>/ of the document folder (thumbkeep.ts decides what to copy; this is the file work). The web keeps its pictures
// inside the record as data: addresses, so none of this applies there.
const thumbDir = () => new Directory(Paths.document, "thumbs");

/** the folders whose pictures stay for good: our copies, and the album photos picked for covers (putCoverPhoto above) */
export const keptFolders = (): string[] => (Platform.OS === "web" ? [] : [thumbDir().uri, new Directory(Paths.document, "covers").uri]);

/** is the picture there? Only a phone file can be gone; a data:/blob:/http address is taken as there. */
export function photoAlive(uri: string | undefined): boolean {
  if (!uri) return false;
  if (Platform.OS === "web" || !uri.startsWith("file:")) return true;
  try { return new File(uri).exists; } catch { return false; }
}

/** copies a picture into the record's folder as `slot`.jpg; the new address, or null when it could not be copied (the old one stays) */
export async function keepPhoto(id: string, slot: string, from: string): Promise<string | null> {
  if (Platform.OS === "web") return null;
  try {
    const dir = new Directory(thumbDir(), id);
    dir.create({ intermediates: true, idempotent: true });
    const to = new File(dir, `${slot}.jpg`);
    await new File(from).copy(to, { overwrite: true });
    return to.exists ? to.uri : null;
  } catch { return null; }
}

/** a cover the team server sent back (JPEG bytes), kept for the record: a file on the phone, a data: address on the web */
export async function putCoverBytes(id: string, bytes: Uint8Array): Promise<string> {
  if (Platform.OS === "web") {
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return `data:image/jpeg;base64,${btoa(s)}`;
  }
  const dir = new Directory(thumbDir(), id);
  dir.create({ intermediates: true, idempotent: true });
  const f = new File(dir, "cover.jpg");
  f.create({ overwrite: true });
  await f.write(bytes);
  return f.uri;
}

/** removes the record's folder of pictures (with the record) */
export function deleteThumbs(id: string) {
  if (Platform.OS === "web") return;
  try { const d = new Directory(thumbDir(), id); if (d.exists) d.delete(); } catch { /* already gone */ }
}

// how many saved videos there are and how much room they take on this device (settings, wireframe 19)
export async function usage(ids: string[]): Promise<{ count: number; bytes: number }> {
  let count = 0, bytes = 0;
  for (const id of ids) {
    try {
      if (Platform.OS === "web") {
        const blob = await idbDo<Blob | undefined>("readonly", (s) => s.get(id) as IDBRequest<Blob | undefined>);
        if (blob) { count++; bytes += blob.size; }
      } else {
        const f = new File(videoDir(), `${id}.mp4`);
        if (f.exists) { count++; bytes += f.size ?? 0; }
      }
    } catch { /* unreadable entry: skip */ }
  }
  return { count, bytes };
}
