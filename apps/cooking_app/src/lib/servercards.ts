// SNS 카드를 서버가 그린다 (S15P31E109-870): 보내고 받는 부분. 무엇을 보낼지·같은 그림을 나눠 쓰는 규칙은 servercardscore.ts(순수, 단위 시험)에 있다.
//
//   renderServerCards   POST /publish/cards: 단계 사진·이름·스타일을 보내면 서버가 숏폼과 같은 8가지 디자인으로 카드(표지·단계·마무리, 최대 10장)를
//                       1080×1350 JPEG 로 그려 보관하고 카드마다 url·media_id 를 준다
//   serverCardsFor      같은 기록·같은 스타일이면 한 번만 그린다: 카드 탭의 미리보기와 인스타그램 올리기가 같은 그림(같은 약속)을 나눠 쓴다
//   postServerCards     POST /publish/instagram/carousel 에 카드의 media_id 를 순서대로 보내 그 카드 그대로 올린다(사진을 다시 올리지 않는다)
// 글꼴(리틱체)은 서버에만 있다. 앱은 서버가 그린 그림만 받는다.
import { Platform } from "react-native";
import { call, svcConfig } from "./appsvc";
import { photoHere } from "./publish";
import { cardFormPlan, carouselPlan, CARDS_WAIT_MS, createCardCache, readCards, serverCardKey, type FormPlan, type ServerCards } from "./servercardscore";
import type { Tone } from "./stylecore";
import type { Rec } from "./types";

export type { ServerCard, ServerCards } from "./servercardscore";

// a picture as a Blob (web). Web photos are data: URLs, and the site's CSP (connect-src 'self' blob:) blocks fetch() on data:, so decode those by hand;
// blob: and same-site URLs go through fetch. (publish.ts keeps the same helper private.)
async function photoBlob(u: string): Promise<Blob> {
  if (!u.startsWith("data:")) return (await fetch(u)).blob();
  const [head, data] = u.split(",", 2);
  const type = /data:([^;,]+)/.exec(head)?.[1] || "image/jpeg";
  if (!head.includes(";base64")) return new Blob([decodeURIComponent(data)], { type });
  const bin = atob(data), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type });
}

async function toForm(plan: FormPlan): Promise<FormData> {
  const form = new FormData();
  for (const [k, v] of plan.fields) form.append(k, v);
  for (const f of plan.files) {
    // the phone sends a file part ({uri, name, type}: React Native's XMLHttpRequest reads the local file), the web a Blob
    if (Platform.OS === "web") form.append(f.field, await photoBlob(f.uri), f.name);
    else form.append(f.field, { uri: f.uri, name: f.name, type: f.type } as unknown as Blob);
  }
  return form;
}

/** the server draws the cards only for a signed-in person of the team app service; otherwise the phone draws its own (nothing was expected of the server) */
export async function serverCardsUsable(): Promise<boolean> {
  try {
    const c = await svcConfig();
    return c.enabled && c.registered;
  } catch {
    return false;
  }
}

function within<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error("서버가 카드를 그리는 데 너무 오래 걸려요")), ms);
    p.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

export async function renderServerCards(rec: Rec, tone: Tone): Promise<ServerCards> {
  const form = await toForm(cardFormPlan(rec, tone, photoHere));
  return readCards(await call("/publish/cards", { method: "POST", body: form }));
}

const cache = createCardCache<ServerCards>();

/** the cards of this record in this style: the drawing kept from before (or still under way), else the server draws them now; rejects when it cannot */
export function serverCardsFor(rec: Rec, tone: Tone): Promise<ServerCards> {
  return cache.get(serverCardKey(rec, tone), () => within(renderServerCards(rec, tone), CARDS_WAIT_MS));
}

/** forget this record's drawings (the server no longer has them: ask again) */
export function dropServerCards(rec: Pick<Rec, "id">) {
  cache.drop((k) => k.startsWith(`${rec.id}|`));
}

/** post the cards as an Instagram carousel by their media_id (the server removes nothing on a refused post: the same cards can be posted again) */
export async function postServerCards(rec: Rec, caption: string, cards: Pick<ServerCards, "cards">): Promise<{ url: string }> {
  const form = new FormData();
  for (const [k, v] of carouselPlan(rec, caption, cards.cards)) form.append(k, v);
  return call("/publish/instagram/carousel", { method: "POST", body: form });
}
