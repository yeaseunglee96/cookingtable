// Keeping a saved record's pictures (S15P31E109-692). A step's photo is a file the phone made while the video was being read
// (expo-video-thumbnails and the image manipulator write them into the CACHE folder), and Android may empty the cache whenever it likes.
// An older record then pointed at files that were gone, and its picture showed as an empty square. So a saved record gets its own copies
// in the app's document folder (thumbs/<record id>/<step>.jpg), and a picture that is gone anyway is made again from the record's video,
// or taken off the record so that the placeholder shows. Pure logic (the file work is passed in), unit tested.
import { fillThumbs, needsThumb, stepSpan } from "./domain";
import type { Rec, Step } from "./types";

// what the record has of its pictures: each step's photo and the cover photo picked from the album
export type Photos = { steps: Step[]; coverPhoto?: string };

// the phone side of it
export type KeepIO = {
  /** is there a file at this address? (asked only about file: addresses) */
  exists(uri: string): boolean;
  /** the folders whose files stay for good: our own copies (thumbs/) and the album photos picked for covers (covers/) */
  kept: readonly string[];
  /** copy a picture into the record's folder as `slot` (a step number or "cover"); the new address, or null when it could not be copied */
  keep(recId: string, slot: string, from: string): Promise<string | null>;
  /** the record's video on this phone, null when it is gone (a record restored from the server never had one here) */
  video(recId: string): Promise<string | null>;
  /** the best photo of each of these steps from the video, "" where none could be taken (media.stepShots) */
  shots(video: string, steps: Step[]): Promise<string[]>;
};

/** a picture on this phone (the web keeps its pictures inside the record as data: addresses, and those cannot go missing) */
export const isFile = (uri: string | undefined): uri is string => !!uri && uri.startsWith("file:");

/** is the address inside one of the folders that stay? */
export function isKept(uri: string, kept: readonly string[]): boolean {
  return kept.some((k) => uri.startsWith(k.endsWith("/") ? k : `${k}/`));
}

/** the steps whose photo is a phone file that is not there any more */
export const deadSteps = (steps: readonly Step[], exists: (uri: string) => boolean): number[] =>
  steps.flatMap((s, i) => (isFile(s.thumb) && !exists(s.thumb) ? [i] : []));

/** the steps with these photos taken off: they show the placeholder, and the result screen makes a new photo for a step that has none */
export function dropDead(steps: Step[], dead: readonly number[]): Step[] {
  return dead.length ? steps.map((x, i) => (dead.includes(i) ? { ...x, thumb: undefined } : x)) : steps;
}

export type Scan = {
  copy: number[];       // photos that exist but are not in a folder that stays (still in the cache)
  dead: number[];       // photos that are gone
  coverCopy: boolean;   // the cover photo exists but is not in a folder that stays
  coverDead: boolean;   // the cover photo is gone
};
export function scan(r: Pick<Rec, "steps" | "coverPhoto">, io: Pick<KeepIO, "exists" | "kept">): Scan {
  const dead = deadSteps(r.steps, io.exists);
  const copy = r.steps.flatMap((s, i) => (isFile(s.thumb) && !dead.includes(i) && !isKept(s.thumb, io.kept) ? [i] : []));
  const c = r.coverPhoto;
  const coverDead = isFile(c) && !io.exists(c);
  return { copy, dead, coverCopy: isFile(c) && !coverDead && !isKept(c, io.kept), coverDead };
}

export const needsKeeping = (s: Scan) => s.copy.length > 0 || s.dead.length > 0 || s.coverCopy || s.coverDead;

/**
 * What the record's pictures should be: every photo that exists is copied into the record's own folder, a photo that is gone is made
 * again from the video when the phone still has it, and otherwise taken off. null = nothing to do (also the answer on every later
 * run, so this can be called for every record at every start). A copy that fails leaves the old address: it still works until the
 * cache is emptied, and the next run tries again.
 */
