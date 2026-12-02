// The numbers of the floating tab bar, with no React and no device APIs so they are unit tested (tests/tabbar.test.ts).
// lib/tabspace.ts re-exports them and adds the hook that reads the window and the safe area.

export const RAIL_MIN = 840;          // a window this wide gets the rail on the left instead of the pill
export const BAR_H = 66;              // the pill and the 찍기 circle
export const PILL_H = 66;             // one line of label under the icon (S15P31E109-760), the same height as the 찍기 circle so the two line up
export const barBottom = (insetBottom: number) => Math.max(insetBottom, 12) + 4;

// the tab labels (S15P31E109-760): one line, 15px, centred under the icon. The phone's larger-text setting may grow them by 10%.
export const TAB_LABEL = { fontSize: 15, lineHeight: 20, fontWeight: "600", textAlign: "center" } as const;
export const TAB_LABEL_MAX_SCALE = 1.1;
export const TAB_COUNT = 3;                                 // 홈, 내 요리, 둘러보기 (설정 has no button in the bar)
const PILL_PAD = 6, SIDE = 16, SHOOT_GAP = 10;               // the same numbers the bar uses (app/(tabs)/_layout.tsx)
/** one tab's width on a phone this wide: the pill between the left margin and the 찍기 circle, minus its padding, shared by the tabs */
export function tabWidth(win: number): number {
  const barW = Math.min(win - 2 * SIDE, 488), side = (win - barW) / 2;
  const pill = win - side - (side + BAR_H + SHOOT_GAP);
  return (pill - 2 * PILL_PAD) / TAB_COUNT;
}
/** how wide a label of this many Korean syllables gets at the largest size the phone's setting can give it (a syllable is about 1em) */
export const labelWidth = (syllables: number) => syllables * TAB_LABEL.fontSize * TAB_LABEL_MAX_SCALE;
