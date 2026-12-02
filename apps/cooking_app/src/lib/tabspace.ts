// Where the floating tab bar sits, shared by the bar and the tab pages (S15P31E109-510 device check).
// The pages used a fixed 120px bottom space, but on an Android phone with the 3-button navigation bar the pill sits
// 4 + 48 + 66 = 118px up, so the last row of every tab page (badges, 자동 게시) ended under the bar.
// The numbers themselves are in lib/tabcore.ts (no React, unit tested).
import { useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { barBottom, PILL_H, RAIL_MIN } from "./tabcore";

export * from "./tabcore";

/** bottom space a tab page needs so its last row can scroll clear of the bar and its fade */
export function useTabSpace(): number {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  if (width >= RAIL_MIN) return Math.max(insets.bottom, 16) + 40;
  return barBottom(insets.bottom) + PILL_H + 32;
}
