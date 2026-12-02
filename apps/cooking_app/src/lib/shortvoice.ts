// 숏폼 목소리 (S15P31E109-534). The server reads the short's words aloud (Google Cloud Text-to-Speech, Korean Chirp3-HD voices).
// Every speech style has its own default voice and a short list of voices to pick from, with easy names. The pick is remembered for
// the next short (voice.ts keeps it). Pure data and choosing rules, so it is unit tested; the names are the server's voice names.
// S15P31E109-747: the 8 short designs (Tone) read in the voice of the speech style they inherit (stylecore PERSONA, the same table as the
// server's ShortRender.Look.PERSONA), so the lists, the defaults and the remembered picks below stay keyed by the six speech styles and
// nothing the person already picked is lost. Every function that takes a style also takes a design (or an older style name).
import { personaOf, type Persona, type Tone } from "./stylecore";

export type VoiceOption = { id: string; name: string; gender: "여" | "남"; hint: string };
const v = (id: string, name: string, gender: "여" | "남", hint: string): [string, VoiceOption] => [id, { id, name, gender, hint }];

// every voice the app offers: the id is the Google voice name (ko-KR-Chirp3-HD-<id>), the name is what the person sees.
// The names and one-line hints put the voice character Google publishes for these voices (Zephyr bright, Puck upbeat, Charon
// informative, Achernar soft, ...) into easy Korean; they were not all judged by ear, so a wrong feel is fixed here, in one place.
export const VOICE_BOOK: Record<string, VoiceOption> = Object.fromEntries([
  v("Zephyr", "밝은 언니", "여", "통통 튀는 밝은 목소리"),
  v("Aoede", "산뜻한 언니", "여", "가볍고 산뜻한 목소리"),
  v("Autonoe", "맑은 언니", "여", "맑고 또랑또랑한 목소리"),
  v("Leda", "발랄한 동생", "여", "어리고 발랄한 목소리"),
  v("Puck", "장난꾸러기", "남", "신나고 장난스러운 목소리"),
  v("Fenrir", "신난 오빠", "남", "들뜬 신나는 목소리"),
  v("Achernar", "부드러운 언니", "여", "조용하고 부드러운 목소리"),
  v("Vindemiatrix", "다정한 언니", "여", "다정하고 나긋한 목소리"),
  v("Sulafat", "따뜻한 언니", "여", "포근하고 따뜻한 목소리"),
  v("Achird", "친근한 오빠", "남", "편하고 친근한 목소리"),
  v("Umbriel", "차분한 친구", "남", "느긋하고 차분한 목소리"),
  v("Charon", "친절한 선생님", "남", "설명을 잘해 주는 목소리"),
  v("Erinome", "또렷한 언니", "여", "발음이 또렷한 목소리"),
  v("Callirrhoe", "상냥한 친구", "여", "상냥하고 편안한 목소리"),
  v("Kore", "당찬 언니", "여", "단단하고 믿음직한 목소리"),
  v("Iapetus", "또렷한 오빠", "남", "또박또박 읽어 주는 목소리"),
  v("Algenib", "걸걸한 아저씨", "남", "걸걸하고 힘 있는 목소리"),
  v("Algieba", "매끈한 오빠", "남", "매끈하고 부드러운 목소리"),
  v("Laomedeia", "명랑한 친구", "여", "명랑하고 활기찬 목소리"),
  v("Despina", "차분한 아나운서", "여", "깔끔하게 안내하는 목소리"),
  v("Alnilam", "믿음직한 오빠", "남", "단단하고 믿음직한 목소리"),
  v("Orus", "듬직한 오빠", "남", "듬직하고 안정된 목소리"),
  v("Rasalgethi", "박식한 선생님", "남", "차근차근 알려 주는 목소리"),
  v("Sadaltager", "똑똑한 오빠", "남", "아는 것이 많은 목소리"),
]);

// the voices to pick from for each style: women and men mixed, the first one is the default (the server's own default is the same,
// ShortVoice.defaultVoice; a Java test reads this file and fails when they drift apart). Every voice of the ten listening samples
// (2 per style, 2026-11-10) is on its own style's list, so the one the person picks is already here.
export const VOICES: Record<Persona, string[]> = {
  speed: ["Zephyr", "Aoede", "Achernar", "Autonoe", "Puck", "Fenrir"],
  vlog: ["Achernar", "Autonoe", "Achird", "Vindemiatrix", "Sulafat", "Umbriel"],
  info: ["Erinome", "Callirrhoe", "Kore", "Iapetus", "Algenib", "Charon"],
  meme: ["Puck", "Fenrir", "Laomedeia", "Leda", "Algieba", "Charon"],
  diet: ["Despina", "Kore", "Alnilam", "Orus", "Rasalgethi", "Sadaltager"],
  story: ["Vindemiatrix", "Achernar", "Sulafat", "Algieba", "Umbriel", "Achird"],
};
export const DEFAULT_VOICE: Record<Persona, string> = { speed: "Zephyr", vlog: "Achernar", info: "Erinome", meme: "Puck", diet: "Despina", story: "Vindemiatrix" };

