// 카페 후기 글 (S15P31E109-862, 제품 책임자 피드백: "AI 가 쓴 티가 난다", "사진이 먼저 줄줄이 나오고 글이 뒤에 몰려 있다").
// 집에서 요리한 사람이 카페에 남기는 후기처럼 쓴다: 짧은 문장, 1인칭, 지난 일로 말하기("달궜어요"), "1단계:" 같은 번호 목록 없이.
// 글에 쓰는 말은 기록에 있는 것뿐이다: 요리 이름, 단계 이름, 영상 속 단계 길이, 사람이 적은 재료·인분·난이도·한 줄 소개·팁.
// 맛·효과·실제 조리 시간은 지어내지 않는다(시간은 영상 기준이라고 첫머리에서 한 번 밝힌다).
// 모델도 서버도 부르지 않는다. 같은 기록은 늘 같은 글이다: 단계 차례와 기록 번호로 글머리·말끝·시간 말투를 돌려 쓸 뿐 무작위가 없다.
// 스타일마다 다른 말(제목·글머리·말끝·팁 앞말·질문)은 poststyle.ts 의 틀(KITS[..].cafe)에 있다. 순수 함수만 있어 단위 시험이 쉽다.
import type { CafeBlock } from "./domain";
import { fill, type Kit } from "./poststyle";

/** 카페 글 하나에 붙는 사진의 최대 장수. 서버 NaverPublish.MAX_PHOTOS(services/app-service)와 같아야 한다 */
export const CAFE_MAX_PHOTOS = 6;
/** 영상 속 길이가 이 초 이상인 단계만 걸린 시간을 말한다(domain.ts 의 stepSaid 와 같은 기준) */
export const MIN_TIMED = 8;

const clock = (s: number) => (Number.isFinite(s) && s >= 0 ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "0:00");
const pick = <T>(xs: T[], k: number): T => xs[((k % xs.length) + xs.length) % xs.length];
const hasBatchim = (ch: string) => {
  const c = ch.charCodeAt(0) - 0xac00;
  return c >= 0 && c < 11172 && c % 28 !== 0;
};
const topic = (w: string) => w + (hasBatchim(w.slice(-1)) ? "은" : "는");

// 마침표·느낌표·물음표·웃음(ㅋㅋ ㅎㅎ ㅠㅠ)·이모지로 끝나지 않는 문장에는 마침표를 붙여, 뒤에 오는 문장이 이어 붙지 않게 한다
export const endSentence = (t: string) => (/[.!?…~。ㅋㅎㅠㅜ]$|\p{Extended_Pictographic}️?$/u.test(t) ? t : `${t}.`);

