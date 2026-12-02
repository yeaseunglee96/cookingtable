// Pure logic shared by every screen: example step split, step editing, streak/points,
// and the Korean post drafts for blog / SNS / cafe. No React, no device APIs, so it is unit tested.
import type { Info, Rec, Step } from "./types";
import { cafeBlocks } from "./cafevoice";
import { fill, kitOf, numText, stepHeading, verbTable, type Register } from "./poststyle";
import { personaOf, type Persona, type Tone } from "./stylecore";

export const POINTS = { video: 100, fix: 50, mark: 20 };
export const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const mins = (s: number) => Math.max(1, Math.round(s / 60));

// ---------- placeholder analysis (S1~S4 not connected yet) ----------
const LABELS = ["불 켜고 예열하기", "재료 손질·넣기", "볶기·섞기", "양념 넣기", "끓이거나 익히기", "그릇에 담기"];
export function exampleSteps(duration: number): Step[] {
  const n = duration < 40 ? 3 : duration < 120 ? 4 : duration < 300 ? 5 : 6;
  const picks = n === 3 ? [0, 2, 5] : n === 4 ? [0, 1, 2, 5] : n === 5 ? [0, 1, 2, 3, 5] : [0, 1, 2, 3, 4, 5];
  const cuts = [0];
  for (let i = 1; i < n; i++) cuts.push((duration * i) / n);
  cuts.push(duration);
  return picks.map((li, i) => ({ label: LABELS[li], start: cuts[i], end: cuts[i + 1], wrong: false }));
}
// -510 (phone check): a blog post, cafe post or SNS card was written for a video of a restaurant table — a record with
// no steps, a single "단계 1" over the whole video (could not be read, not split by hand), or the old made-up split
// above. Those are not recipes, so sharing waits until the steps are real. null = can share.
const DEFAULT_NAME = /^단계\s*\d+$/;
export type ShareBlock = "empty" | "unnamed" | "example";
export function shareBlock(r: { steps: { label: string }[]; sample?: boolean }): ShareBlock | null {
  if (r.sample) return null;
  if (!r.steps.length) return "empty";
  if (r.steps.length < 2 || r.steps.some((x) => DEFAULT_NAME.test(x.label.trim()))) return "unnamed";
  // "모두 맞아요" or a moved boundary on those made-up names does not make them this dish's steps; renaming one does
  if (r.steps.every((x) => LABELS.includes(x.label))) return "example";
  return null;
}
// a saved record's steps cannot be changed any more, so the text says what it is, and (before saving) what to do
export const SHARE_BLOCK_TEXT: Record<ShareBlock, string> = {
  empty: "단계가 없는 기록이라\n공유 글을 만들 수 없어요.",
  unnamed: "단계가 하나뿐이거나 이름이 없어서\n공유 글을 만들 수 없어요.",
  example: "예전 버전이 예시로 붙인 단계라\n이 요리의 실제 단계와 달라요.\n그래서 공유 글을 만들 수 없어요.",
};
export const SHARE_BLOCK_FIX = "결과 화면으로 돌아가 단계를 2개 이상 나누고\n이름을 붙이면 공유할 수 있어요.";
// the representative moment of a step: 60% of the way through it
export const keyTime = (s: Step) => (s.key != null && s.key >= s.start && s.key < s.end ? s.key : s.start + (s.end - s.start) * 0.6);

