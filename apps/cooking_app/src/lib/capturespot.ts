// 촬영 준비 (S15P31E109-873): where the phone stands (위에서 / 옆에서 / 도마 앞) decides the dotted framing guide and the words around it,
// and the live preview camera on the prep screen is only on while somebody can see it. Pure logic with no React and no device APIs, so it is
// unit tested (tests/capturespot.test.ts); capture.tsx draws what it returns and capturespotstore.ts keeps the choice on the phone.

export type SpotKey = "top" | "side" | "board";
export const SPOT_KEYS: readonly SpotKey[] = ["top", "side", "board"];
export const DEFAULT_SPOT: SpotKey = "top";

// S15P31E109-906 (team QA 11/17): people took 도마 앞 for a place they had to film from. The three places are only tips: the card picked decides the dotted
// frame and the words around it (and is kept with the record), nothing else, and the phone can stand anywhere. Said under the title of 촬영 준비.
export const SPOT_NOTE = "어디에 휴대폰을 둘지 고르면 촬영 팁을 보여 드려요. 꼭 그 자리에서 찍지 않아도 돼요.";

type Info = {
  label: string;    // the card's title
  hint: string;     // the card's second line
  tag: string;      // the heading over the preview
  tip: string;      // under the preview: what has to be inside the dotted frame
  band: string;     // the pill at the top of the camera screen
  center: string;   // the second shooting habit: where the pan, the board or the hands belong
  note: string;     // what the video card says about the saved video
  // the dotted frame: its centre (cx, cy) and width (w) as shares of the camera view, and its width ÷ height as the eye sees it (ratio)
  guide: { cx: number; cy: number; w: number; ratio: number };
};

const INFO: Record<SpotKey, Info> = {
  // from above: the pan is round, so the frame is a wide square around the middle of the picture
  top: { label: "위에서", hint: "팬이 잘 보여요", tag: "미리 보기 · 위에서 찍으면", tip: "점선 안에 팬과 손이 들어오게 맞춰 주세요",
    band: "팬이 네모 안에 들어오게 맞춰 주세요", center: "팬과 손은 가운데", note: "위에서 찍음", guide: { cx: 0.5, cy: 0.5, w: 0.84, ratio: 1 } },
  // from the side: the hands and the counter are in the lower half of the picture
  side: { label: "옆에서", hint: "손이 잘 보여요", tag: "미리 보기 · 옆에서 찍으면", tip: "점선 안에 손과 조리대가 들어오게 맞춰 주세요",
    band: "손이 네모 안에 들어오게 맞춰 주세요", center: "손과 조리대는 아래쪽에", note: "옆에서 찍음", guide: { cx: 0.5, cy: 0.68, w: 0.88, ratio: 1.3 } },
  // in front of the board: a board is a wide, flat rectangle a little below the middle
  board: { label: "도마 앞", hint: "도마가 잘 보여요", tag: "미리 보기 · 도마 앞에서 찍으면", tip: "점선 안에 도마와 손이 들어오게 맞춰 주세요",
    band: "도마가 네모 안에 들어오게 맞춰 주세요", center: "도마와 손은 가운데", note: "도마 앞에서 찍음", guide: { cx: 0.5, cy: 0.52, w: 0.84, ratio: 1.6 } },
};

export const spotInfo = (spot: SpotKey): Info => INFO[spot];
export const isSpot = (v: unknown): v is SpotKey => typeof v === "string" && (SPOT_KEYS as readonly string[]).includes(v);
// a route parameter (string or list of strings), a stored string or anything else → a place, or nothing
export const parseSpot = (v: unknown): SpotKey | undefined => { const one = Array.isArray(v) ? v[0] : v; return isSpot(one) ? one : undefined; };

