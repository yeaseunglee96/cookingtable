// 숏폼 스타일 카드의 '내 영상 장면' 받기 (0.4.17 (b)). 규칙은 shortpreviewcore.ts (단위 시험).
// 가운데에 멈춘 스타일부터 하나씩 받는다(한 번에 여덟 개를 받지 않는다). 받은 단계 카드 한 장만 기억하고 나머지 카드는 버린다.
// 0.4.18 (0.4.17 폰 QA: 2분 넘게 샘플 파스타로 남았고 이유를 알 수 없었다): 스타일마다 상태(불러오는 중 · 못 불러옴 · 견본)를 화면에 알리고,
// 요청 하나하나를 개발 로그(logcat 의 ReactNativeJS, 꼬리표 [short-preview])에 남긴다: 상태 코드, 걸린 시간, 응답 크기, 카드 장수, 실패 이유.
// 토큰·사진 경로·글 내용은 남기지 않는다(기록 id 앞 8자, 스타일, 단계 수만).
import { useEffect, useRef, useState } from "react";
import { call } from "./appsvc";
import { photoHere } from "./publish";
import { PREVIEW_TIMEOUT_MS, previewable, previewBody, previewKey, previewStep, readPreviewWhy, type PreviewBox } from "./shortpreviewcore";
import type { Tone } from "./stylecore";
import type { Rec } from "./types";

export type ShortPreview = { card: string; photo: string; box: PreviewBox | null };
/** what a style's card shows: its own scene, or the sample picture and why */
export type PreviewState = { kind: "ready"; p: ShortPreview } | { kind: "loading" } | { kind: "failed" } | { kind: "sample" };
type Kept = ShortPreview | "none" | "failed";
const cache = new Map<string, Kept>();
const MAX_KEPT = 24;

const log = (msg: string) => console.log(`[short-preview] ${msg}`);

function within<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((ok, bad) => {
    const t = setTimeout(() => bad(new Error(`timeout ${ms}ms`)), ms);
    p.then((v) => { clearTimeout(t); ok(v); }, (e) => { clearTimeout(t); bad(e); });
  });
}

async function fetchPreview(rec: Rec, tone: Tone): Promise<ShortPreview | "none"> {
  const i = previewStep(rec.steps, tone, photoHere);
  const photo = i >= 0 ? rec.steps[i].thumb : undefined;
  const tag = `rec=${rec.id.slice(0, 8)} tone=${tone} steps=${rec.steps.length} step=${i}`;
  if (i < 0 || !photo) { log(`${tag} skip: no step photo on this phone`); return "none"; }
  const t0 = Date.now();
  log(`${tag} POST /publish/short/cards`);
  try {
    const res = await within(call("/publish/short/cards", { method: "POST", body: JSON.stringify(previewBody(rec, tone)) }, undefined, { raw: true }) as Promise<Response>, PREVIEW_TIMEOUT_MS);
    const text = await within(res.text(), PREVIEW_TIMEOUT_MS);
    const ms = Date.now() - t0;
    let body: unknown = null;
    try { body = JSON.parse(text); } catch { /* reported below */ }
    const got = readPreviewWhy(body, i, rec.steps.length);
    log(`${tag} status=${res.status} ms=${ms} bytes=${text.length} ${"why" in got ? `unusable: ${got.why}` : "ok"}`);
    return "why" in got ? "none" : { ...got, photo };
  } catch (e) {
    const err = e as { status?: number; code?: string; message?: string };
    log(`${tag} failed ms=${Date.now() - t0} status=${err.status ?? "-"} code=${err.code ?? "-"} error=${String(err.message ?? e).slice(0, 120)}`);
    throw e;
  }
}

/**
 * each wanted style's state for this record; `want` = the styles to fetch, in order (the one in the middle first).
 * 0.4.18 (원인, 0.4.17 폰 QA): 이 앱은 React Compiler 를 켜 둔다(app.json reactCompiler). 결과를 모듈의 Map 에만 넣고 다시 그리게만 하면, 컴파일러는
 * 그 Map 의 변화를 모르고 rec·want 가 같으니 앞의 '불러오는 중' 결과를 그대로 다시 썼다(요청은 모두 200 으로 1초 안에 왔는데 화면은 그대로).
 * 받은 결과는 React 상태(got)에 넣어 화면이 그 값으로 다시 계산되게 한다. 모듈 Map 은 화면을 다시 열 때 다시 받지 않게 하는 데만 쓴다.
 */
export function useShortPreviews(rec: Rec | undefined, want: Tone[]): Partial<Record<Tone, PreviewState>> {
  const [got, setGot] = useState<Record<string, Kept>>({});
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    // coming back to the screen is a new try for the styles that failed last time
    for (const [k, v] of cache) if (v === "failed") cache.delete(k);
    return () => { mounted.current = false; };
  }, []);
  const busy = useRef<string | null>(null);
  const on = !!rec && previewable(rec, photoHere);
  const logged = useRef(false);
  useEffect(() => {
    if (rec && !on && !logged.current) {
      logged.current = true;
      log(`rec=${rec.id.slice(0, 8)} not previewable: dish=${rec.dish?.trim().length ?? 0}ch steps=${rec.steps.length} photos=${rec.steps.filter((s) => photoHere(s.thumb)).length}`);
    }
    if (!on || !rec || busy.current) return;
    const next = want.find((t) => { const k = previewKey(rec, t); return !(k in got) && !cache.has(k); });
    if (!next) {
      // what an earlier visit already fetched goes into this screen's state once, so it is drawn
      const known = want.map((t) => previewKey(rec, t)).filter((k) => !(k in got) && cache.has(k));
      if (known.length) setGot((g) => { const n = { ...g }; for (const k of known) n[k] = cache.get(k)!; return n; });
      return;
    }
    const key = previewKey(rec, next);
    busy.current = key;
    const keep = (v: Kept) => {
      cache.set(key, v);
      while (cache.size > MAX_KEPT) cache.delete(cache.keys().next().value as string);
      busy.current = null;
      if (mounted.current) setGot((g) => ({ ...g, [key]: v }));
    };
    // a failure is kept as such: the card says so instead of passing the sample picture off as the person's scene
    fetchPreview(rec, next).then(keep, () => keep("failed"));
  });   // runs after every draw: it goes on to the next wanted style once the last one has come back
  const out: Partial<Record<Tone, PreviewState>> = {};
  if (!rec) return out;
  for (const t of want) {
    if (!on) { out[t] = { kind: "sample" }; continue; }
    const v = got[previewKey(rec, t)];
    out[t] = v === undefined ? { kind: "loading" } : v === "failed" ? { kind: "failed" } : v === "none" ? { kind: "sample" } : { kind: "ready", p: v };
  }
  return out;
}
