// S15P31E109-507 D4-B (5060): follow the phone's "larger text" setting, but only up to 1.3x, so big-text users get bigger
// type without words being cut off. The web follows the browser's own zoom, so nothing is needed there (fontcap.native.ts
// does the phone side).
export const MAX_FONT_SCALE = 1.3;
export function capFontScale() { /* web: nothing to do */ }