// ---------- 말로 읽히는 숫자 ----------
const ORD = ["첫", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열"];
/** 1 → "첫 번째", 2 → "두 번째", … 열 번째 다음부터는 "11번째" */
export const ordinal = (i: number) => (i >= 1 && i <= ORD.length ? `${ORD[i - 1]} 번째` : `${i}번째`);

/** 초 → "40초", "1분 10초", "4분": grain 초 단위로 가까운 값으로 읽는다. 시간이 아닌 값(0 이하, 숫자 아님)은 "" */
export function spoken(sec: number, grain = 5): string {
  if (!Number.isFinite(sec) || sec <= 0) return "";
  const s = Math.max(grain, Math.round(sec / grain) * grain);
  if (s < 60) return `${s}초`;
  const m = Math.floor(s / 60), r = s % 60;
  if (m >= 60) return `${Math.floor(m / 60)}시간${m % 60 ? ` ${m % 60}분` : ""}`;
  return r ? `${m}분 ${r}초` : `${m}분`;
}

// ---------- 단계 이름 → "~했어요" ----------
// [-기 로 끝나는 말, 지난 일로 말할 때의 끝맺음, 시간이 걸리는 동작인가]. 시간이 걸리는 동작은 "양파 1분쯤 볶았어요"처럼 시간을 동사 앞에 넣을 수 있다.
// "을/를"은 일부러 붙이지 않는다: "양파 볶았어요", "기름 둘렀어요"가 말로 쓰는 글에 더 자연스럽고, 앞말이 명사가 아닐 때("끓이거나")의 잘못된 조사도 없다.
const VERBS: [string, string, boolean][] = [
  ["볶기", "볶았어요", true], ["끓이기", "끓였어요", true], ["굽기", "구웠어요", true], ["삶기", "삶았어요", true], ["졸이기", "졸였어요", true],
  ["익히기", "익혔어요", true], ["찌기", "쪘어요", true], ["튀기기", "튀겼어요", true], ["부치기", "부쳤어요", true], ["지지기", "지졌어요", true],
  ["데치기", "데쳤어요", true], ["젓기", "저었어요", true], ["섞기", "섞었어요", true], ["버무리기", "버무렸어요", true], ["무치기", "무쳤어요", true],
  ["비비기", "비볐어요", true], ["주무르기", "주물렀어요", true], ["치대기", "치댔어요", true], ["으깨기", "으깼어요", true], ["갈기", "갈았어요", true],
  ["다지기", "다졌어요", true], ["썰기", "썰었어요", true], ["자르기", "잘랐어요", true], ["다듬기", "다듬었어요", true], ["까기", "깠어요", true],
  ["씻기", "씻었어요", true], ["헹구기", "헹궜어요", true], ["불리기", "불렸어요", true], ["재우기", "재워 뒀어요", true], ["식히기", "식혔어요", true],
  ["데우기", "데웠어요", true], ["달구기", "달궜어요", true], ["뒤적이기", "뒤적였어요", true], ["풀기", "풀었어요", true], ["만들기", "만들었어요", true],
  ["말기", "말았어요", true], ["굴리기", "굴렸어요", true], ["짓기", "지었어요", true], ["들이기", "들였어요", true], ["얼리기", "얼렸어요", true],
  ["녹이기", "녹였어요", true], ["돌리기", "돌렸어요", true], ["말리기", "말렸어요", true], ["담그기", "담갔어요", true], ["두기", "뒀어요", true],
  ["우리기", "우렸어요", true], ["지켜보기", "지켜봤어요", true], ["기다리기", "기다렸어요", true], ["먹기", "먹었어요", true], ["빚기", "빚었어요", true],
  ["밀기", "밀었어요", true], ["닦기", "닦았어요", true],
  ["넣기", "넣었어요", false], ["담기", "담았어요", false], ["올리기", "올렸어요", false], ["얹기", "얹었어요", false], ["뿌리기", "뿌렸어요", false],
  ["두르기", "둘렀어요", false], ["붓기", "부었어요", false], ["깔기", "깔았어요", false], ["덮기", "덮었어요", false], ["뒤집기", "뒤집었어요", false],
  ["켜기", "켰어요", false], ["끄기", "껐어요", false], ["열기", "열었어요", false], ["닫기", "닫았어요", false], ["접기", "접었어요", false],
  ["펴기", "폈어요", false], ["빼기", "뺐어요", false], ["꺼내기", "꺼냈어요", false], ["짜기", "짰어요", false], ["찍기", "찍었어요", false],
  ["치기", "쳤어요", false], ["곁들이기", "곁들였어요", false], ["놓기", "놨어요", false], ["맞추기", "맞췄어요", false], ["줄이기", "줄였어요", false],
  ["높이기", "높였어요", false], ["낮추기", "낮췄어요", false], ["건지기", "건졌어요", false], ["내기", "냈어요", false], ["꽂기", "꽂았어요", false],
  ["입히기", "입혔어요", false], ["묻히기", "묻혔어요", false], ["끼우기", "끼웠어요", false], ["채우기", "채웠어요", false], ["비우기", "비웠어요", false],
  ["따르기", "따랐어요", false], ["잠그기", "잠갔어요", false], ["맛보기", "맛봤어요", false], ["보기", "봤어요", false], ["주기", "줬어요", false],
  ["가르기", "갈랐어요", false], ["바르기", "발랐어요", false], ["감싸기", "감쌌어요", false], ["싸기", "쌌어요", false], ["마치기", "마쳤어요", false],
  ["모으기", "모았어요", false], ["합치기", "합쳤어요", false], ["나누기", "나눴어요", false], ["옮기기", "옮겼어요", false], ["털기", "털었어요", false],
  ["세우기", "세웠어요", false], ["눕히기", "눕혔어요", false], ["찢기", "찢었어요", false], ["뜯기", "뜯었어요", false], ["벗기기", "벗겼어요", false],
  ["쪼개기", "쪼갰어요", false], ["펼치기", "펼쳤어요", false], ["뜨기", "떴어요", false], ["푸기", "펐어요", false],
  ["하기", "했어요", false],   // "손질하기" → "손질했어요"(붙여 쓴다)
];
const BY_LENGTH = [...VERBS].sort((a, b) => b[0].length - a[0].length);   // 긴 끝말이 먼저: "지켜보기"가 "보기"보다, "꺼내기"가 "내기"보다 먼저 맞는다
// 이름이 "~기"가 아니어도 "했어요"를 붙여 말이 되는 명사: "팽이버섯 넣고 마무리" → "…마무리했어요"
const NOUN_DO = /(마무리|손질|준비|완성|예열|세팅|밑간|양념|반죽|숙성|토핑|플레이팅|세척|해동|조리|가열|혼합|투입|추가|간)$/;

const isVerbNoun = (w: string) => w.endsWith("기") && VERBS.some(([end]) => w.endsWith(end));
// "볶기·섞기" → "볶고 섞기", "재료 손질·넣기" → "재료 손질하고 넣기", "소고기·채소 볶기" → "소고기하고 채소 볶기"(고기의 "기"를 동사로 읽지 않는다)
const joinDots = (s: string) => s.replace(/([가-힣]+)·(?=\S)/g, (_m, w: string) => (isVerbNoun(w) ? `${w.slice(0, -1)}고 ` : `${w}하고 `));

/** 단계 이름 한 줄을 말로 옮긴 것. 문장은 head + verb 이고, lead 는 글머리를 붙여도 되는지, durative 는 시간을 동사 앞에 넣어도 되는지 */
export type Said = { lead: boolean; head: string; verb: string; durative: boolean };
export function said(label: string): Said {
  const clean = joinDots(String(label ?? "").replace(/\s*\(뒤\)\s*$/, "").replace(/[.!?~…\s]+$/u, "").trim());
  if (!clean) return { lead: false, head: "", verb: "이 단계도 했어요", durative: false };
  for (const [end, past, durative] of BY_LENGTH) {
    if (clean.endsWith(end)) return { lead: true, head: clean.slice(0, clean.length - end.length), verb: past, durative };
  }
  if (NOUN_DO.test(clean)) return { lead: true, head: clean, verb: "했어요", durative: false };
  // 동작을 알아볼 수 없는 이름은 말을 지어내지 않고 이름만 말한다
  return { lead: false, head: `${topic(clean)} `, verb: "이렇게 했어요", durative: false };
}

// ---------- 글 ----------
export type CafeIn = {
  dish: string; steps: { label: string; start: number; end: number }[]; duration: number; mark: boolean;
  note: string; ingr: string[]; serv: string; level: string; tip: string;
};

const LEVEL: Record<string, string> = { 쉬움: "쉬운 편이에요", 보통: "보통이에요", 어려움: "좀 어려운 편이에요" };
// 단계 시간 말투 네 가지. 걸린 시간은 영상 속 단계 길이다(소개에서 영상 기준이라고 밝힌다)
const AFTER: ((t: string) => string)[] = [
  (t) => `${t}쯤 걸렸어요.`,
  (t) => `${t} 정도 걸렸네요.`,
  (t) => `영상으로는 ${t}쯤이에요.`,
  (t) => `시간은 ${t} 정도였어요.`,
];

function stepText(st: CafeIn["steps"][number], i: number, n: number, c: Kit["cafe"], seed: number): string {
  const w = said(st.label);
  const pool = i === 0 ? c.lead.first : i === n - 1 && n > 2 ? c.lead.last : c.lead.mid;
  const lead = w.lead ? fill(pick(pool, i === 0 ? seed : i + seed), { i: i + 1, n, t: clock(st.start), o: ordinal(i + 1) }) : "";
  // 걸린 시간: 영상 속 길이가 MIN_TIMED 초 이상인 단계만. 단계가 여섯 개를 넘는 긴 글은 셋 중 하나쯤 시간 없이 둔다(모든 단계가 같은 꼴이면 기계가 쓴 글 같다)
  const t = st.end - st.start >= MIN_TIMED && !(n > 5 && (i + seed) % 3 === 2) ? spoken(st.end - st.start) : "";
  const form = (3 * i + seed) % 4;   // 0·2: 시간을 문장 뒤에 따로, 1·3: 시간이 걸리는 동사면 문장 안에("양파 1분쯤 볶았어요")
  const inside = !!t && w.durative && (form === 1 || form === 3) && (w.head === "" || w.head.endsWith(" "));
  const sentence = `${w.head}${inside ? `${t}쯤 ` : ""}${w.verb}${pick(c.tail, i + seed)}`;
  return `${lead ? `${lead} ` : ""}${sentence}${t && !inside ? ` ${AFTER[form](t)}` : ""}`;
}

/**
 * 카페 후기의 문단들. 맨 앞이 소개(한 문단), 이어서 재료, 단계마다 한 문단(처음 CAFE_MAX_PHOTOS 단계에는 사진 자리가 붙는다),
 * 팁, 맨 끝이 마무리 질문과 쿠킹테이블 표시 한 줄이다. 사진은 그 단계 글 바로 위에 놓이므로(postdeco.ts) 문단과 사진 자리가 같은 순서로 번갈아 나온다.
 */
export function cafeBlocks(x: CafeIn, kit: Kit, seed: number): CafeBlock[] {
  const c = kit.cafe, n = x.steps.length;
  const v = { d: x.dish, n, sv: x.serv ? `${x.serv}인분` : "" };
  const timed = x.steps.some((s) => s.end - s.start >= MIN_TIMED);
  // 소개: 사람이 적은 한 줄 소개가 있으면 그것이 첫 문장이고, 없으면 스타일의 첫 문장. 그 뒤에 인분·난이도·영상 길이를 한 줄씩 짧게 붙인다
  const level = x.level ? `난이도는 ${LEVEL[x.level] ?? `${x.level}이에요`}` : "";
  const made = x.serv && level ? `${x.serv}인분 만들었고 ${level}.` : x.serv ? `${x.serv}인분 만들었어요.` : level ? `${level}.` : "";
  const video = x.duration > 0 ? `영상은 ${spoken(x.duration, x.duration >= 120 ? 30 : 5)}쯤 찍었${timed ? "고 단계별 시간은 영상 기준이에요" : "어요"}.` : "";
  const open = [endSentence(x.note || fill(c.open, v)), made, video].filter(Boolean).join(" ");
  return [
    { text: open, kind: "open" },
    ...(x.ingr.length ? [{ text: fill(c.ingr, { ...v, x: x.ingr.join(", ") }), kind: "ingr" as const }] : []),
    ...x.steps.map((st, i): CafeBlock => ({ text: stepText(st, i, n, c, seed), photo: i < CAFE_MAX_PHOTOS ? i : undefined, kind: "step" })),
    ...(x.tip ? [{ text: `${c.tip} ${endSentence(x.tip)}`, kind: "tip" as const }] : []),
    { text: fill(c.ask, v), kind: "ask" },
    ...(x.mark ? [{ text: "(쿠킹테이블 앱으로 찍고 정리했어요)", kind: "mark" as const }] : []),
  ];
}
