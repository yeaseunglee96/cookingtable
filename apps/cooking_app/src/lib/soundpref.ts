// 영상 소리 켜기·끄기 (S15P31E109-897). The player used to be muted for every video except the short made on the server ("every other video stays
// silent", -534), so a person who opened the video they had filmed heard nothing although the file has its sound. Now a button over the video turns the
// sound on and off, each screen starts from its own state, and the last choice for a screen is kept on the phone.
// Pure rules and a small store that is given the phone's storage (AsyncStorage in lib/usesound.ts, a Map in tests/soundpref.test.ts). No React and no
// device APIs, so it is unit tested (tests/soundpref.test.ts). components/Player.tsx draws the button and applies the answer.

/** where a video is played and the person's choice is remembered: 영상 보기, 단계 확인·고치기, 단계별 보기 (요리 모드·따라 찍기) */
export type SoundContext = "watch" | "review" | "cook";
export const SOUND_CONTEXTS: readonly SoundContext[] = ["watch", "review", "cook"];

/**
 * What a screen starts with when nothing is remembered. A video the person opened to watch, or to check their steps, has its sound on.
 * 단계별 보기 also starts with sound (QA 11/17: the preview had sound but the actual steps did not).
 * An explicitly saved mute choice still wins; silent source files cannot gain an audio track here.
 */
export const SOUND_DEFAULT: Record<SoundContext, boolean> = { watch: true, review: true, cook: true };

/** the sound a player has when it has no screen to ask: none (a preview in a feed or a list stays silent) */
export const soundDefault = (ctx?: SoundContext): boolean => (ctx ? SOUND_DEFAULT[ctx] : false);

/** one key per screen, so a choice made while cooking does not change how 영상 보기 starts */
export const soundKey = (ctx: SoundContext) => `recipick-sound-${ctx}`;

/** a stored value: "1" = sound on, "0" = sound off, anything else (nothing, or a value this build did not write) = nothing remembered */
export const parseSound = (raw: unknown): boolean | undefined => (raw === "1" ? true : raw === "0" ? false : undefined);
export const serializeSound = (on: boolean): string => (on ? "1" : "0");

/** the screen whose kept choice is read and written: none when the caller decided the sound itself (Player's `muted`), so nothing is read or kept then */
export const keptFor = (context?: SoundContext, forced?: boolean): SoundContext | undefined => (forced === undefined ? context : undefined);

export type SoundInput = {
  context?: SoundContext;       // the screen whose last choice is remembered
  forced?: boolean;             // the caller decided (Player's `muted`, turned around): sound on?
  remembered?: boolean | null;  // read from the phone: true/false = the last choice, null = nothing kept, undefined = not read yet
  pressed?: { context?: SoundContext; forced?: boolean; on: boolean };   // the button, pressed during this view, and what `context` and `forced` were then
};

/**
 * Is the sound on, and is that known yet? What the person pressed during this view wins (unless `context` or `forced` has changed since: a press made
 * for another screen or another caller's decision does not count); then what the caller decided; then the last choice kept for the screen; then the
 * screen's default. Until the kept choice has been read (the first video of a run) it is not known: `ready` is false and the player stays silent, so a
 * person who turned the sound off is not greeted by a moment of sound.
 */
export function resolveSound(i: SoundInput): { on: boolean; ready: boolean } {
  const p = i.pressed;
  if (p && p.context === i.context && p.forced === i.forced) return { on: p.on, ready: true };
  if (i.forced !== undefined) return { on: i.forced, ready: true };
  if (!i.context) return { on: false, ready: true };
  if (i.remembered === undefined) return { on: SOUND_DEFAULT[i.context], ready: false };
  return { on: i.remembered ?? SOUND_DEFAULT[i.context], ready: true };
}

/** the button's name is what pressing it does */
export const soundLabel = (on: boolean): string => (on ? "소리 끄기" : "소리 켜기");

/**
 * What the pill over 단계별 보기's video says. S15P31E109-910: the steps now go on by themselves, so while it runs the pill says that and how to stop it (it said
 * "이 단계만 반복" before, and "타이머를 누르면 영상도 움직여요" while the timer was stopped); it still says "소리 없음" while the sound is off.
 * `run` is lib/cookflow.ts RunState: "starting" = the screen still comes in or the camera is getting ready, "stopped" = the person stopped it (or the last
 * step has ended). The video only moves while it runs (-884).
 */
export const cookLoopNote = (run: "starting" | "running" | "stopped", sound: boolean): string =>
  // S15P31E109-938 (장효준 11/17): 도는 동안의 안내("알아서 다음 단계로 넘어가요 · 화면을 누르면 멈춰요 · 소리 없음")는 뺀다. 빈 글이면 화면이 알약을 그리지 않는다
  run === "running" && sound !== undefined ? ""
    : run === "stopped" ? "멈췄어요 · 화면을 누르면 이어서 가요" : "곧 시작해요";

export type KV = { getItem(k: string): Promise<string | null>; setItem(k: string, v: string): Promise<void> };

/**
 * The kept choices. Each screen is read from the phone once per run and remembered here, so the next video of that screen knows at once (no moment
 * without the button); a choice is written through (the next read is not behind the write). Every call is best effort: a storage that cannot be read
 * or written means "nothing remembered", never an error on the way to playing a video.
 */
export function createSoundStore(kv: KV) {
  const seen = new Map<SoundContext, boolean | null>();   // true/false = the last choice, null = read and nothing kept
  return {
    /** what is known without waiting: true/false = the last choice, null = nothing kept, undefined = not read yet */
    peek(ctx: SoundContext): boolean | null | undefined { return seen.get(ctx); },
    /** the last choice for a screen, or undefined when none is kept (or the phone's storage cannot be read: then it is not asked again this run) */
    async load(ctx: SoundContext): Promise<boolean | undefined> {
      const known = seen.get(ctx);
      if (known !== undefined) return known ?? undefined;
      let value: boolean | undefined;
      try { value = parseSound(await kv.getItem(soundKey(ctx))); } catch { value = undefined; }
      // a choice pressed while the read was still running is newer than what the read found
      if (seen.has(ctx)) return seen.get(ctx) ?? undefined;
      seen.set(ctx, value ?? null);
      return value;
    },
    /** keep the choice: known at once in this run, and written to the phone */
    async save(ctx: SoundContext, on: boolean): Promise<void> {
      seen.set(ctx, on);
      try { await kv.setItem(soundKey(ctx), serializeSound(on)); } catch { /* storage blocked: the choice lasts this run */ }
    },
  };
}

/**
 * S15P31E109-910: reads the kept choice of every screen, once each. The app does it a moment after its start, so that the first video of a run finds the
 * answers already known (its screen then neither asks the phone's storage while it opens nor waits, silent and without its button, for the answer).
 */
export const preloadSounds = (store: { load(ctx: SoundContext): Promise<boolean | undefined> }): Promise<void> =>
  Promise.all(SOUND_CONTEXTS.map((ctx) => store.load(ctx))).then(() => undefined);