// ---------- result editing: returns a new list, never mutates ----------
// the cut itself, on a list the caller has already copied: step i keeps its start and ends at `mid`, a new step with the same name runs from `mid`
// to where step i ended. Both halves are marked edited and unconfirmed, and lose their photo. Used by the middle split (editStep) and by
// splitAt (the scene on screen), so the two cut the same way.
function cutAt(st: Step[], i: number, mid: number): Step[] {
  const s = st[i];
  st.splice(i + 1, 0, { ...s, label: s.label, start: mid, wrong: false, edited: true, confirmed: false, thumb: undefined });
  s.end = mid;
  s.edited = true;
  s.confirmed = false;
  // -486: the old photo may have come from the half that moved to the new step
  s.thumb = undefined;
  return st;
}
export type EditOp = "earlier" | "later" | "split" | "merge";
export function editStep(steps: Step[], op: EditOp, i: number): Step[] {
  const st = steps.map((x) => ({ ...x }));
  const s = st[i];
  if (!s) return steps;
  if (op === "earlier" || op === "later") {
    const prev = st[i - 1];
    const t = s.start + (op === "earlier" ? -1 : 1);
    if (!prev || t <= prev.start + 1 || t >= s.end - 1) return steps;
    s.start = prev.end = t;
    s.edited = prev.edited = true;
    s.confirmed = prev.confirmed = false;
    // -486: both steps now cover a different stretch, so their photos are taken again (the result screen fills them)
    s.thumb = prev.thumb = undefined;
  } else if (op === "split") {
    const mid = Math.round((s.start + s.end) / 2);
    if (mid - s.start < 1 || s.end - mid < 1) return steps;
    cutAt(st, i, mid);
  } else {
    const next = st[i + 1];
    if (!next || s.end !== next.start) return steps;
    s.end = next.end;
    s.edited = true;
    s.confirmed = false;
    st.splice(i + 1, 1);
  }
  return st;
}
// 여기서 나누기 (S15P31E109-799): the same cut as editStep's "split", at `t` seconds (the scene on screen) instead of the middle. t snaps to the
// 0.5 s grid like every boundary, and each half keeps at least 1 s, so a time too close to either end of the step (or outside it) cuts nothing:
// the same list comes back, which is how a button is greyed out (canSplitAt). Both halves keep the step's name; the review journal's
// "split" rule (a step becomes two with the same name that meet at the cut) holds for any cut time.
export function splitAt(steps: Step[], i: number, t: number): Step[] {
  const s = steps[i];
  if (!s || !Number.isFinite(t)) return steps;
  const at = Math.round(t * 2) / 2;
  if (at - s.start < 1 || s.end - at < 1) return steps;
  return cutAt(steps.map((x) => ({ ...x })), i, at);
}
export const canSplitAt = (steps: Step[], i: number, t: number) => splitAt(steps, i, t) !== steps;
// drag the boundary between step i-1 and step i to t seconds (timeline editing);
// keeps at least 1 s on both sides and snaps to 0.5 s; returns the same list when nothing changes
export function moveBoundary(steps: Step[], i: number, t: number): Step[] {
  const prev = steps[i - 1], cur = steps[i];
  if (!prev || !cur || prev.end !== cur.start) return steps;
  const snapped = Math.round(Math.min(Math.max(t, prev.start + 1), cur.end - 1) * 2) / 2;
  if (snapped === cur.start) return steps;
  // -486: a moved boundary changes what both steps show, so their photos are taken again
  return steps.map((x, j) => (j === i - 1 ? { ...x, end: snapped, edited: true, confirmed: false, thumb: undefined } : j === i ? { ...x, start: snapped, edited: true, confirmed: false, thumb: undefined } : x));
}
// S15P31E109-883: the steps cover the whole video, one after the other, and an edit never leaves a stretch with no step. A boundary between two
// steps is shared (moveBoundary), so it moves both; the video's own start and end belong to the first and the last step and do not move. What is
// left for moveEdge is an edge with a gap beside it, a gap that was already there (an older draft, a split that did not reach the end of the
// video): it can grow OUT into that gap, up to the neighbour or the video's edge, and so closes it. It never moves IN: the stretch it let go of
// would be left with no step (dragging the end of the last step inward left the end of the video unlabeled).
export function moveEdge(steps: Step[], i: number, edge: "start" | "end", t: number, duration: number): Step[] {
  const cur = steps[i];
  if (!cur) return steps;
  const low = edge === "start" ? (steps[i - 1]?.end ?? 0) : cur.start + 1;
  const high = edge === "start" ? cur.end - 1 : (steps[i + 1]?.start ?? duration);
  if (high < low) return steps;
  const target = Math.min(high, Math.max(low, Math.round(t * 2) / 2));
  // outwards only: the start earlier, the end later (equal = nothing moves, which is also where the video's own start and end stay)
  if (edge === "start" ? target >= cur.start : target <= cur.end) return steps;
  return steps.map((x, j) => j === i ? { ...x, [edge]: target, edited: true, confirmed: false, thumb: undefined } : x);
}
// how many seconds the start (earlier) or the end (later) of step i can still grow into room that no step covers: up to the neighbour, or to
// the video's own start or end. 0 = no gap there: a joined neighbour (the boundary moves with moveBoundary) or the video's own edge (fixed).
// The timeline draws a handle for such an edge only when this is more than 0.
export function edgeRoom(steps: Step[], i: number, edge: "start" | "end", duration: number): number {
  const cur = steps[i];
  if (!cur) return 0;
  const room = edge === "start" ? cur.start - (steps[i - 1]?.end ?? 0) : (steps[i + 1]?.start ?? duration) - cur.end;
  return room > 0 ? room : 0;
}
// Keeps the step's length and moves the steps joined to it, which keep the boundary they share with it. S15P31E109-883: the side it leaves has
// to be taken over by a joined neighbour, or that stretch would be left with no step. So the first step cannot move later and the last cannot move
// earlier (nothing joins them on that side: the video's own start and end stay), and a step with a gap beside it cannot move away from the gap
// (towards it is fine: that closes the gap).
export function moveSegment(steps: Step[], i: number, start: number, duration: number): Step[] {
  const cur = steps[i], prev = steps[i - 1], next = steps[i + 1];
  if (!cur) return steps;
  const length = cur.end - cur.start;
  const joinedPrev = !!prev && prev.end === cur.start;
  const joinedNext = !!next && next.start === cur.end;
  const low = prev ? (joinedPrev ? prev.start + 1 : prev.end) : 0;
  const high = (next ? (joinedNext ? next.end - 1 : next.start) : duration) - length;
  if (high < low) return steps;
  const target = Math.min(high, Math.max(low, Math.round(start * 2) / 2));
  if (target === cur.start) return steps;
  if (target > cur.start ? !joinedPrev : !joinedNext) return steps;
  return steps.map((x, j) => j === i ? { ...x, start: target, end: target + length, edited: true, confirmed: false, thumb: undefined }
    : j === i - 1 && joinedPrev ? { ...x, end: target, edited: true, confirmed: false, thumb: undefined }
    : j === i + 1 && joinedNext ? { ...x, start: target + length, edited: true, confirmed: false, thumb: undefined } : x);
}
// 단계 삭제 (S15P31E109-905): the name goes, the time does not. A deleted step used to leave its stretch with no step (the first one the start of the
// video, the last one the end of it, a middle one a hole between its neighbours): the unlabeled time that S15P31E109-883 closed for every other edit.
// Now a neighbour takes the stretch over, whole: the step before it grows its end to where the deleted one ended; the FIRST step has nothing before it,
// so the step after it grows its start back to where the deleted one began. Taking the deleted range whole also closes a gap that already sat between
// the two (an older draft); a gap on the other side of the deleted step stays as it was (the delete neither makes it nor widens it). The step that took
// over is marked edited and unconfirmed and loses its photo, like every step whose range changed (-486); the others are the same objects. The only step
// cannot be deleted (nothing could take over) and a step that is not there deletes nothing: the same list comes back, which is how the button is greyed out.
// The review journal records it as ONE "delete" change; the server (ReviewApi.checkChangeKind) accepts that shape, and still accepts the old one.
export function deleteSegment(steps: Step[], i: number): Step[] {
  const gone = steps[i];
  if (steps.length < 2 || !gone) return steps;
  const heir = i > 0 ? i - 1 : 1;
  const taken = i > 0 ? { end: gone.end } : { start: gone.start };
  return steps.flatMap((x, j) => (j === i ? [] : [j === heir ? { ...x, ...taken, edited: true, confirmed: false, thumb: undefined } : x]));
}
// steps that need a photo (taken again after an edit); the key is the stretch, so a photo taken for an older stretch
// is never put on a step that has since moved
export const stepSpan = (s: { start: number; end: number }) => `${s.start}-${s.end}`;
export const needsThumb = (steps: Step[], tried: ReadonlySet<string>) => steps.filter((x) => !x.thumb && !tried.has(stepSpan(x)));
export function fillThumbs(steps: Step[], shots: Map<string, string>): Step[] {
  let changed = false;
  const next = steps.map((x) => {
    const u = !x.thumb ? shots.get(stepSpan(x)) : undefined;
    if (!u) return x;
    changed = true;
    return { ...x, thumb: u };
  });
  return changed ? next : steps;
}
// the record's cover photo: the chosen step's photo, else the last step that has one
// S15P31E109-950 (QA 11/18): 기본 표지는 다시 마지막 단계 사진(완성된 요리)이다. -938의 첫 단계 사진은 대부분 빈 프라이팬이었다. 앨범 사진(coverPhoto)이나 고른 단계(cover)가 먼저다.
// 표지는 cover.ts가 서버에 올리고, 바뀌면 다시 올리며, 휴대폰에 사진이 없으면(로그아웃·새 휴대폰) 서버 표지를 받아 쓴다(state.tsx)
export const coverThumb = (r: { steps: Step[]; cover?: number; coverPhoto?: string }) => r.coverPhoto || ((r.cover != null ? r.steps[r.cover]?.thumb : undefined) ?? [...r.steps].reverse().find((x) => x.thumb)?.thumb);
export const fixes = (r: { steps: Step[] }) => r.steps.filter((s) => s.wrong || s.edited).length;
export const canEdit = (steps: Step[], op: EditOp, i: number) => editStep(steps, op, i) !== steps;

