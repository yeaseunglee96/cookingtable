// 네이버 카페 자동 게시 (S15P31E109-391). The server keeps the Naver tokens; the app only asks to connect and to post.
//   connect: the server gives a Naver consent URL; the web leaves the page and comes back to /app/settings?naver=…,
//            the phone opens it in the in-app browser and comes back to cooking-record://publish?naver=…
//   post:    title, HTML body and up to 6 step photos go to app-service, which posts to the team cafe board
import { mergeSimilar } from "./shortsteps";
import { File } from "expo-file-system";
import * as WebBrowser from "expo-web-browser";
import { Image, Platform } from "react-native";
import { call } from "./appsvc";
import { keyTime, shortWords, type BlogDoc, type CafeBlock } from "./domain";
import * as Media from "./media";
import { BURST, frameAspect, keepWithin, pickingText, PROBE, probeCenters, shortExtras, UPLOAD_BUDGET, uploadText, withBusiest } from "./shortframes";
import * as Store from "./store";
import { restoreVideo } from "./serveroriginal";
import type { Tone } from "./style";
import { DEFAULT_BLOG_DESIGN, isPortrait, type BlogDesign } from "./blogdesign";
import { blogDecoHtml, cafeDecoHtml, cafeHtml, cafePhotoCap, cafePhotoSteps, youtubeId } from "./postdeco";
import type { Rec } from "./types";

// -511: a step photo the record points at but the phone no longer has (an older record, a cleared cache) is left out,
// so posting does not fail on a missing file; the web keeps data:/blob: addresses as they are
export function photoHere(u: string | undefined): u is string {
  if (!u) return false;
  if (Platform.OS === "web" || !u.startsWith("file:")) return true;
  try { return new File(u).exists; } catch { return false; }
}

export type PublishStatus = { naver: { available: boolean; connected: boolean; cafe_url: string } };
export const publishStatus = (): Promise<PublishStatus> => call("/publish/status");
export const disconnectNaver = () => call("/publish/naver", { method: "DELETE" });

const BACK = "cooking-record://publish";

// true when connected now (phone); the web leaves the page and finishes on the settings screen
export async function connectNaver(): Promise<boolean> {
  const { url } = await call("/publish/naver/start", { method: "POST", body: JSON.stringify({ back: Platform.OS === "web" ? "web" : "app" }) });
  if (Platform.OS === "web") { location.assign(url); return false; }
  const res = await WebBrowser.openAuthSessionAsync(url, BACK);
  return res.type === "success" && new URL(res.url).searchParams.get("naver") === "ok";
}

// a step photo as a Blob. Web photos are data: URLs, and the site's CSP (connect-src 'self' blob:) blocks fetch() on data:,
// so decode those by hand; blob: and same-site URLs still go through fetch.
async function photoBlob(u: string): Promise<Blob> {
  if (!u.startsWith("data:")) return (await fetch(u)).blob();
  const [head, data] = u.split(",", 2);
  const type = /data:([^;,]+)/.exec(head)?.[1] || "image/jpeg";
  if (!head.includes(";base64")) return new Blob([decodeURIComponent(data)], { type });
  const bin = atob(data), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type });
}

// -533: with a style (tone) the post is dressed per style (postdeco.ts); without one it stays plain as before.
// The post body (S15P31E109-391, 862): the opening, then every step with that step's photo right ABOVE its paragraph (photo, words, photo,
// words…), the way a person writes a cafe post. <img src='#k'> places the k-th attached image there. The HTML is built in postdeco.ts
// (cafeDecoHtml with a style, cafeHtml without), which has no device code, so the order is unit tested.
export async function postToCafe(rec: Rec, title: string, blocks: CafeBlock[], tone?: Tone, shortUrl?: string): Promise<{ url: string; photos: number }> {
  const thumb = (k: number) => (photoHere(rec.steps[k]?.thumb) ? rec.steps[k].thumb! : "");
  // -862: the first steps that have a photo on this phone, at most the cafe's 6 (5 when a short's ▶ thumbnail, which the server draws and
  // puts first, takes one place). The k-th of them is the k-th attached image, and the HTML puts its marker right above that step's words.
  const steps = cafePhotoSteps(blocks, (k) => !!thumb(k), cafePhotoCap(shortUrl));
  const photos = steps.map(thumb);
  const form = new FormData();
  form.append("subject", title);
  const has = (k: number) => steps.includes(k);
  form.append("content", tone ? cafeDecoHtml(blocks, tone, has, shortUrl) : cafeHtml(blocks, has));
  form.append("record_id", rec.id);
  for (let i = 0; i < photos.length; i++) {
    if (Platform.OS === "web") form.append("image", await photoBlob(photos[i]), `step${i + 1}.jpg`);
    else form.append("image", { uri: photos[i], name: `step${i + 1}.jpg`, type: "image/jpeg" } as unknown as Blob);
  }
  return call("/publish/naver/cafe", { method: "POST", body: form });
}

