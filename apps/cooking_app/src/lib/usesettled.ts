// The React side of lib/settle.ts (S15P31E109-910): `true` once the screen that asks has come in (the navigator's transitionEnd, a frame later), or after
// SETTLE_MAX_MS whatever happens, and on the web a frame after the first drawing. A screen that makes something heavy (the video player, the camera) draws its
// box first and makes it when this turns true. It turns true once and stays.
import { useNavigation } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Platform } from "react-native";
import { whenSettled, type SettleIO } from "./settle";

// the part of the screen's navigation object this uses; react-navigation's types do not list the stack's own events
type Nav = { addListener: (type: "transitionEnd", cb: (e: { data?: { closing?: boolean } }) => void) => () => void };

export function useSettled(): boolean {
  const navigation = useNavigation<Nav>();
  const nav = useRef(navigation);   // read when the effect runs, so a new navigation object does not start the waiting over
  nav.current = navigation;
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    if (settled) return;
    const io: SettleIO = {
      // a screen that is leaving also tells transitionEnd (closing = true); only the one that came in counts
      onTransitionEnd: Platform.OS === "web" ? undefined : (cb) => nav.current.addListener("transitionEnd", (e) => { if (!e?.data?.closing) cb(); }),
      frame: (cb) => { const id = requestAnimationFrame(cb); return () => cancelAnimationFrame(id); },
      after: (ms, cb) => { const id = setTimeout(cb, ms); return () => clearTimeout(id); },
    };
    return whenSettled(io, () => setSettled(true));
  }, [settled]);
  return settled;
}