// YYYY-MM-DD on this phone's calendar (S15P31E109-385). toISOString() gives the UTC day, so a dish cooked in Korea
// before 9 a.m. was filed under the day before, while the week, the calendar and the week dots use the local day.
export const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

// the days of the 내 요리 calendar that get a ring (S15P31E109-965): today (only while the month shown holds today) and the day whose dishes are opened in
// the list. No other day is marked: a day with a dish is told by its photo (or a plate when the photo is gone), never by a colour that reads as "today".
// y, m: the month shown (m counts from 0 like Date); selected: "YYYY-MM-DD" of the open day, or null
export function markedDays(y: number, m: number, today: Date, selected: string | null): Set<number> {
  const out = new Set<number>();
  if (today.getFullYear() === y && today.getMonth() === m) out.add(today.getDate());
  const [sy, sm, sd] = (selected ?? "").split("-").map(Number);
  if (sy === y && sm === m + 1 && Number.isInteger(sd) && sd >= 1 && sd <= 31) out.add(sd);
  return out;
}

// how a record's day reads on screen (-385): "오늘", "어제", "11월 2일", or with the year when it is not this year;
// the raw "2026-11-02" read like a log line and "11월 02일" kept a zero no one says
// 기록장 검색 (S15P31E109-434, 진미리): "김치" finds 김치볶음밥 and 김치국. Spaces are ignored on both sides ("김치 볶음밥"
// = "김치볶음밥"), and besides the dish name it looks at the ingredients, the one-line note and the step names.
export function matchRecord(r: { dish: string; info?: { ingr?: string; note?: string }; steps?: { label: string }[] }, q: string) {
  const n = (x?: string) => (x || "").toLowerCase().replace(/\s+/g, "");
  const want = n(q);
  if (!want) return true;
  return [r.dish, r.info?.ingr, r.info?.note, ...(r.steps || []).map((x) => x.label)].some((x) => n(x).includes(want));
}