// ---------- 구글: Blogger 글과 YouTube Shorts (S15P31E109-394) ----------
// One Google link covers both. The server finds the person's first Blogger blog when they connect, keeps the step photos
// at public addresses (Blogger has no photo upload) and uploads the short to their channel, private by default.
export type GoogleStatus = { google: { available: boolean; connected: boolean; blog_url: string } };
export const googleStatus = (): Promise<GoogleStatus> => call("/publish/google/status");
export const disconnectGoogle = () => call("/publish/google", { method: "DELETE" });

export async function connectGoogle(): Promise<boolean> {
  const { url } = await call("/publish/google/start", { method: "POST", body: JSON.stringify({ back: Platform.OS === "web" ? "web" : "app" }) });
  if (Platform.OS === "web") { location.assign(url); return false; }
  const res = await WebBrowser.openAuthSessionAsync(url, BACK);
  return res.type === "success" && new URL(res.url).searchParams.get("google") === "ok";
}

// the 블로그 글 as HTML in the picked 블로그 스타일 (S15P31E109-978: ten designs of their own, blogdesign.ts; it used to follow the short-form style).
// <img src='#k' /> marks where the k-th attached photo goes (the server swaps in the kept photo's address).
// The photos that go along are chosen HERE, once per step in order (at most 10, and only the ones this phone still has), and the design is told
// only yes or no for each step. Before, the answer took a photo from the list every time it was asked, so a design that looks at the photos twice
// (the one with the big picture on top) would have shifted them.
export function blogHtml(rec: Rec, doc: BlogDoc, design: BlogDesign = DEFAULT_BLOG_DESIGN, shortUrl?: string, portrait = false): { html: string; photos: string[] } {
  const photos: string[] = [];
  const has = doc.steps.map((_, i) => { const t = rec.steps[i]?.thumb; return photoHere(t) && photos.length < 10 && !!photos.push(t); });
  return { html: blogDecoHtml(doc, design, (i) => has[i], shortUrl, { portrait }), photos };
}

// the first photo's shape decides whether the designs keep the photos narrow (portrait) or full width; every step photo comes from the same
// video, so one is enough. A photo that cannot be measured counts as landscape.
export function photoIsPortrait(uri: string | undefined): Promise<boolean> {
  if (!uri) return Promise.resolve(false);
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), 2500);
    Image.getSize(uri, (w, h) => { clearTimeout(timer); resolve(isPortrait(w, h)); }, () => { clearTimeout(timer); resolve(false); });
  });
}

async function filePart(form: FormData, field: string, uri: string, name: string, type: string) {
  if (Platform.OS === "web") form.append(field, await photoBlob(uri), name);
  else form.append(field, { uri, name, type } as unknown as Blob);
}

// -950 (QA 11/18): "요리 영상 통째로" goes into the post as a 16:9 YouTube player right at the top. Blogger takes no video file, so the server sends the
// original it keeps for the AI split to the person's YouTube first (postOriginal); the post only embeds it.
export function videoEmbed(url: string | undefined): string {
  const id = youtubeId(url);
  if (!id) return "";
  return `<div style="margin:22px 0"><p style="font-weight:700;margin:0 0 8px">🍳 요리 영상 전체 보기</p>` +
    `<iframe width="560" height="315" src="https://www.youtube.com/embed/${id}" title="요리 영상" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen style="max-width:100%;aspect-ratio:16/9;height:auto;border-radius:14px"></iframe></div>`;
}
export const postOriginal = (rec: Rec, title: string, description: string, privacy: "private" | "unlisted" | "public" = "unlisted"): Promise<{ url: string; privacy: string }> => {
  const form = new FormData();
  form.append("title", title.slice(0, 100));
  form.append("description", description.slice(0, 5000));
  form.append("privacy", privacy);
  form.append("record_id", rec.id);
  return call("/publish/google/youtube/original", { method: "POST", body: form });
};

