// SNS 카드를 서버가 그린다 (S15P31E109-870): 순수한 부분. React·기기·네트워크가 없어서 단위 시험이 된다(tests/style.test.ts).
// servercards.ts 가 이 계획대로 보내고, SnsCards.tsx(미리보기·저장)와 InstagramPublish.tsx(올리기)가 쓴다.
//
// 인스타그램 카드뉴스는 숏폼과 같은 8가지 디자인으로 서버(CardNews.java, POST /publish/cards)가 그린다: 표지 + 단계 카드(최대 8장) + 마무리 = 최대 10장,
// 카드마다 1080×1350 JPEG 한 장이고 서버에 보관되어 공개 주소(url)와 media_id 를 준다. 글꼴(리틱체)은 라이선스상 서버 밖으로 나갈 수 없어서
// 앱은 서버가 그린 그림만 보여 주고 올린다. 서버에 닿지 못하면 옛 방식(폰이 Pretendard 로 직접 그림)으로 돌아간다(SnsCards.tsx).
import { coverThumb, shortWords } from "./domain";
import { evenly, shortExtras } from "./shortframes";
import { mergeSimilar } from "./shortsteps";
import { toneOf, type Tone } from "./stylecore";
import type { Rec, Step } from "./types";

/** the server takes 1..30 steps and folds them into at most 8 step cards (cover + 8 + ending = the 10 pictures of an Instagram carousel) */
export const MAX_CARD_STEPS = 30;
export const MAX_CARDS = 10;
/** drawn cards are reused for 15 minutes; the server removes a person's older cards when they draw again after an hour */
export const CARDS_KEEP_MS = 15 * 60 * 1000;
export const CARDS_CACHE_MAX = 6;
/** how long the phone waits for the server's drawing before it draws the simple cards itself */
export const CARDS_WAIT_MS = 60_000;

export type ServerCard = { kind: "cover" | "step" | "end"; step: number; from: number[]; media_id: string; url: string; bytes: number };
export type ServerCards = { style: string; width: number; height: number; format: string; steps: number; shown: number; merged: boolean; count: number; cards: ServerCard[]; media_ids: string[] };

/** one file of the multipart request: field name, where the picture is, the name it goes up with */
export type FormPart = { field: string; uri: string; name: string; type: string };
/** what goes up: text fields in order (a name may repeat) and files; servercards.ts turns it into a FormData */
export type FormPlan = { fields: [string, string][]; files: FormPart[] };

const minutesOf = (rec: Pick<Rec, "duration">) => Math.max(1, Math.round(rec.duration / 60));
// a step name the app marked as the second half of a split step ("볶기 (뒤)") is said without the mark, as in the short
const said = (label: string) => label.replace(/\s*\(뒤\)$/, "");

/**
 * The steps the cards are made from: neighbours that read almost the same become one (as in the short, S15P31E109-531), and a record with more than
 * 30 steps keeps 30 spread evenly (the first and the last stay). The server folds them into at most 8 step cards.
 */
export function stepsForCards<T extends Pick<Step, "label" | "start" | "end" | "thumb">>(steps: T[]): T[] {
  const merged = mergeSimilar(steps);
  return merged.length <= MAX_CARD_STEPS ? merged : evenly(merged.length, MAX_CARD_STEPS).map((i) => merged[i]);
}