export function dayLabel(date: string, today = new Date()) {
  const [y, m, d] = date.split("-").map(Number);
  const yest = new Date(today); yest.setDate(today.getDate() - 1);
  if (date === localDay(today)) return "오늘";
  if (date === localDay(yest)) return "어제";
  return `${y === today.getFullYear() ? "" : `${y}년 `}${m}월 ${d}일`;
}

// consecutive days with at least one record, counting back from today. S15P31E109-966: while today has no record yet, the run that ended yesterday still
// stands (3 days in a row on the 18th-20th showed "연속 0일" the moment the 20th's record was deleted, and every morning before the first dish): it is counted from
// yesterday, and it ends only when a whole day has passed without one
export function streak(records: Rec[], today = new Date()) {
  const days = new Set(records.map((r) => r.date));
  let n = 0;
  const d = new Date(today);
  if (!days.has(localDay(d))) d.setDate(d.getDate() - 1);
  while (days.has(localDay(d))) {
    n++;
    d.setDate(d.getDate() - 1);
  }
  return n;
}

// 둘러보기 categories by dish name moved to lib/dishkind.ts (S15P31E109-892: 국·찌개 · 볶음 · 밥·면 · 반찬 · 기타);
// S15P31E109-902 took the chips off the 둘러보기 screen, the table stays there for turning them back on