// ---------- the dotted frame ----------
// shares (0..1) of the camera view. The frame keeps its shape as the eye sees it on any phone: its height follows the view's width ÷ height
// (a tall phone gets a lower frame than a short one), it stays EDGE away from every side and is never taller than MAX_HEIGHT.
export type GuideBox = { left: number; top: number; width: number; height: number };
const REFERENCE_ASPECT = 1080 / 2340;   // Galaxy S22, the phone the shape was drawn on
const EDGE = 0.04, MAX_HEIGHT = 0.6;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export function guideBox(spot: SpotKey, viewAspect: number): GuideBox {
  const g = INFO[spot].guide;
  const a = Number.isFinite(viewAspect) && viewAspect > 0 ? clamp(viewAspect, 0.3, 1.2) : REFERENCE_ASPECT;
  let width = g.w;
  let height = (width * a) / g.ratio;
  if (height > MAX_HEIGHT) { height = MAX_HEIGHT; width = (height * g.ratio) / a; }
  width = Math.min(width, 1 - 2 * EDGE);
  return { left: clamp(g.cx - width / 2, EDGE, 1 - EDGE - width), top: clamp(g.cy - height / 2, EDGE, 1 - EDGE - height), width, height };
}
// the same box as the percentages a React Native style takes (one decimal is finer than a pixel on any phone)
export type Pct = `${number}%`;
const pct = (n: number): Pct => `${Math.round(n * 1000) / 10}%`;
export const guideStyle = (b: GuideBox): { left: Pct; top: Pct; width: Pct; height: Pct } => ({ left: pct(b.left), top: pct(b.top), width: pct(b.width), height: pct(b.height) });

// ---------- the preview camera ----------
// the preview is a small copy of the camera screen: the same shape as the phone's window, so the frame lies on the same part of the picture
export function previewSize(win: { width: number; height: number }): { height: number; aspect: number } {
  const raw = win.width / win.height;
  return { height: Math.round(clamp(win.height * 0.32, 170, 290) || 170), aspect: Number.isFinite(raw) && raw > 0 ? clamp(raw, 0.4, 0.75) : REFERENCE_ASPECT };
}

// The preview camera runs only while the prep screen is on top, the app is in front, the camera is allowed, and the person has not pressed
// 녹화 시작 yet. Off means the CameraView is not mounted at all, so the phone's camera is let go (a paused view would still hold it).
export const previewCameraOn = (s: { prep: boolean; granted: boolean; focused: boolean; appActive: boolean; starting: boolean }): boolean =>
  s.prep && s.granted && s.focused && s.appActive && !s.starting;

// Android lets one CameraView use the camera at a time, and a view that is taken down releases it a moment later. 녹화 시작 therefore goes
// in two steps: the preview camera comes down first, and the recording camera is mounted only after this wait. Nothing to wait for when
// no preview camera was running (no permission yet, or the app was in the background).
export const CAMERA_HANDOFF_MS = 300;
export const handoffWaitMs = (previewWasOn: boolean): number => (previewWasOn ? CAMERA_HANDOFF_MS : 0);
// The hand-over itself, so the order is one tested function the screen calls: stopPreview unmounts the preview CameraView, then (after the
// wait) startRecording lets the screen mount the recording CameraView. A failing wait or step stops here and never mounts the second camera.
export async function handOffCamera(o: {
  previewWasOn: boolean;
  stopPreview: () => void;
  startRecording: () => void | Promise<void>;
  wait?: (ms: number) => Promise<void>;
}): Promise<void> {
  o.stopPreview();
  const ms = handoffWaitMs(o.previewWasOn);
  if (ms > 0) await (o.wait ?? ((n: number) => new Promise<void>((done) => setTimeout(done, n))))(ms);
  await o.startRecording();
}

// ---------- the spot of a recording, kept on the phone ----------
// The recording's place is not part of what is sent to the team server. It is kept by record id from the moment the split starts until the
// record is saved (capturespotstore.ts), and then it is a field of the record on the phone (Rec.spot). Only the newest few are kept.
export type SpotMap = Record<string, SpotKey>;
export const SPOT_MAP_MAX = 40;
export function parseSpotMap(raw: string | null | undefined): SpotMap {
  const out: SpotMap = {};
  try {
    const v = raw ? JSON.parse(raw) : null;
    if (v && typeof v === "object" && !Array.isArray(v)) for (const [id, spot] of Object.entries(v)) if (isSpot(spot)) out[id] = spot;
  } catch { /* unreadable: start again */ }
  return out;
}
export function putSpot(map: SpotMap, id: string, spot: SpotKey, max = SPOT_MAP_MAX): SpotMap {
  const next: SpotMap = {};
  for (const [k, v] of Object.entries(map)) if (k !== id) next[k] = v;
  next[id] = spot;
  const ids = Object.keys(next);
  return ids.length <= max ? next : Object.fromEntries(ids.slice(ids.length - max).map((k) => [k, next[k]]));
}
// a record that has its own place keeps it; one without gets the place its recording was made at
export const stampSpot = <T extends { spot?: SpotKey }>(rec: T, spot: SpotKey | undefined): T => (spot && !rec.spot ? { ...rec, spot } : rec);
