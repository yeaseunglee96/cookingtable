// What the Android back key does on the three tabs (S15P31E109-891). Pure logic, no React and no device APIs, so it is unit tested
// (tests/tabback.test.ts); lib/useTabBack.ts does what it answers.
//
// The tab bar keeps a history (S15P31E109-760: 기록장 → ⚙ 설정 → back = 기록장, not 홈), and the back key on 홈 followed it: 홈 → 둘러보기 → 홈
// and then back opened 둘러보기 again instead of leaving the app. 홈 is where the app starts, so back on 홈 leaves the app, and back on 기록장
// and 둘러보기 goes to 홈. 설정 is not here: it has no button in the bar (it opens from the gear on 기록장), so it keeps the history and its
// back is still 기록장.
export type BackTab = "home" | "records" | "explore";
export type TabBack = "exit-app" | "go-home";
export const tabBack = (tab: BackTab): TabBack => (tab === "home" ? "exit-app" : "go-home");
