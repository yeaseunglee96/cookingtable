// S15P31E109-507 D4-B (5060): follow the phone's "larger text" setting, but only up to 1.3x.
// React Native has no app-wide maxFontSizeMultiplier, and React 19 dropped defaultProps on function components, so the
// Text and TextInput modules get a thin wrapper that adds the cap. `import { Text } from "react-native"` reads the module
// each time through a getter, so every screen picks the wrapper up. A screen can still pass its own value.
import { createElement } from "react";

export const MAX_FONT_SCALE = 1.3;
let done = false;

export function capFontScale() {
  if (done) return;
  done = true;
  for (const mod of [require("react-native/Libraries/Text/Text"), require("react-native/Libraries/Components/TextInput/TextInput")]) {
    const Orig = mod?.default;
    if (!Orig) continue;
    const Capped = (props: Record<string, unknown>) => createElement(Orig, { maxFontSizeMultiplier: MAX_FONT_SCALE, ...props });
    Object.assign(Capped, Orig);   // keeps statics such as TextInput.State
    Capped.displayName = Orig.displayName || Orig.name || "Text";
    try { mod.default = Capped; } catch { /* read-only export: the phone's own scale applies unchanged */ }
  }
}