// ---------- Korean sentences from step labels ----------
// S15P31E109-963: the verbs of both tables come from the one list the blog and card sentences use (poststyle.ts ROWS), so a verb added there is known here too.
// Before, three copies of the same 22 verbs sat in two files and a step such as "기름 달구기" matched none of them.
const VERBS: [string, string][] = verbTable("합쇼");   // "넣기" -> "넣어 줍니다"
// the same verbs told as something I did (카페 후기, S15P31E109-391): "넣기" -> "넣었어요"
const DID: [string, string][] = verbTable("과거");
const hasBatchim = (ch: string) => {
  const c = ch.charCodeAt(0) - 0xac00;
  return c >= 0 && c < 11172 && c % 28 !== 0;
};
export const eul = (w: string) => w + (hasBatchim(w.slice(-1)) ? "을" : "를");
export function sentence(label: string, verbs: [string, string][] = VERBS) {
  // "볶기·섞기" -> "볶고 섞기": a verb joined to the next one becomes its -고 form; "손질·넣기" stays
  const clean = label.replace(/\s*\(뒤\)$/, "").trim().replace(/([가-힣])기·/g, "$1고 ");
  for (const [end, verb] of verbs) {
    if (!clean.endsWith(end)) continue;
    let head = clean.slice(0, -end.length).trim();
    if (end === "하기" && !head) return clean + ".";
    // 을/를 only when the part before the verb ends in a noun (not "넣고", "넣어서")
    const last = head.slice(-1);
    if (head && /[가-힣]/.test(last) && !/([고서며에로도과와을를]|에서)$/.test(head) && end !== "하기") head += hasBatchim(last) ? "을" : "를";
    return `${head}${head.endsWith("·") ? "" : " "}${verb}.`.trim();
  }
  return clean.endsWith(".") ? clean : clean + ".";
}
// "재료 손질·넣기" -> "재료 손질하고 넣었어요."
export const did = (label: string) => sentence(label.replace(/([가-힣])·(?=\S)/g, (m, c) => (c === "기" ? m : `${c}하고 `)), DID);
export const howLong = (sec: number) => (sec < 50 ? `약 ${Math.max(5, Math.round(sec / 5) * 5)}초` : `약 ${Math.round(sec / 60)}분`);
// 단계 이름과 영상 안의 구간 길이만 설명한다.
export function describer() {
  return (s: Step) => {
    const d = s.end - s.start;
    return `${sentence(s.label)}${d >= 8 ? ` (영상 속 구간 ${howLong(d)})` : ""}`;
  };
}

