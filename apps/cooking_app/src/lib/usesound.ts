// The React side of lib/soundpref.ts (S15P31E109-897): is a Player's sound on, what its button does, and keeping the choice on the phone.
// What wins over what, the keys and the defaults are in soundpref.ts (unit tested); this only ties them to React state and AsyncStorage.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useCallback, useEffect, useState } from "react";
import { createSoundStore, keptFor, preloadSounds, resolveSound, type SoundContext, type SoundInput } from "./soundpref";

// one store for the whole run: the phone's storage is read once per screen and the answer is remembered here
export const soundStore = createSoundStore(AsyncStorage);

// S15P31E109-910: the app reads every screen's kept choice a moment after its start (app/_layout.tsx). A screen that is opened before that has finished
// simply asks for itself, as before; every call is best effort (the store never throws).
export const preloadSound = (): Promise<void> => preloadSounds(soundStore);

/**
 * `context`: the screen whose last choice is kept. `forced`: the caller decided (sound on?), so nothing is read or kept. With neither the sound is off.
 * `ready` is false until the kept choice has been read (only the first video of a screen in a run waits). `set` is what the button does; it also keeps
 * the choice for the screen.
 */
export function useSound(context: SoundContext | undefined, forced: boolean | undefined): { on: boolean; ready: boolean; set: (on: boolean) => void } {
  const keeps = keptFor(context, forced);
  const [pressed, setPressed] = useState<SoundInput["pressed"]>();
  const [, reread] = useState(0);
  const remembered = keeps ? soundStore.peek(keeps) : undefined;
  useEffect(() => {
    if (!keeps || remembered !== undefined) return;
    let alive = true;
    void soundStore.load(keeps).then(() => { if (alive) reread((n) => n + 1); });   // the answer is in the store now: draw again
    return () => { alive = false; };
  }, [keeps, remembered]);
  const { on, ready } = resolveSound({ context, forced, remembered, pressed });
  const set = useCallback((next: boolean) => {
    setPressed({ context, forced, on: next });
    if (keeps) void soundStore.save(keeps, next);
  }, [context, forced, keeps]);
  return { on, ready, set };
}