export async function postToBlogger(rec: Rec, doc: BlogDoc, design: BlogDesign = DEFAULT_BLOG_DESIGN, shortUrl?: string, videoUrl?: string): Promise<{ url: string; photos: number }> {
  const first = doc.steps.map((_, i) => rec.steps[i]?.thumb).find((t) => photoHere(t));
  const made = blogHtml(rec, doc, design, shortUrl, await photoIsPortrait(first));
  const photos = made.photos, html = videoEmbed(videoUrl) + made.html;
  const form = new FormData();
  form.append("title", doc.title);
  form.append("content", html);
  form.append("record_id", rec.id);
  for (let i = 0; i < photos.length; i++) await filePart(form, "image", photos[i], `step${i + 1}.jpg`, "image/jpeg");
  return call("/publish/google/blogger", { method: "POST", body: form });
}

export async function postShort(rec: Rec, video: { uri: string; mime: string; name: string }, title: string, description: string,
                                privacy: "private" | "unlisted" | "public" = "private"): Promise<{ url: string; privacy: string }> {
  const form = new FormData();
  form.append("title", title.slice(0, 100));
  form.append("description", description.slice(0, 5000));
  form.append("privacy", privacy);
  form.append("record_id", rec.id);
  await filePart(form, "video", video.uri, video.name, video.mime);
  return call("/publish/google/youtube", { method: "POST", body: form });
}

// ---------- 휴대폰 숏폼 (S15P31E109-397, 움직이는 영상 S15P31E109-534) ----------
// The phone has no canvas recorder and cannot upload the whole video (hundreds of MB). So for every step it takes a burst of
// frames from the real video around the step's key moment (16 frames 0.125 s apart, about 2 s of real motion, cut to the
// shape of the style's picture area) and sends those with the step names; the server turns every burst into a moving clip,
// draws the style's captions, reads them aloud when asked, and keeps the short. YouTube then takes it from the server by media_id.
//
// What goes up (multipart, POST /publish/short): dish, minutes, mark, style, hook (the person's own one-line intro, or empty:
// the style writes the opening), cta, level/serv/date, label and at (the step's start second) once per step, voice (a
// Chirp3-HD voice name, empty = silent), and the frames of step i as repeated parts named frame_<i> (i from 0, play order).
// A step without a burst sends its sharp photo as a single frame (the server makes a still of it).
// -769: voice_notice = the server's words for why the voice is missing or partial ("" when nothing is wrong; older servers do not send it)
export type ServerShort = { media_id: string; url: string; seconds: number; bytes: number; moving?: number; voice?: boolean; voice_status?: string; voice_name?: string; voice_notice?: string };
// -531: per step a few candidate moments as tiny frame pairs → the server answers the busiest → the step's key moves there
async function busiestMoments<T extends { start: number; end: number; key?: number }>(uri: string, steps: T[], duration: number, aspect: number, say?: (t: string) => void): Promise<T[]> {
  const centers = steps.map((s) => probeCenters(s, duration));
  if (!centers.some((c) => c.length > 1)) return steps;
  say?.("움직이는 장면을 찾는 중…");
  const times = centers.map((cs) => cs.flatMap((c) => [c, Math.round((c + PROBE.pair) * 1000) / 1000]));
  const frames = await Media.probeFrames(uri, times, aspect);
  try {
    const form = new FormData();
    let any = false;
    for (let s = 0; s < frames.length; s++) {
      if (frames[s].length !== times[s].length || frames[s].some((f) => !f)) break;   // the server reads steps in order
      for (let c = 0; c < centers[s].length; c++) {
        await filePart(form, `probe_${s}_${c}_a`, frames[s][2 * c], `p${s}_${c}a.jpg`, "image/jpeg");
        await filePart(form, `probe_${s}_${c}_b`, frames[s][2 * c + 1], `p${s}_${c}b.jpg`, "image/jpeg");
        any = true;
      }
    }
    if (!any) return steps;
    const r: { best?: number[] } = await call("/publish/short/probe", { method: "POST", body: form });
    return withBusiest(steps, centers, r.best);
  } finally {
    for (const fr of frames) Media.dropFrames(fr);
  }
}

