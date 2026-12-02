// S15P31E109-882: keeping a copy of the picked or filmed video under the record id (store.putVideo). Pure (the file work is passed in), so it is unit tested.
// The copy is asynchronous in expo-file-system 58, but putVideo did not wait for it: a full phone, or the app being closed in the middle, left a record with no
// video (or half of one) while the save said "저장했어요", and the card later said "영상은 찍은 휴대폰에만 있어요" on the phone it was filmed with. Waiting for the copy
// and looking at what arrived turns that into an error the person is told about.
// It never deletes the source: saving a record again passes the kept copy as its own source (the draft opened from the analysis result points at it), and copying
// a file over itself with overwrite would erase it. Only a destination that did not arrive whole is removed.
export type CopyIO = {
  srcUri: string;
  destUri: string;
  /** bytes of the source or of what is at the destination; null when the phone cannot say or there is nothing */
  size: (which: "src" | "dest") => number | null;
  /** copies the source over the destination and waits for it to be done */
  copy: () => Promise<void>;
  /** deletes the destination (only ever called for a copy that did not arrive whole) */
  removeDest: () => void;
};

/** "kept" = the copy was already there whole; "copied" = copied now. Throws when the copy fails or arrives short; the half copy is removed first. */
export async function keepVideoCopy(io: CopyIO): Promise<"kept" | "copied"> {
  if (io.srcUri === io.destUri) return "kept";
  const src = io.size("src"), had = io.size("dest");
  if (src && had && had === src) return "kept";
  const discard = () => { try { io.removeDest(); } catch { /* nothing more to do */ } };
  try { await io.copy(); } catch (e) { discard(); throw e; }
  const now = io.size("dest");
  if (!now || (src && now !== src)) { discard(); throw new Error("the video copy did not arrive whole"); }
  return "copied";
}
