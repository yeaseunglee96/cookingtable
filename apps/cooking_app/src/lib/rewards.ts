// Badges for coming back: streaks and record counts. Pure, so it is unit tested.
// A badge's points are added once, the first time it is earned (Data.badges keeps the ids).
import { streak } from "./domain";
import type { Rec } from "./types";

// desc says what was done once it is earned; cond says what it takes (shown when the badge is tapped, S15P31E109-886)
export type Badge = { id: string; title: string; desc: string; cond: string; points: number; test: (r: Rec[], today: Date) => boolean };

const best = (records: Rec[]) => {
  // the longest run of consecutive days in the whole history, not only up to today
  const days = [...new Set(records.map((r) => r.date))].sort();
  let run = 0, top = 0, prev = "";
  for (const d of days) {
    const next = prev && new Date(new Date(prev).getTime() + 86400000).toISOString().slice(0, 10);
    run = next === d ? run + 1 : 1;
    top = Math.max(top, run);
    prev = d;
  }
  return top;
};

export const BADGES: Badge[] = [
  { id: "first", title: "첫 기록", desc: "요리를 처음 기록했어요", cond: "요리를 처음 기록하면 받아요", points: 50, test: (r) => r.length >= 1 },
  { id: "five", title: "기록 5편", desc: "요리 5편을 기록했어요", cond: "요리를 5편 기록하면 받아요", points: 100, test: (r) => r.length >= 5 },
  { id: "ten", title: "기록 10편", desc: "요리 10편을 기록했어요", cond: "요리를 10편 기록하면 받아요", points: 200, test: (r) => r.length >= 10 },
  { id: "streak3", title: "3일 연속", desc: "3일 연속 요리를 기록했어요", cond: "3일 연속으로 요리를 기록하면 받아요", points: 100, test: (r) => best(r) >= 3 },
  { id: "streak7", title: "7일 연속", desc: "일주일 내내 기록했어요", cond: "7일 연속으로 요리를 기록하면 받아요", points: 300, test: (r) => best(r) >= 7 },
  { id: "streak14", title: "14일 연속", desc: "2주 연속 기록했어요", cond: "14일 연속으로 요리를 기록하면 받아요", points: 600, test: (r) => best(r) >= 14 },
  { id: "fixer", title: "꼼꼼한 검수자", desc: "단계 경계를 10곳 이상 고쳤어요", cond: "단계 경계를 10곳 이상 고치면 받아요", points: 150, test: (r) => r.reduce((n, x) => n + x.steps.filter((s) => s.wrong || s.edited).length, 0) >= 10 },
];

// badges earned now that were not earned before
export function newBadges(records: Rec[], have: string[], today = new Date()): Badge[] {
  return BADGES.filter((b) => !have.includes(b.id) && b.test(records, today));
}

// the next badge to aim for, for the home screen
export function nextGoal(records: Rec[], today = new Date()): string {
  const s = streak(records, today);
  if (records.length === 0) return "첫 요리를 기록하면 '첫 기록' 배지 +50점";
  if (best(records) < 3) return `오늘도 찍으면 ${s + 1}일 연속 · 3일 연속 배지 +100점`;
  if (best(records) < 7) return `${s}일 연속 중 · 7일 연속 배지 +300점`;
  return `${s}일 연속 중 · 14일 연속 배지 +600점`;
}

// cook level from the number of saved records (S15P31E109-319): a title to show and how many records to the next one
const LEVELS: [number, string][] = [[0, "새싹 요리사"], [1, "초보 요리사"], [3, "집밥 요리사"], [7, "손맛 요리사"], [15, "동네 셰프"], [30, "쿠킹테이블 셰프"]];
export function level(records: Rec[]): { lv: number; title: string; toNext: number } {
  const n = records.length;
  const i = LEVELS.findLastIndex(([min]) => n >= min);
  const next = LEVELS[i + 1];
  return { lv: i + 1, title: LEVELS[i][1], toNext: next ? next[0] - n : 0 };
}

// this week Monday..Sunday: whether something was saved that day (dates are local YYYY-MM-DD like Rec.date)
export function weekDots(records: Rec[], today = new Date()): { day: string; on: boolean; today: boolean }[] {
  const d0 = new Date(today); d0.setHours(12, 0, 0, 0); d0.setDate(d0.getDate() - ((d0.getDay() + 6) % 7));
  const have = new Set(records.map((r) => r.date));
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const t = iso(today);
  return ["월", "화", "수", "목", "금", "토", "일"].map((day, i) => {
    const d = new Date(d0); d.setDate(d0.getDate() + i);
    return { day, on: have.has(iso(d)), today: iso(d) === t };
  });
}

// how far along a badge is, for locked badges on the record book ("7일 연속 4/7일")
export function badgeProgress(id: string, records: Rec[]): { now: number; goal: number; unit: string } {
  const fixesN = records.reduce((n, x) => n + x.steps.filter((s) => s.wrong || s.edited).length, 0);
  const table: Record<string, [number, number, string]> = {
    first: [records.length, 1, "편"], five: [records.length, 5, "편"], ten: [records.length, 10, "편"],
    streak3: [best(records), 3, "일"], streak7: [best(records), 7, "일"], streak14: [best(records), 14, "일"], fixer: [fixesN, 10, "곳"],
  };
  const [now, goal, unit] = table[id] ?? [0, 1, ""];
  return { now: Math.min(now, goal), goal, unit };
}

// What the sheet shows when a badge is tapped (S15P31E109-886: tapping a badge did nothing): what it takes, its points, and either the day it was
// earned or how far along it is. Pure, so it is unit tested; components/BadgeSheet.tsx draws it.
// at = Data.badgeAt[id], the day of the record that earned it (YYYY-MM-DD); a badge brought back from the server has no day.
export type BadgeDetail = {
  id: string; title: string; condition: string; points: number; earned: boolean;
  earnedOn?: string;
  progress?: { now: number; goal: number; unit: string; left: number; pct: number; text: string };
};
const MORE: Record<string, string> = { "일": "더 이어 기록하면", "편": "더 기록하면", "곳": "더 고치면" };
export function badgeDetail(b: Badge, records: Rec[], have: string[], at?: string): BadgeDetail {
  const base = { id: b.id, title: b.title, condition: b.cond, points: b.points, earned: have.includes(b.id) };
  if (base.earned) return at ? { ...base, earnedOn: at } : base;
  const p = badgeProgress(b.id, records), left = p.goal - p.now;
  // the goal is met but the badge is not in the list yet: the next saved record hands it out (newBadges looks at every record)
  const text = left > 0 ? `${left}${p.unit} ${MORE[p.unit] ?? "더 하면"} 받아요` : "조건을 채웠어요. 다음 기록을 저장하면 받아요";
  return { ...base, progress: { ...p, left, pct: Math.round((100 * p.now) / p.goal), text } };
}
