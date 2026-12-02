// 숏폼 스타일 8가지의 이름·설명·옛 값 옮기기 (S15P31E109-747). 순수 함수와 표만 있어 단위 시험이 쉽다(저장소·React 없음).
//
// 스타일 = 서버(ShortRender.Look)가 그리는 시안 8가지. 제품 책임자가 승인했고 제목·단계 번호는 리틱체로 서버에서만 그린다
// (글꼴 파일은 앱·웹으로 나가지 않는다: 리틱체 라이선스는 파일 재배포·수정을 금지한다).
// 말투(persona)는 따로 있다: 글 문장(domain.ts)·목소리(shortvoice.ts)·글 꾸밈(postdeco.ts)은 옛 여섯 말투(speed·vlog·diet·meme·info·story)
// 표를 그대로 쓰고, 새 스타일이 어느 말투를 이어받는지는 아래 말투 표가 정한다(서버의 같은 표와 같아야 하고, 서버 시험이 이 파일을 읽어 확인한다).

export type Tone = "retro" | "magazine" | "neon" | "counter" | "sticker" | "polaroid" | "timeline" | "wide";
export type Persona = "speed" | "vlog" | "diet" | "meme" | "info" | "story";

export const TONES: [Tone, string][] = [
  ["retro", "레트로 예능"], ["magazine", "매거진 커버"], ["neon", "네온 야식"], ["counter", "큰 숫자 카운터"],
  ["sticker", "스티커 라벨"], ["polaroid", "폴라로이드"], ["timeline", "진행 타임라인"], ["wide", "와이드 스트레치"],
];

// 고르는 화면에서 이름 밑에 보이는 설명: 모양, 그리고 글·목소리의 말투
export const TONE_INFO: Record<Tone, string> = {
  retro: "예능 자막: 노란 테두리 큰 제목과 노란 마커 자막, 위쪽 노란 진행 막대가 단계마다 차올라요. 신나는 말투",
  magazine: "잡지 표지: 가는 흰 테두리와 왼쪽 정렬 큰 제목, 큼직한 단계 번호. 사연을 들려주는 말투",
  neon: "네온 간판: 영상을 어둡게 깔고 분홍·하늘색으로 빛나는 글자. 차분한 말투",
  counter: "큰 숫자: 주황색 큰 숫자로 '3 / 10'처럼 지금이 몇 번째 단계인지 한눈에. 또렷하고 정돈된 말투",
  sticker: "스티커: 기울어진 둥근 스티커 라벨에 제목과 단계 이름을 붙여요. 장난스러운 말투",
  polaroid: "폴라로이드: 크림색 종이에 정사각형 사진 칸, 감성 사진첩 느낌. 차분한 말투",
  timeline: "진행 타임라인: 아래 선 위의 점이 단계 수만큼 있고, 영상이 단계에 닿을 때마다 하나씩 채워져요. 또렷한 말투",
  wide: "와이드 스트레치: 가로로 넓게 펼친 제목을 노란 가는 줄 두 개가 감싸요. 신나는 말투",
};

// 새 스타일이 이어받는 말투(글 문장·목소리·글 꾸밈). 서버 ShortRender.Look 의 말투 표와 같다.
export const PERSONA: Record<Tone, Persona> = {
  retro: "speed", magazine: "story", neon: "vlog", counter: "info", sticker: "meme", polaroid: "vlog", timeline: "info", wide: "speed",
};

export const DEFAULT_TONE: Tone = "retro";

// 옛 값 → 새 스타일. 앱이 이미 저장해 둔 값(여섯 말투, 그 전 세 이름)이 재시작 뒤에도 같은 느낌의 새 스타일로 이어진다.
// 서버의 ShortRender.Look.LEGACY 와 같은 짝이다(옛 앱 빌드가 옛 이름을 보내도 새 모양의 숏폼이 나간다).
export const LEGACY_TONE: Record<string, Tone> = {
  speed: "retro", vlog: "polaroid", diet: "counter", meme: "sticker", info: "timeline", story: "magazine",
  warm: "polaroid", clean: "timeline", fun: "sticker",   // S15P31E109-384 의 처음 세 이름
};

const isTone = (v: unknown): v is Tone => typeof v === "string" && TONES.some(([k]) => k === v);

// 저장된 값(새 이름, 옛 이름, 알 수 없는 값)을 지금의 스타일 이름으로. 알 수 없으면 기본(retro).
export function toneOf(v: unknown): Tone {
  if (isTone(v)) return v;
  if (typeof v === "string" && Object.prototype.hasOwnProperty.call(LEGACY_TONE, v)) return LEGACY_TONE[v];
  return DEFAULT_TONE;
}

const PERSONAS: Persona[] = ["speed", "vlog", "diet", "meme", "info", "story"];
// 스타일 → 말투. 옛 말투 이름(speed·vlog·diet·meme·info·story)이 그대로 들어와도(옛 저장값·옛 호출) 그 말투를 쓰고,
// 그 전의 warm·clean·fun 은 그것이 옮겨 간 새 스타일의 말투를, 모르는 값은 기본 스타일(retro)의 말투(speed)를 쓴다.
export function personaOf(v: unknown): Persona {
  if (typeof v === "string" && (PERSONAS as string[]).includes(v)) return v as Persona;
  return PERSONA[toneOf(v)];
}

// 공유 글 취향 (S15P31E109-747): 스타일 하나가 숏폼·블로그 글·SNS 카드·카페 후기·캡션을 모두 바꾼다.
// 예전(S15P31E109-384)에는 SNS 카드 색 테마(흰색·크림·다크)를 따로 골랐다. 스타일마다 카드 색이 정해져 있어서(cardskin.ts) 테마는 스타일에 합쳤다:
// 저장된 값에 남은 theme 는 읽지 않고, 다음에 저장할 때 사라진다.
export type ShareStyle = { tone: Tone };
export const DEFAULT_STYLE: ShareStyle = { tone: DEFAULT_TONE };

// 저장된 글(JSON)을 지금의 스타일로. changed = 저장된 값이 옛 이름·알 수 없는 값이거나 쓰지 않는 theme 가 남아 있어 다시 써야 한다.
// 읽을 수 없는 글은 기본값(changed 도 참: 깨진 값을 그대로 두지 않는다). 아무것도 저장돼 있지 않으면 기본값이고 changed 는 거짓.
export function migrateStyle(raw: string | null | undefined): { style: ShareStyle; changed: boolean } {
  if (raw == null || raw === "") return { style: { ...DEFAULT_STYLE }, changed: false };
  let v: Record<string, unknown>;
  try {
    const parsed = JSON.parse(raw);
    v = parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return { style: { ...DEFAULT_STYLE }, changed: true };
  }
  const tone = toneOf(v.tone);
  return { style: { tone }, changed: v.tone !== tone || "theme" in v };
}