// the words and facts of a short, the same for both ways of sending its pictures
function shortForm(rec: Rec, tone: Tone, steps: Rec["steps"], voice?: string): { form: FormData; at: string[] } {
  const x = shortExtras(rec, steps);
  const form = new FormData();
  form.append("dish", rec.dish);
  form.append("minutes", String(Math.max(1, Math.round(rec.duration / 60))));
  form.append("mark", rec.mark === false ? "false" : "true");
  // 크리에이터 스타일 (S15P31E109-398): the look is drawn on the server; the words come from the style and the person's own intro
  form.append("style", tone);
  form.append("hook", x.note);
  form.append("cta", shortWords(rec, tone).cta);
  if (x.level) form.append("level", x.level);
  if (x.serv) form.append("serv", x.serv);
  if (x.date) form.append("date", x.date);
  if (voice) form.append("voice", voice);
  return { form, at: x.at };
}

// S15P31E109-950 (방식 1): the server keeps the original sent for the AI split and cuts every step from it at 30 fps around the step's key
// moment, so the phone sends no pictures (on the S22 about half the frames it took were blank green pictures, and the short flashed or
// stuttered). 404: the server has no original for this record, and the pictures are taken on the phone as before.
async function shortFromOriginal(rec: Rec, tone: Tone, steps: Rec["steps"], voice: string | undefined, say?: (text: string) => void): Promise<ServerShort> {
  const { form, at } = shortForm(rec, tone, steps, voice);
  form.append("record_id", rec.id);
  steps.forEach((st, i) => {
    form.append("label", st.label.replace(/\s*\(뒤\)$/, ""));
    form.append("at", at[i]);
    form.append("key", String(Math.round(keyTime(st) * 1000) / 1000));
  });
  say?.("서버에서 원본 영상으로 숏폼을 만들고 있어요");
  return call("/publish/short", { method: "POST", body: form });
}

export async function renderShort(rec: Rec, tone: Tone = "retro", opts: { voice?: string; onProgress?: (text: string) => void } = {}): Promise<ServerShort> {
  const say = opts.onProgress;
  // -531: neighbours with almost the same name are one step in the short (the record keeps both)
  let steps = mergeSimilar(rec.steps).slice(0, BURST.maxSteps);
  if (steps.length && !rec.sample) {
    try { return await shortFromOriginal(rec, tone, steps, opts.voice, say); }
    catch (e) { if ((e as { status?: number }).status !== 404) throw e; }
  }
  // the video itself: gone on a phone the record was restored on, and not kept for the sample videos; then the photos are all we have
  // S15P31E109-938: after a logout wiped the phone (-936) the original is fetched back from the server once and kept as the record's video
  const uri = steps.length ? await restoreVideo(rec.id, say).catch(() => Store.videoUri(rec.id)) : null;
  let bursts: string[][] = steps.map(() => []);
  // -531: take each step's clip where something moves (the server compares tiny candidate frames); any trouble keeps the old point
  if (uri) steps = await busiestMoments(uri, steps, rec.duration, frameAspect(tone), say).catch(() => steps);
  if (uri) {
    try { bursts = await Media.stepBursts(uri, steps, rec.duration, { aspect: frameAspect(tone), onProgress: (d, n) => say?.(pickingText(d, n)) }); }
    catch { /* every step falls back to its photo below */ }
  }
  try {
    const keep = keepWithin(bursts.map((fr) => fr.map(Media.frameBytes)), UPLOAD_BUDGET);
    const parts: { step: (typeof steps)[number]; frames: string[] }[] = [];
    steps.forEach((s, i) => {
      const frames = keep[i].map((k) => bursts[i][k]);
      // one frame or none: the sharp photo taken for the step is the better still
      if (frames.length >= 2) parts.push({ step: s, frames });
      else if (photoHere(s.thumb)) parts.push({ step: s, frames: [s.thumb!] });
      else if (frames.length) parts.push({ step: s, frames });
    });
    if (!parts.length) throw Object.assign(new Error("단계 사진이 없어요"), { status: 422 });
    const { form, at } = shortForm(rec, tone, parts.map((p) => p.step), opts.voice);
    for (let i = 0; i < parts.length; i++) {
      form.append("label", parts[i].step.label.replace(/\s*\(뒤\)$/, ""));
      form.append("at", at[i]);
      for (let j = 0; j < parts[i].frames.length; j++) await filePart(form, `frame_${i}`, parts[i].frames[j], `s${i + 1}_${String(j).padStart(2, "0")}.jpg`, "image/jpeg");
    }
    say?.(Platform.OS === "web" ? uploadText(1, 1) : uploadText(0, 1));   // the web fetch has no upload progress: it just waits for the answer
    return await call("/publish/short", { method: "POST", body: form }, undefined, { onUpload: (sent, total) => say?.(uploadText(sent, total)) });
  } finally {
    Media.dropFrames(bursts.flat());   // the burst files were made for this upload only (the steps' own photos are not in `bursts`)
  }
}

