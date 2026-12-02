// Recipick theme shared by every screen: warm cream paper, cocoa ink, carrot orange (from the 10-29 wireframe v1).
// S15P31E109-367 (team UI book, /design/): every text colour reads at 4.5:1 or more on bg, card and sunk — ink3 was
// #9a877b (3.2:1) and white on the orange button was 4.3:1. Text uses three weights only: regular, 600 and 700.
import { StyleSheet } from "react-native";

export const C = {
  // S15P31E109-507 D11-B (5060): body text one step darker in the same cocoa hue, #6b564a → #5e4a3f, so reading text clears the
  // UI book v2 line (#505050 or darker). ink3 (small helper text) already beats the #767676 floor and stays.
  bg: "#fbf7f3", card: "#ffffff", sunk: "#f4eee8", ink: "#2b1d14", ink2: "#5e4a3f", ink3: "#776458", line: "#ede3da",
  brand: "#c9440d",
  // input hints ("예: …") — clearly lighter than typed text so an empty field does not look filled (진미리 -378)
  hint: "#b3a396", brandInk: "#a63408", brandSoft: "#fdece2", green: "#1f7a52", greenSoft: "#e6f4ec",
};

export const FONT = { regular: "Pretendard", bold: "PretendardBold" } as const;

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  // tab screens sit under the floating tab bar (S15P31E109-378) and leave room so the last row is not hidden
  // -486: the bar now sits 14px higher on phones, so the room under the last row grows with it
  tabPage: { paddingBottom: 140 },
  // -381 (UI 교과서 버튼 최소 높이): a text link keeps its place but its touch area grows to about 44px.
  // hitSlop does nothing on the web, so the extra area is padding cancelled by a negative margin.
  tap: { paddingVertical: 12, marginVertical: -12 },
  // -383 (Toss-style touch feedback): everything you can press answers the finger — text, icons and rows dim,
  // cards and big round buttons also sink a little
  pressed: { opacity: 0.6 },
  pressedCard: { opacity: 0.85, transform: [{ scale: 0.98 }] },
  page: { paddingHorizontal: 20, paddingBottom: 40, gap: 14, width: "100%", maxWidth: 520, alignSelf: "center" },
  eyebrow: { fontSize: 13, fontFamily: FONT.bold, color: C.ink3 },
  title: { fontSize: 26, fontFamily: FONT.bold, color: C.ink, letterSpacing: -0.6 },
  h2: { fontSize: 18, fontFamily: FONT.bold, color: C.ink, letterSpacing: -0.3 },
  body: { fontFamily: FONT.regular, fontSize: 15, color: C.ink2, lineHeight: 22 },
  small: { fontFamily: FONT.regular, fontSize: 13, color: C.ink3 },
  card: { backgroundColor: C.card, borderRadius: 18, borderWidth: 1, borderColor: C.line, padding: 16, gap: 10 },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  // S15P31E109-874 (C-19): a minimum, not a fixed height. With the phone's larger text (the app allows up to 1.3x) a fixed 46
  // cut the letters; now the box grows with them and stays 46 at the normal size.
  input: { fontFamily: FONT.regular, minHeight: 46, borderRadius: 10, borderWidth: 1, borderColor: C.line, paddingHorizontal: 12, fontSize: 15, color: C.ink, backgroundColor: C.card },
});