// ---------- what the user told us about the recipe ----------
export const emptyInfo = (): Info => ({ ingr: "", serv: "", level: "", note: "", tip: "" });
// 이전 버전의 자동 기본값은 사용자가 실제로 선택했는지 알 수 없어 공유에서 제외한다.
export const confirmedInfo = (info: Info) => ({ ...info,
  serv: info.serv === "2" && !info.servConfirmed ? "" : info.serv,
  level: info.level === "쉬움" && !info.levelConfirmed ? "" : info.level,
});
export function facts(rec: Rec) {
  const info = confirmedInfo(rec.info || emptyInfo());
  const ingr = info.ingr.split(/[,，\n]/).map((x) => x.trim()).filter(Boolean);
  const names = ingr
    .map((x) => x.replace(/\s*[\d/.]+\s*(g|kg|ml|l|개|큰술|작은술|컵|봉|대|쪽|줌|장|줄|알|꼬집|스푼|숟가락|팩|캔|조각|마리|공기|T|t|인분)?\s*$/i, "").trim())
    .filter(Boolean);
  // S15P31E109-537: a record with no steps used to throw here (reduce of an empty array), before the share screen could say "no steps yet"
  const longest = rec.steps.length ? rec.steps.reduce((a, b) => (b.end - b.start > a.end - a.start ? b : a)) : { label: "", start: 0, end: 0 };
  return { ingr, names, serv: info.serv, level: info.level, note: info.note.trim(), tip: info.tip.trim(), min: mins(rec.duration), n: rec.steps.length, longest, tag: rec.dish.replace(/\s+/g, "") };
}
type Facts = ReturnType<typeof facts>;
const hashtags = (f: Facts, extra: string[]) =>
  [...new Set([f.tag, `${f.tag}레시피`, ...f.names.slice(0, 3).map((x) => x.replace(/\s+/g, "")), ...extra])].map((t) => `#${t}`).join(" ");

// 스타일별 문장 (S15P31E109-398, research §3–5; S15P31E109-747 에서 스타일 8가지마다 따로 가짐).
// 블로그 글·SNS 캡션·카페 후기의 제목, 첫 문장, 단계 이름표와 단계 문장 말투, 이모지, 해시태그, 마무리는 poststyle.ts 의 틀(KITS)이 정한다.
// 사람이 쓴 한 줄 소개(note)는 지어낸 첫 문장보다 늘 먼저다.
//   blog title: [요리 키워드] first, then the count and a concrete result, the keyword only once (네이버 스마트블록, §4.1)
//   plain spoken Korean: no 번역투, no "~에 있어서/~을 통해", no grand metaphors (§4.4)
//   cafe: a raw title, an everyday first line, ㅋㅋ/ㅠㅠ, ending with a question for the members (§5.1); 카페 후기의 문장은 cafevoice.ts 가 만든다(S15P31E109-862)
// 단계 문장도 스타일마다 말투가 다르다(합쇼·해요·느낌표·과거·권유, poststyle.ts; 카페 후기는 모든 스타일이 지난 일로 말한다). 이름·단계·길이·사람이 쓴 정보 말고는 지어내지 않는다.

// 숏폼의 맺음말(서버가 카드 끝과 목소리에 쓴다)은 옛 말투 표를 그대로 쓴다: 목소리·자막 말은 바꾸지 않는다.
const WORDS: Record<Persona, { cta: string }> = {
  speed: { cta: "저장해두고 오늘 바로 해보세요" },
  vlog: { cta: "오늘 하루도 수고했어요" },
  diet: { cta: "식단 메뉴로 저장해 두세요" },
  meme: { cta: "댓글로 꿀조합 알려줘요" },
  info: { cta: "저장해두고 필요할 때 보세요" },
  story: { cta: "다음 편에서 계속" },
};
const LABEL: Record<Persona, string> = { speed: "단계 요약", vlog: "영상 일기", diet: "재료와 과정", meme: "요리 도전 기록", info: "단계별 정리", story: "요리 이야기" };

