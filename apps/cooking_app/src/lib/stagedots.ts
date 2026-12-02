// S15P31E109-938 (QA 11/17): the three upload dots on the home card (components/StageArt.tsx, kind "upload") did not sit evenly in a row. They were 7 px dots
// 6 px apart, each rising to its own height at its own moment, and the clock they shared was eased, so their turns came at uneven times. Now each dot sits
// centred in a cell of the same whole width, all three are the same size on one line, and they light up one after another in place on a linear clock.
// Pure numbers so they are tested without a phone (tests/stagedots.test.ts).

// dot: the dot's diameter (whole px, 6 to 9 by the picture's size); cell: the width each dot is centred in; height: the row's height
export function dotLayout(size: number) {
  const dot = Math.min(9, Math.max(6, Math.round(size * 0.1)));
  return { dot, cell: dot * 2, height: dot * 2 };
}

// where dot i's centre sits from the left of the row (the three are the same distance apart)
export const dotCentre = (size: number, i: number) => { const { cell } = dotLayout(size); return cell * i + cell / 2; };