export async function postServerShort(rec: Rec, mediaId: string, title: string, description: string,
                                      privacy: "private" | "unlisted" | "public" = "private"): Promise<{ url: string; privacy: string }> {
  const form = new FormData();
  form.append("title", title.slice(0, 100));
  form.append("description", description.slice(0, 5000));
  form.append("privacy", privacy);
  form.append("record_id", rec.id);
  form.append("media_id", mediaId);
  return call("/publish/google/youtube", { method: "POST", body: form });
}

// ---------- 인스타그램 (S15P31E109-401): step photos as a carousel, the short as a reel ----------
// -769: expired = a link existed and has ended; reconnect_soon = it ends within 7 days; expires_at = when (ISO). Older servers send only the first four.
export type InstagramStatus = { instagram: { available: boolean; connected: boolean; account: string; days_left: number; expired?: boolean; reconnect_soon?: boolean; expires_at?: string } };
export const instagramStatus = (): Promise<InstagramStatus> => call("/publish/instagram/status");
export const disconnectInstagram = () => call("/publish/instagram", { method: "DELETE" });
export async function connectInstagram(): Promise<boolean> {
  const { url } = await call("/publish/instagram/start", { method: "POST", body: JSON.stringify({ back: Platform.OS === "web" ? "web" : "app" }) });
  if (Platform.OS === "web") { location.assign(url); return false; }
  const res = await WebBrowser.openAuthSessionAsync(url, BACK);
  return res.type === "success" && new URL(res.url).searchParams.get("instagram") === "ok";
}
export async function postInstagramCarousel(rec: Rec, caption: string): Promise<{ url: string }> {
  const photos = rec.steps.map((s) => s.thumb).filter(photoHere).slice(0, 10);
  if (!photos.length) throw Object.assign(new Error("no photos"), { status: 422 });
  const form = new FormData();
  form.append("caption", caption.slice(0, 2200));
  form.append("record_id", rec.id);
  for (let i = 0; i < photos.length; i++) await filePart(form, "image", photos[i], `step${i + 1}.jpg`, "image/jpeg");
  return call("/publish/instagram/carousel", { method: "POST", body: form });
}
export async function postInstagramReel(rec: Rec, caption: string, src: { mediaId?: string; video?: { uri: string; mime: string; name: string } }): Promise<{ url: string }> {
  const form = new FormData();
  form.append("caption", caption.slice(0, 2200));
  form.append("record_id", rec.id);
  if (src.mediaId) form.append("media_id", src.mediaId);
  else if (src.video) await filePart(form, "video", src.video.uri, src.video.name, src.video.mime);
  return call("/publish/instagram/reel", { method: "POST", body: form });
}

// 스토리 (S15P31E109-401): the short itself, or the finished-dish photo with the style's opening card drawn on by the server
export async function postInstagramStory(rec: Rec, tone: Tone, src: { mediaId?: string; video?: { uri: string; mime: string; name: string }; photo?: string }): Promise<{ url: string }> {
  const form = new FormData();
  form.append("record_id", rec.id);
  if (src.mediaId) form.append("media_id", src.mediaId);
  else if (src.video) await filePart(form, "video", src.video.uri, src.video.name, src.video.mime);
  else if (src.photo) {
    await filePart(form, "image", src.photo, "story.jpg", "image/jpeg");
    form.append("dish", rec.dish);
    form.append("minutes", String(Math.max(1, Math.round(rec.duration / 60))));
    rec.steps.slice(0, 10).forEach((s) => form.append("label", s.label.replace(/\s*\(뒤\)$/, "")));
    form.append("style", tone);
    form.append("hook", shortExtras(rec, rec.steps).note);   // S15P31E109-747: only what the person wrote; empty lets the design write its own line
  }
  return call("/publish/instagram/story", { method: "POST", body: form });
}
