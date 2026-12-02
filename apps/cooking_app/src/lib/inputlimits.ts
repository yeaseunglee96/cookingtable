// How much the person may type into the boxes of the step screens, and how tall a box that wraps may grow (S15P31E109-883, QA 11/16: the step
// name box took any length, and the boxes that wrap had no height limit). One place, so the screens and tests/inputlimits.test.ts agree.
// The other boxes keep the limits they already had: dish name 30, recipe info 300 · 60 · 120, the feedback boxes 500 and 1000 (the server's).
export const STEP_NAME_MAX = 40;      // 단계 이름 (the fix view of a step)
export const BOX_MAX_HEIGHT = 140;    // a box that wraps stops growing here and scrolls inside, so one long text cannot push the screen down