// the choice that is remembered: voice on or off, and the pick per style
// mine (S15P31E109-549): read the short in the person's own recorded voice (내 목소리 화면에서 켬); the server falls back to the style's voice
export type VoicePref = { on: boolean; pick: Partial<Record<Persona, string>>; mine?: boolean };
export const MINE = "mine";
export const DEFAULT_PREF: VoicePref = { on: true, pick: {} };

// the voices on offer for a design (its speech style's list)
export const voicesOf = (tone: Tone): string[] => VOICES[personaOf(tone)];
// the voice for a style: the remembered one when it is still on the style's list, else the style's default
export function voiceFor(p: VoicePref, tone: Tone): string {
  const k = personaOf(tone);
  const id = p.pick[k];
  return id && VOICES[k].includes(id) ? id : DEFAULT_VOICE[k];
}
// what goes to the server as `voice`: the voice name, or "" (silent) when the person turned the voice off
export const voiceField = (p: VoicePref, tone: Tone): string => (p.on ? (p.mine ? MINE : voiceFor(p, tone)) : "");
export const withMine = (p: VoicePref, mine: boolean): VoicePref => ({ ...p, mine, on: mine ? true : p.on });
export const withOn = (p: VoicePref, on: boolean): VoicePref => ({ ...p, on });
export const withPick = (p: VoicePref, tone: Tone, id: string): VoicePref => {
  const k = personaOf(tone);
  return VOICES[k].includes(id) ? { ...p, pick: { ...p.pick, [k]: id } } : p;
};

// the saved text back to a choice; anything unreadable means the defaults (voice on)
export function parsePref(raw: string | null | undefined): VoicePref {
  try {
    const o = JSON.parse(raw || "{}") as { on?: unknown; pick?: Record<string, unknown>; mine?: unknown };
    const pick: Partial<Record<Persona, string>> = {};
    for (const k of Object.keys(VOICES) as Persona[]) {
      const id = o.pick?.[k];
      if (typeof id === "string" && VOICES[k].includes(id)) pick[k] = id;
    }
    return { on: typeof o.on === "boolean" ? o.on : true, pick, ...(o.mine === true ? { mine: true } : {}) };
  } catch {
    return { ...DEFAULT_PREF, pick: {} };
  }
}

// what to tell the person when the short came out without the voice they asked for (null = nothing to say)
// -769: serverNotice is the server's own words (voice_notice, "" when nothing is wrong); the same words are kept here for an older server
export function voiceNotice(asked: boolean, status: string | undefined, spoken: boolean | undefined, voiceName?: string, wanted?: string, serverNotice?: string): string | null {
  // -549: asked for my own voice but the worker was off or slow, so the style's voice read it
  if (wanted === MINE && spoken && voiceName && voiceName !== MINE) return "내 목소리 작업기가 꺼져 있어 기본 목소리로 만들었어요";
  if (!asked || spoken) return status === "partial" ? (serverNotice || "목소리가 일부 단계에서만 들어갔어요") : null;
  if (serverNotice) return serverNotice;
  if (status === "limit") return "오늘 목소리 사용량을 다 써서 소리 없이 만들었어요";
  if (status === "error") return "목소리를 만들지 못해 소리 없이 만들었어요";
  if (status === "off") return "아직 목소리를 쓸 수 없어서 소리 없이 만들었어요";
  return null;
}

// the line under the tabs of the share screen when 숏폼 영상 is open (S15P31E109-967). The web build makes the short in the browser and puts the film's own
// sound into it; a phone gets the short from the server, which cuts it from the step scenes and puts in no sound of the film: the only sound is the voice
// of "목소리 넣기" (the same words as the subtitles), so a short made without it is silent. Before, the phone showed the web's sentence.
export const SHORT_NOTE_FORMAT = "릴스·쇼츠에 맞는 9:16 영상이에요.";
export const shortNote = (web: boolean): string => `${SHORT_NOTE_FORMAT} ${web
  ? "웹에서는 원본 소리를 담아요. 원본에 소리가 없으면 무음으로 저장돼요."
  : "휴대폰에서는 찍은 영상의 소리를 담지 않아요. 소리는 아래 '목소리 넣기'를 켜면 들어가요."}`;
// 0.4.17 (장효준 11-22 최종 미리보기 (c)): 휴대폰 숏폼 탭에서는 탭 밑 두 줄 설명을 없애고, 같은 내용을 '목소리 넣기' 줄 설명으로 옮긴다.
// 9:16 이라는 말은 카드 자체가 세로 9:16 이라 따로 적지 않는다. 웹은 원본 소리를 담으므로 탭 밑 설명(shortNote(true))을 그대로 둔다.
export const VOICE_ROW_HINT = "휴대폰 숏폼에는 찍은 영상의 소리가 들어가지 않아요. 켜면 자막과 같은 말을 읽어 줘요";
