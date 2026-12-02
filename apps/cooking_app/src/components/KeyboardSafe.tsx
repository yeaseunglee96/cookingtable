// S15P31E109-887: the keyboard covered the login and name inputs and the page under it would not scroll (QA 11/16).
// The app draws edge-to-edge on Android (Expo SDK 58), so the window no longer shrinks for the keyboard (adjustResize does nothing);
// the screen has to make room itself. "padding" on both platforms: the ScrollView inside gets shorter and scrolls to the input.
//
// S15P31E109-893: react-native's KeyboardAvoidingView waits until the keyboard is fully up and then pads in one step, so the screen jumped.
// react-native-keyboard-controller reports the keyboard frame by frame, so the same padding now grows and shrinks with the keyboard.
// The ScrollView inside shrinks along with it and Android keeps the focused input in view (ReactScrollView.onSizeChanged calls super, which
// re-scrolls the focused child into the new height; requestChildFocus scrolls to it as well), so the screens keep their own ScrollView.
// KeyboardRoot mounts the provider once (src/app/_layout.tsx); KeyboardAvoiding picks the controller's view only below it. Without the
// provider (the web, a build that lacks the native module, a screen drawn on its own) the 887 behavior stays exactly as it was.
import { createContext, useContext, type ReactNode } from "react";
import { KeyboardAvoidingView as PlainAvoidingView, Platform, StyleSheet, type ViewProps } from "react-native";

type Controller = typeof import("react-native-keyboard-controller");

// Phone only. It is required on first use, behind a Platform check that Metro folds away for the web (so the web bundle does not carry
// the library or react-native-reanimated), and inside try/catch (an import that throws keeps the plain behavior instead of failing at start).
let controller: Controller | null | undefined;
function loadController(): Controller | null {
  if (controller !== undefined) return controller;
  controller = null;
  if (Platform.OS !== "web") {
    try { controller = require("react-native-keyboard-controller") as Controller; } catch { /* the plain behavior stays */ }
  }
  return controller;
}

// True only below KeyboardRoot's provider: the controller's views read their values from it and do nothing useful without it.
const ProviderMounted = createContext(false);

/** The keyboard-controller provider, once at the root of the app. Draws just its children on the web and where the library cannot load. */
export function KeyboardRoot({ children }: { children: ReactNode }) {
  const kc = loadController();
  if (!kc) return <>{children}</>;
  return <kc.KeyboardProvider><ProviderMounted.Provider value>{children}</ProviderMounted.Provider></kc.KeyboardProvider>;
}

/** KeyboardAvoidingView with behavior "padding": it follows the keyboard frame by frame below KeyboardRoot, and is react-native's own otherwise. */
export function KeyboardAvoiding(props: ViewProps) {
  const mounted = useContext(ProviderMounted);
  const kc = mounted ? loadController() : null;
  if (kc) return <kc.KeyboardAvoidingView behavior="padding" {...props} />;
  return <PlainAvoidingView behavior={Platform.OS === "web" ? undefined : "padding"} {...props} />;
}

export function KeyboardSafe({ children }: { children: ReactNode }) {
  if (Platform.OS === "web") return <>{children}</>;
  return <KeyboardAvoiding style={fill.box}>{children}</KeyboardAvoiding>;
}

const fill = StyleSheet.create({ box: { flex: 1 } });