// the short's opening and ending lines for a record in a style (the server and the browser draw them)
export function shortWords(rec: Rec, tone: Tone = "retro") {
  const f = facts(rec), persona = personaOf(tone);   // -537: a style name this build does not know (an older saved value) falls back to the default
  return { hook: f.note || `${rec.dish} · ${LABEL[persona]}`, cta: WORDS[persona].cta };
}

// 단계 문장: "양파 볶기" -> reg 말투로 "양파를 볶아 줍니다 / 볶아요 / 볶아요! / 볶았어요 / 볶아 보세요". "재료 손질·넣기" -> "재료 손질하고 넣어요."
export function phrase(label: string, reg: Register): string {
  const joined = label.replace(/([가-힣])·(?=\S)/g, (m, c) => (c === "기" ? m : `${c}하고 `));
  let out = sentence(joined, verbTable(reg));
  // a noun plus 하다 is written together: "재료 손질 해요." -> "재료 손질해요."
  if (/하기$/.test(joined.trim())) out = out.replace(/ (합니다|해요|했어요|해 보세요)(?=[.!]?$)/, "$1");
  return reg === "느낌표" ? out.replace(/\.$/, "!") : out;
}

// the sentence a step gets in a style (blog, cards): its words in that style's ending plus how long the step runs in the video
export const stepSaid = (label: string, start: number, end: number, reg: Register) => `${phrase(label, reg)}${end - start >= 8 ? ` (영상 속 구간 ${howLong(end - start)})` : ""}`;

export type BlogStep = { title: string; body: string; no: string; label: string; at: number };
// metaLine: the info line in the style's own separator; heads: the style's section headings (with their emoji)
export type BlogDoc = { title: string; intro: string[]; meta: string[]; metaLine: string; ingr: string[]; heads: { ingr: string; steps: string; tip: string }; steps: BlogStep[]; tip: string; outro: string; tags: string };
const BLOG_TAGS = ["집밥", "집밥레시피", "오늘뭐먹지", "요리기록"], SNS_TAGS = ["집밥", "자취요리", "오늘뭐먹지", "홈쿡", "레시피"];

export function blog(rec: Rec, tone: Tone = "retro"): { text: string; doc: BlogDoc } {
  const f = facts(rec), k = kitOf(tone);   // -537: a style name this build does not know (an older saved value) falls back to the default
  const servTxt = f.serv ? `${f.serv}인분` : "";
  const v = { d: rec.dish, n: f.n, dur: mmss(rec.duration), sv: servTxt };
  const title = `${fill(k.blog.title, v)}${servTxt ? ` (${servTxt})` : ""}`;
  const intro = [f.note || fill(k.blog.open, v), fill(k.blog.how, v)];
  const meta = [`촬영 영상 ${mmss(rec.duration)}`, `${f.n}단계`, f.level && `난이도 ${f.level}`, servTxt].filter(Boolean) as string[];
  const steps: BlogStep[] = rec.steps.map((s, i) => {
    const at = mmss(s.start);
    const said = stepSaid(s.label, s.start, s.end, k.reg);
    return { title: stepHeading(k, i, f.n, at, s.label), body: fill(k.body, { s: said, i: i + 1, n: f.n }), no: numText(k, i, f.n, at), label: s.label, at: s.start };
  });
  const tip = f.tip || "별도로 입력한 요리 팁은 없어요.";
  const outro = fill(k.blog.end, v);
  const tags = hashtags(f, [...k.tags, ...BLOG_TAGS]);
  const heads = { ingr: fill(k.head.ingr, v), steps: fill(k.head.steps, v), tip: fill(k.head.tip, v) };
  const metaLine = meta.join(k.sep);
  const lines = [title, "", ...intro, "", metaLine, ""];
  if (f.ingr.length) lines.push(heads.ingr, ...f.ingr.map((x) => `- ${x}`), "");
  lines.push(heads.steps, "");
  steps.forEach((x, i) => lines.push(x.title, `(사진 ${i + 1})`, x.body, ""));
  lines.push(heads.tip, tip, "", outro, "", tags);
  if (rec.mark) lines.push("", "* 쿠킹테이블로 단계별 사진을 정리했어요.");
  return { text: lines.join("\n"), doc: { title, intro, meta, metaLine, ingr: f.ingr, heads, steps, tip, outro, tags } };
}