export async function keepRecord(r: Rec, io: KeepIO): Promise<Photos | null> {
  const s = scan(r, io);
  if (!needsKeeping(s)) return null;
  let steps = r.steps;
  if (s.dead.length) {
    steps = dropDead(steps, s.dead);
    const video = await io.video(r.id).catch(() => null);
    if (video) {
      // only the steps that lost their photo are made again: a step that never had one is not tried at every start
      const never = new Set(steps.filter((x, i) => !x.thumb && !s.dead.includes(i)).map(stepSpan));
      const miss = needsThumb(steps, never);
      const shots = miss.length ? await io.shots(video, miss).catch((): string[] => []) : [];
      steps = fillThumbs(steps, new Map(miss.map((x, k) => [stepSpan(x), shots[k]] as const).filter(([, u]) => !!u)));
    }
  }
  // the photos still in the cache (the ones that existed, and the ones just made) are copied into the folder that stays
  for (let i = 0; i < steps.length; i++) {
    const t = steps[i].thumb;
    if (!isFile(t) || isKept(t, io.kept)) continue;
    const to = await io.keep(r.id, String(i), t).catch(() => null);
    if (to) steps = steps.map((x, j) => (j === i ? { ...x, thumb: to } : x));
  }
  let coverPhoto = r.coverPhoto;
  if (s.coverDead) coverPhoto = undefined;
  else if (s.coverCopy && coverPhoto) coverPhoto = (await io.keep(r.id, "cover", coverPhoto).catch(() => null)) ?? coverPhoto;
  return { steps, coverPhoto };
}

/**
 * Puts what keepRecord worked out onto the record as it is NOW. Keeping takes a while (files are copied, a video is read), and the
 * record can change meanwhile: a photo is taken only where it is still the one the work began with (`base`), and nothing is put on a
 * record whose steps are not the same stretches any more. null = nothing to change.
 */
export function mergePhotos(cur: Pick<Rec, "steps" | "coverPhoto">, base: Pick<Rec, "steps" | "coverPhoto">, next: Photos): Photos | null {
  let changed = false;
  let steps = cur.steps;
  const same = cur.steps.length === base.steps.length && next.steps.length === base.steps.length && cur.steps.every((x, i) => stepSpan(x) === stepSpan(base.steps[i]));
  if (same) {
    steps = cur.steps.map((x, i) => {
      const was = base.steps[i].thumb, now = next.steps[i].thumb;
      if (x.thumb !== was || now === was) return x;
      changed = true;
      return { ...x, thumb: now };
    });
  }
  let coverPhoto = cur.coverPhoto;
  if (cur.coverPhoto === base.coverPhoto && next.coverPhoto !== base.coverPhoto) { coverPhoto = next.coverPhoto; changed = true; }
  return changed ? { steps, coverPhoto } : null;
}

// S15P31E109-888 (QA 11/16: screens feel slow to open): looking at every saved record's pictures is a native file check per photo, run on the same
// thread that draws the screens and answers touches. keepAll used to do all of it in one go the moment the records were loaded (a record with 12
// steps and a cover is 13 checks; 100 records are 1,300 checks before the home screen could draw). It now looks at a few records, hands the thread
// back for a moment, and goes on, and it starts a little after the first screen is up.
/** how many records are looked at before the thread is handed back */
export const SCAN_SLICE = 8;
/** how long after the records are loaded the pictures are looked at (the first screens come first) */
export const KEEP_DELAY_MS = 1500;
/** the moment between two slices: other work (drawing, touches, a screen change) runs here */
export const pauseTick = (): Promise<void> => new Promise<void>((resolve) => setTimeout(resolve, 0));

/** runs `each` on the items one after another, handing the thread back (`pause`) after every `slice` items; the order and the waiting for `each` are as in a plain loop */
export async function forEachSliced<T>(items: readonly T[], slice: number, each: (item: T) => Promise<void> | void, pause: () => Promise<void> = pauseTick): Promise<void> {
  const size = Math.max(1, Math.floor(slice));
  for (let i = 0; i < items.length; i++) {
    if (i > 0 && i % size === 0) await pause();
    await each(items[i]);
  }
}
