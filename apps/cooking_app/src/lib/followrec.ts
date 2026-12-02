// 따라 찍기로 만든 기록 (S15P31E109-891). Pure logic, no React and no device APIs, so it is unit tested (tests/followrec.test.ts).
//
// 따라 찍기 (요리 모드 with follow=1) records the person's own cooking while the card's steps play. Two things were missing:
//  1. Leaving while the camera records asked only "버리고 나가기 / 계속 따라 찍기", so a take that was good enough to keep had to be thrown
//     away, or finished by walking through every step to 완성. Leaving now offers three ways out: 저장하고 단계 나누기 (the same as 완성),
//     버리기 and 계속 찍기. Closing the question any other way (outside it, the back key, a drag) is 계속 찍기: a recording is never thrown
//     away by closing a question.
//  2. The record that came out was just a record. It now keeps `followedFrom` = { key, dish } of the card it followed and says
//     "따라 한 요리 · <원본 요리 이름>" where its subtitle is drawn (home, 기록장, the recipe card). It lives on this phone only, like Rec.spot:
//     it is not in anything sent to the team server. The id a split runs under is bound to it from the moment the split starts
//     (followstore.ts), because the server's reading can end after the analyze screen is gone and the draft is then made by the status screen.
import type { FollowedFrom, Rec } from "./types";

export const FOLLOW_KEY_MAX = 80, FOLLOW_DISH_MAX = 60;

// a route parameter arrives as a string or a list of strings, and anything may arrive through a link
const text = (v: unknown): string | undefined => { const x = Array.isArray(v) ? v[0] : v; return typeof x === "string" ? x : undefined; };

/** the card a 따라 찍기 take follows, as it is kept on the record; nothing for a card without a key or a name */
export function followedFrom(card: { key?: unknown; dish?: unknown } | null | undefined): FollowedFrom | undefined {
  const key = text(card?.key)?.trim().slice(0, FOLLOW_KEY_MAX);
  const dish = text(card?.dish)?.trim().slice(0, FOLLOW_DISH_MAX);
  return key && dish ? { key, dish } : undefined;
}

// the analyze screen is opened with it as route parameters (cook → analyze), and reads it back from them
export const followParams = (f: FollowedFrom | undefined): { fromKey?: string; fromDish?: string } => (f ? { fromKey: f.key, fromDish: f.dish } : {});
export const parseFollowed = (fromKey: unknown, fromDish: unknown): FollowedFrom | undefined => followedFrom({ key: fromKey, dish: fromDish });

export const FOLLOWED_LABEL = "따라 한 요리";
/** the line under a record's subtitle; empty for a record that did not follow a card */
export const followLine = (r: { followedFrom?: FollowedFrom | null }): string => (r.followedFrom?.dish ? `${FOLLOWED_LABEL} · ${r.followedFrom.dish}` : "");

// ---------- kept by record id until the record is saved ----------
// A record that has its own link keeps it; one without gets the link its recording was made with. Only the newest few are kept (followstore.ts).
export type FollowedMap = Record<string, FollowedFrom>;
export const FOLLOWED_MAP_MAX = 40;
export function parseFollowedMap(raw: string | null | undefined): FollowedMap {
  const out: FollowedMap = {};
  try {
    const v = raw ? JSON.parse(raw) : null;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      for (const [id, f] of Object.entries(v)) { const ok = followedFrom(f as { key?: unknown; dish?: unknown }); if (ok) out[id] = ok; }
    }
  } catch { /* unreadable: start again */ }
  return out;
}
export function putFollowed(map: FollowedMap, id: string, f: FollowedFrom, max = FOLLOWED_MAP_MAX): FollowedMap {
  const next: FollowedMap = {};
  for (const [k, v] of Object.entries(map)) if (k !== id) next[k] = v;
  next[id] = f;
  const ids = Object.keys(next);
  return ids.length <= max ? next : Object.fromEntries(ids.slice(ids.length - max).map((k) => [k, next[k]]));
}
export const stampFollowed = (rec: Rec, f: FollowedFrom | undefined): Rec => (f && !rec.followedFrom ? { ...rec, followedFrom: f } : rec);

// ---------- leaving while the camera records ----------
// the question the close button and the back key ask (the cook screen shows it with the confirm sheet's extra button)
export const FOLLOW_EXIT_ASK = {
  title: "따라 찍은 영상을 어떻게 할까요?",
  body: "저장하면 지금까지 찍은 영상을 단계로 나눌 수 있어요. 버리면 이 영상은 남지 않아요.",
  confirm: "저장하고 단계 나누기",
  extra: "버리기",
  cancel: "계속 찍기",
  icon: "videocam-outline",
  tone: "brand",
  extraTone: "danger",
} as const;

// save = stop and keep the recording, then open the analyze screen like 완성 · discard = throw it away and leave · continue = nothing changes
export type FollowExit = "save" | "discard" | "continue";
export const followExitPick = (answer: "confirm" | "extra" | "cancel" | "dismiss"): FollowExit =>
  answer === "confirm" ? "save" : answer === "extra" ? "discard" : "continue";