export function sns(rec: Rec, tone: Tone = "retro"): { text: string } {
  const f = facts(rec), k = kitOf(tone);   // -537: a style name this build does not know (an older saved value) falls back to the default
  const v = { d: rec.dish, n: f.n, dur: mmss(rec.duration), sv: f.serv ? `${f.serv}인분` : "" };
  const hook = f.note || fill(k.sns.hook, v);
  const lines = [hook, "", `${fill(k.sns.head, v)} (${[`촬영 영상 ${mmss(rec.duration)}`, f.level && `난이도 ${f.level}`, f.serv && `${f.serv}인분`].filter(Boolean).join(", ")})`];
  if (f.ingr.length) lines.push("", `재료: ${f.ingr.join(", ")}`);
  lines.push("", ...rec.steps.map((s, i) => stepHeading(k, i, f.n, mmss(s.start), s.label)));
  if (f.tip) lines.push("", `TIP. ${f.tip}`);
  lines.push("", fill(k.sns.save, v), "", hashtags(f, [...k.tags, ...SNS_TAGS]));
  return { text: lines.join("\n") };
}

// kind: what the paragraph is, so the posted HTML (postdeco.ts) dresses it without guessing from the words
export type CafeBlock = { text: string; photo?: number; kind?: "open" | "ingr" | "step" | "tip" | "ask" | "mark" };   // photo = step index whose picture goes right ABOVE the text (S15P31E109-862)
// A cafe post that reads like a person who cooked at home wrote it (S15P31E109-391, 862): a casual title; the opening and the
// ingredients; then every step as a short paragraph of what I did, with that step's photo right ABOVE it (photo, words, photo,
// words…; the first 6 steps get photos and the rest keep their words); the person's own tip, a question for the members, and one quiet
// line about the app. No [후기] tag, no 1) 2) list, no "1단계:" headings. The words are cafevoice.ts's (the style's own, poststyle.ts).
// `text` is what the copy button gives: where a photo goes it has a (사진 k) line, the k-th photo of the list under the post.
export function cafe(rec: Rec, tone: Tone = "retro"): { text: string; title: string; body: string; picks: number[]; blocks: CafeBlock[] } {
  const f = facts(rec), k = kitOf(tone);   // -537: a style name this build does not know (an older saved value) falls back to the default
  const n = f.n, v = { d: rec.dish, n, dur: mmss(rec.duration), sv: f.serv ? `${f.serv}인분` : "" };
  const seed = [...rec.id].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
  const titles = k.cafe.titles.map((t) => fill(t, v));
  const title = titles[seed % titles.length];
  const blocks = cafeBlocks({ dish: rec.dish, steps: rec.steps, duration: rec.duration, mark: !!rec.mark, note: f.note, ingr: f.ingr, serv: f.serv, level: f.level, tip: f.tip }, k, seed);
  const picks = blocks.flatMap((b) => (b.photo != null ? [b.photo] : []));   // the steps that get a photo place: the first 6
  let shot = 0;
  const body = blocks.map((b) => (b.photo != null && rec.steps[b.photo]?.thumb ? `(사진 ${++shot})\n` : "") + b.text).join("\n\n");
  return { text: `${title}\n\n${body}`, title, body, picks, blocks };
}

