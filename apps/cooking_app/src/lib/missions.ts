// Weekly missions: three per week (Monday–Sunday), rotated from a fixed pool so every week asks for different dishes.
// Each mission counts this week's records whose dish name matches; its bonus is added once (Data.missions keeps "week:id").
// The pool leans on dish types the team dataset has few of (stews, noodles, soups), to even out what gets collected.
import type { Rec } from "./types";

export type Mission = { id: string; title: string; hint: string; test: RegExp; goal: number; points: number };

const POOL: Mission[] = [
  { id: "stew", title: "찌개 주간", hint: "김치찌개·된장찌개 등 찌개를 처음부터 끝까지 찍기", test: /찌개|전골/, goal: 1, points: 300 },
  { id: "noodle", title: "면 요리", hint: "라면·파스타·우동 등 면 요리 찍기", test: /면|파스타|우동|국수|스파게티/, goal: 1, points: 200 },
  { id: "rice", title: "볶음밥 두 번", hint: "볶음밥·필라프·리조또를 두 번 기록하기", test: /볶음밥|필라프|리조또/, goal: 2, points: 250 },
  { id: "soup", title: "국물 요리", hint: "국·탕·수프를 찍기", test: /국$|국 |탕|수프|스프/, goal: 1, points: 300 },
  { id: "egg", title: "달걀 요리", hint: "계란말이·스크램블 등 달걀 요리 찍기", test: /계란|달걀|오믈렛|스크램블/, goal: 1, points: 150 },
  { id: "meat", title: "고기 볶음", hint: "불고기·제육·닭고기 볶음 찍기", test: /불고기|제육|닭|고기/, goal: 1, points: 200 },
  { id: "three", title: "이번 주 3번", hint: "어떤 요리든 이번 주에 3번 기록하기", test: /.*/, goal: 3, points: 300 },
];

// Monday of the week containing `d`, as YYYY-MM-DD (local calendar date)
export function weekStart(d: Date): string {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
}

export function thisWeek(today = new Date()): Mission[] {
  const n = Math.floor(new Date(weekStart(today)).getTime() / (7 * 86400000));
  return [0, 1, 2].map((k) => POOL[(n * 3 + k) % POOL.length]);
}

export function progress(records: Rec[], m: Mission, today = new Date()): number {
  const from = weekStart(today);
  return Math.min(m.goal, records.filter((r) => r.date >= from && m.test.test(r.dish)).length);
}

export const missionKey = (m: Mission, today = new Date()) => `${weekStart(today)}:${m.id}`;

// missions completed now that had not been rewarded yet
export function newMissions(records: Rec[], done: string[], today = new Date()): Mission[] {
  return thisWeek(today).filter((m) => !done.includes(missionKey(m, today)) && progress(records, m, today) >= m.goal);
}
