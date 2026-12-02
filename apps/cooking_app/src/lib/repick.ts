// Photos made again from the original video (S15P31E109-696). A record that came back from the team server (기록 되살리기) has no video and no
// photo on this phone, and a record whose photos were lost has nothing here to make them from either (thumbkeep.keepRecord only reads the
// record's own video). The original video may still be in the phone's gallery: the person picks it, and the photos are made from it.
//   - only a video of the same length is taken (±2 s): it has to be this record's video, and the steps are stretches of THAT video
//   - only the steps that have no photo get one; a photo that is there is left alone
//   - the video is only read. It is not copied into the record, and nothing about the consent or about sending the video changes
// Pure logic (the file work is passed in), unit tested.
import { coverThumb, fillThumbs, needsThumb, stepSpan } from "./domain";
import { deadSteps, dropDead, keepRecord, mergePhotos, type KeepIO, type Photos } from "./thumbkeep";
import type { Rec, Step } from "./types";

/** how far the picked video's length may be from the record's, in seconds: the length is read from the file again on this phone, and a copy that was trimmed or saved again is a little off */
export const LENGTH_SLACK_S = 2;

/** what the card says when the length does not fit (the two lengths follow as the second line) */
export const WRONG_VIDEO = "이 기록의 영상이 아닌 것 같아요 (길이가 달라요)";

export type Length = "same" | "different" | "unknown";

/**
 * Is this video the record's? Compared in milliseconds, so exactly 2 s apart still counts (62.4 - 60.4 is not exactly 2 in floating point).
 * unknown = a length that could not be read (0, negative, not a number) on either side: then nothing can be said and nothing is made.
 */
export function checkLength(recorded: number, picked: number): Length {
  if (!(recorded > 0) || !(picked > 0) || !Number.isFinite(recorded) || !Number.isFinite(picked)) return "unknown";
  return Math.round(Math.abs(recorded - picked) * 1000) <= LENGTH_SLACK_S * 1000 ? "same" : "different";
}

/** the steps that have no photo to show: none was ever made (a restored record), or its file is gone */
export const photoless = (steps: readonly Step[], alive: (uri: string | undefined) => boolean): number[] =>
  steps.flatMap((x, i) => (alive(x.thumb) ? [] : [i]));

/** does the card offer 영상에서 사진 다시 만들기? A saved record with at least one step that has no photo (the sample is never saved) */
export const canRepick = (r: Pick<Rec, "steps" | "sample">, alive: (uri: string | undefined) => boolean): boolean =>
  !r.sample && photoless(r.steps, alive).length > 0;

// the phone side of it: the same file work saving uses (thumbkeep.KeepIO), without the record's own video, plus the picked video's length
export type RepickIO = Pick<KeepIO, "exists" | "kept" | "keep" | "shots"> & {
  /** the length in seconds of the picked video, read from the file itself (0 when it cannot be read) */
  length(video: string): Promise<number>;
};

export type Outcome =
  | { kind: "made"; made: number; photos: Photos }          // made = how many steps got a photo
  | { kind: "different"; recorded: number; picked: number } // not this record's video: nothing was read from it and nothing was written
  | { kind: "unreadable" }                                  // the length of the picked video could not be read
  | { kind: "none" };                                       // nothing to make, or no photo could be made from this video

/**
 * Makes the record's missing photos from the picked video. The length is checked first and a video of another length stops here, before
 * any picture is taken. Each missing step gets its best photo around its key moment (`io.shots`, media.stepShots), and the new photos are
 * copied into the record's own folder the way saving does (keepRecord), so they stay when the cache is emptied.
 */
export async function repickFrom(r: Rec, video: string, io: RepickIO): Promise<Outcome> {
  if (r.sample) return { kind: "none" };
  const picked = await io.length(video).catch(() => 0);
  const same = checkLength(r.duration, picked);
  if (same === "unknown") return { kind: "unreadable" };
  if (same === "different") return { kind: "different", recorded: r.duration, picked };

  const dead = deadSteps(r.steps, io.exists);
  const bare = dropDead(r.steps, dead);              // from here on, a step without a photo is one that has none on it
  const miss = needsThumb(bare, new Set());
  if (!miss.length) return { kind: "none" };
  const shots = await io.shots(video, miss).catch((): string[] => []);
  const made = fillThumbs(bare, new Map(miss.map((x, k) => [stepSpan(x), shots[k]] as const).filter(([, u]) => !!u)));
  if (made === bare) return { kind: "none" };
  // the new photos are files in the cache folder: copied into the folder that stays. A copy that fails keeps the cache address, and
  // keepAll tries again at the next start (video: nothing, so the picked video is read no more than once)
  const photos: Photos = (await keepRecord({ ...r, steps: made }, { ...io, video: async () => null }).catch(() => null)) ?? { steps: made, coverPhoto: r.coverPhoto };
  const lacking = bare.flatMap((x, i) => (x.thumb ? [] : [i]));
  const count = lacking.filter((i) => !!photos.steps[i]?.thumb).length;
  return count ? { kind: "made", made: count, photos } : { kind: "none" };
}

// what repickPatch writes on the record: the photos, and (only when the cover is one of the new photos) that the server has not seen the cover
export type PhotoPatch = Partial<Pick<Rec, "steps" | "coverPhoto" | "coverSent" | "coverBad">>;

/**
 * What to write on the record as it is NOW (the work took a while): the new photos where a step is still as the work found it
 * (thumbkeep.mergePhotos), nothing at all on a record whose steps changed. The cover itself follows the usual rule (the step the person
 * chose, else the last step that has a photo); an album photo or the server's picture that the record already has stays its cover.
 * When the cover is now one of the new photos it is marked as not sent yet (coverSent/coverBad cleared), so the cover sync (cover.ts)
 * sends it; that also drops a refusal of an earlier picture. A cover that keeps its address is not sent again: the server has it.
 * null = nothing to change.
 */
export function repickPatch(cur: Rec, base: Rec, next: Photos): PhotoPatch | null {
  const m = mergePhotos(cur, base, next);
  if (!m) return null;
  const cover = coverThumb({ ...cur, steps: m.steps, coverPhoto: m.coverPhoto });
  const fresh = !!cover && m.steps.some((x, i) => x.thumb === cover && cur.steps[i].thumb !== cover);
  return {
    steps: m.steps,
    ...(m.coverPhoto !== cur.coverPhoto ? { coverPhoto: m.coverPhoto } : {}),
    ...(fresh ? { coverSent: undefined, coverBad: undefined } : {}),
  };
}

/** the records with this one's new photos written on it (every other record is the same object); the state update the provider commits */
export function withRepicked(records: Rec[], id: string, base: Rec, photos: Photos): Rec[] {
  return records.map((x) => {
    const p = x.id === id ? repickPatch(x, base, photos) : null;
    return p ? { ...x, ...p } : x;
  });
}