// cyrb53, a small public-domain 53-bit string hash: a long picture address (a web photo is a data: URL of hundreds of KB) is kept as a short number
function hash53(str: string): string {
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < str.length; i++) {
    const ch = str.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

/**
 * What the drawn cards depend on, as one short string "<record id>|<hash>": the style, dish, minutes, the brand mark, what the person wrote (level,
 * servings, the one-line intro) and the date, every step's name, start second and photo, and the cover photo. The same string means the same cards,
 * so the preview and the Instagram post share one drawing; anything else on the record (upload state, step revision ...) does not change it.
 */
export function serverCardKey(rec: Rec, tone: Tone): string {
  const steps = stepsForCards(rec.steps);
  const x = shortExtras(rec, steps);
  const pic = (u: string | undefined) => (u ? `${u.length}:${hash53(u)}` : "");
  const parts = [toneOf(tone), rec.dish, minutesOf(rec), rec.mark === false ? 0 : 1, x.level, x.serv, x.date, x.note, pic(coverThumb(rec)),
    steps.map((s, i) => [said(s.label), x.at[i], pic(s.thumb)])];
  return `${rec.id}|${hash53(JSON.stringify(parts))}`;
}

/**
 * The multipart request of POST /publish/cards for this record in this style (the contract is in CardNews.java): dish, minutes, mark, style, hook (the
 * person's own one-line intro, may be empty), cta, level / serv / date when there are any; label and at once per step; photo_<i> for every step whose
 * photo is on this phone (`here`), a step without one is drawn on a plain background; cover only when the cover photo is not the last step's photo (the
 * server uses that one when no cover comes).
 */
export function cardFormPlan(rec: Rec, tone: Tone, here: (uri: string | undefined) => boolean): FormPlan {
  const steps = stepsForCards(rec.steps);
  const x = shortExtras(rec, steps);
  const fields: [string, string][] = [
    ["dish", rec.dish.trim().slice(0, 40)],
    ["minutes", String(minutesOf(rec))],
    ["mark", rec.mark === false ? "false" : "true"],
    ["style", toneOf(tone)],
    ["hook", x.note],
    ["cta", shortWords(rec, tone).cta],
  ];
  if (x.level) fields.push(["level", x.level]);
  if (x.serv) fields.push(["serv", x.serv]);
  if (x.date) fields.push(["date", x.date]);
  steps.forEach((s, i) => {
    fields.push(["label", said(s.label)]);
    fields.push(["at", x.at[i]]);
  });
  const files: FormPart[] = [];
  let last = -1;
  steps.forEach((s, i) => {
    if (s.thumb && here(s.thumb)) { files.push({ field: `photo_${i}`, uri: s.thumb, name: `step${i + 1}.jpg`, type: "image/jpeg" }); last = i; }
  });
  const cover = coverThumb(rec);
  if (cover && here(cover) && cover !== (last >= 0 ? steps[last].thumb : undefined)) files.push({ field: "cover", uri: cover, name: "cover.jpg", type: "image/jpeg" });
  return { fields, files };
}

/** the text fields of POST /publish/instagram/carousel for server cards: the caption, the record, and the cards' media_id once each, in order */
export function carouselPlan(rec: Pick<Rec, "id">, caption: string, cards: Pick<ServerCard, "media_id">[]): [string, string][] {
  return [["caption", caption.slice(0, 2200)], ["record_id", rec.id], ...cards.slice(0, MAX_CARDS).map((c): [string, string] => ["media_id", c.media_id])];
}

/** the server's answer as ServerCards; anything that is not a list of drawn cards (an old server, a proxy's page) is an error, so the phone draws its own */
export function readCards(json: unknown): ServerCards {
  const o = (json && typeof json === "object" ? json : {}) as Record<string, unknown>;
  const list = Array.isArray(o.cards) ? o.cards : [];
  const cards: ServerCard[] = [];
  for (const c of list) {
    const v = (c && typeof c === "object" ? c : {}) as Record<string, unknown>;
    if (typeof v.media_id !== "string" || !v.media_id || typeof v.url !== "string" || !/^https?:\/\//.test(v.url)) throw new Error("서버 카드 응답이 이상해요");
    const kind = v.kind === "cover" || v.kind === "end" ? v.kind : "step";
    cards.push({ kind, step: typeof v.step === "number" ? v.step : -1, from: Array.isArray(v.from) ? v.from.filter((n): n is number => typeof n === "number") : [], media_id: v.media_id, url: v.url, bytes: typeof v.bytes === "number" ? v.bytes : 0 });
  }
  if (!cards.length || cards.length > MAX_CARDS) throw new Error("서버 카드 응답이 이상해요");
  const num = (k: string, d: number) => (typeof o[k] === "number" ? (o[k] as number) : d);
  return {
    style: typeof o.style === "string" ? o.style : "", width: num("width", 1080), height: num("height", 1350), format: typeof o.format === "string" ? o.format : "jpeg",
    steps: num("steps", 0), shown: num("shown", 0), merged: o.merged === true, count: cards.length, cards, media_ids: cards.map((c) => c.media_id),
  };
}

/** the one line under the cards: how many, and a word when the server folded many steps into fewer cards */
export function cardsNote(c: Pick<ServerCards, "count" | "steps" | "shown" | "merged">): string {
  return `${c.count}장 · 옆으로 넘겨 보세요 · 1080×1350${c.merged ? ` · 단계 ${c.steps}개를 ${c.shown}장으로 묶었어요` : ""}`;
}

// ---------- a few drawings kept for a while ----------
export type CardCache<T> = {
  /** the drawing for `key`: the one still kept (or still being drawn), else `make()` starts it. A drawing that fails is forgotten, so the next ask tries again. */
  get(key: string, make: () => Promise<T>): Promise<T>;
  /** forget the drawings whose key matches */
  drop(match: (key: string) => boolean): void;
  size(): number;
};

export function createCardCache<T>(o: { keepMs?: number; max?: number; now?: () => number } = {}): CardCache<T> {
  const keepMs = o.keepMs ?? CARDS_KEEP_MS, max = o.max ?? CARDS_CACHE_MAX, now = o.now ?? Date.now;
  // oldest first (a Map keeps insertion order): the most recently asked for moves to the end
  const map = new Map<string, { at: number; p: Promise<T> }>();
  return {
    get(key, make) {
      const hit = map.get(key);
      if (hit && now() - hit.at < keepMs) { map.delete(key); map.set(key, hit); return hit.p; }
      map.delete(key);
      let p: Promise<T>;
      try { p = make(); } catch (e) { p = Promise.reject(e); }
      const entry = { at: now(), p };
      map.set(key, entry);
      p.catch(() => { if (map.get(key) === entry) map.delete(key); });
      while (map.size > max) map.delete(map.keys().next().value as string);
      return p;
    },
    drop(match) { for (const k of [...map.keys()]) if (match(k)) map.delete(k); },
    size: () => map.size,
  };
}
