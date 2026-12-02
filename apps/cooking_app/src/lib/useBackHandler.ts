// The Android back key for one screen (S15P31E109-760). `handler` answers true when it dealt with the key (the screen stays where it is),
// false to let the usual back happen. It listens only while the screen is the one in front: a screen that is still in the stack under
// another one must not catch that screen's back key. The web has no back key event (BackHandler does nothing there); the browser's back
// button and the on-screen arrows go through the router as before. What each screen decides is in lib/backplan.ts.
import { useFocusEffect } from "expo-router";
import { useCallback, useRef } from "react";
import { BackHandler } from "react-native";

export function useBackHandler(handler: () => boolean) {
  const latest = useRef(handler);
  latest.current = handler;
  useFocusEffect(useCallback(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => latest.current());
    return () => sub.remove();
  }, []));
}
