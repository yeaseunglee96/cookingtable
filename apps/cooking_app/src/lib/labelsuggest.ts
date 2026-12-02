// 이름 추천 (S15P31E109-799): a few names to tap under the name box of "단계 고치기", so a step can be named without typing it out.
// Pure logic, no React and no model or server call (tests/labelsuggest.test.ts). What is offered:
//   1. the name the AI first gave the stretch this step covers (draft.firstSteps), when it differs from the name now: the AI step that
//      overlaps this step the most. It is the one a person may want back, also after the name was changed more than once;
//   2. the ingredient words of the name now (when it has none, of the AI's name) with the common cooking words the app already knows
//      (넣기 · 볶기 · 끓이기 · 썰기 · 섞기 · 담기, the first six of domain.ts's VERBS): "양파·마늘 볶기" gives "양파·마늘 넣기",
//      "양파·마늘 끓이기" and so on. A name with no ingredient word in it ("볶기·섞기", "그릇에 담기", "단계 3") offers the bare words.
// Ingredient words are read from the name by its shape, the way the AI writes it: nouns first (joined by · or a space, maybe with a particle
// such as 와 or 에), the action last ("팬에 기름 두르기", "밥 넣고 볶기"). A word is left out when it is a verb form (…기 · …고 · …며 · …서 · …요 ...),
// a tool or a place (팬, 냄비, 그릇), an adverb (그대로, 천천히), a word about the action itself (마무리, 손질), a number or a default name
// ("단계 2"). This is a hint, not a recipe model: the person always sees the name that goes in and can edit it.
export type Span = { start: number; end: number };
export type FirstStep = { label: string; start: number; end: number };

// the order the owner asked for; the first six of domain.ts's VERBS
export const SUGGEST_VERBS = ["넣기", "볶기", "끓이기", "썰기", "섞기", "담기"] as const;
// "베이컨·버섯·마늘·새우 볶기" would not fit a chip: the first three ingredient words
export const MAX_WORDS = 3;
// the app service refuses a step name longer than this (RatingApi.checkDraft), so a name that would be longer is not offered
export const MAX_NAME = 60;

// what is compared and shown: the name with its spaces tidied (a name in the draft may have two spaces or one at the end)
export const tidy = (s: string) => s.replace(/\s+/g, " ").trim();

// ---- reading the ingredient words ----
const SEPARATORS = /[\s·ㆍ・,/+&]+/;
// a form of a verb: 넣기 · 넣고 · 섞으며 · 넣어서 · 올려 · 기울여 · 해서 · 눌러 ... (a fish that ends in 어 — 오징어, 연어 — is a noun, so 어 is not on the list; the few
// …어 verb forms that cooking names use are in VERB_EO)
const VERB_FORM = /(기|고|며|서|요|다|아|여|워|해|러|려|쳐|져)$/;
const VERB_EO = new Set(["넣어", "섞어", "저어", "덮어", "얹어", "부어", "씻어", "털어", "찍어", "걸어"]);
// nouns that end like a verb form
const NOUN_ENDING_LIKE_VERB = /(고기|건더기|다시다)$/;
// a particle on a noun: "소스와", "팬에", "그릇에서", "버터로". 사과 is an apple, not 사 + 과.
const PARTICLE = /(에서|으로|에|와|과|을|를|로)$/;
const KEEP_WHOLE = new Set(["사과"]);
const ADVERB = /(하게|럽게|롭게|히)$/;
// not an ingredient: tools and places, heat, adverbs, the words about the action itself, "step"
const NOT_INGREDIENT = new Set([
  "팬", "프라이팬", "웍", "냄비", "솥", "불", "센불", "중불", "약불", "뚜껑", "그릇", "접시", "도마", "칼", "주걱", "국자", "가스레인지", "인덕션",
  "그대로", "다시", "먼저", "바로", "잘", "골고루", "고루", "살짝", "조금", "많이", "한번", "함께", "같이", "모두", "전부", "계속", "잠시", "약간", "듬뿍",
  "마무리", "손질", "준비", "완성", "플레이팅", "시식", "세팅", "예열", "조리", "요리", "시작", "정리", "숙성", "휴지", "보관",
  "앞면", "뒷면", "양면", "겉면", "한쪽", "반대쪽", "앞", "뒤", "위", "아래", "단계", "영상", "장면",
]);

/** the ingredient words of a name, in the order they are written, each once: "양파·마늘 볶기" gives ["양파", "마늘"]; none for "볶기·섞기" */
export function ingredientWords(label: string): string[] {
  const out: string[] = [];
  for (const raw of label.replace(/\([^)]*\)/g, " ").split(SEPARATORS)) {
    const word = raw.replace(/^[^가-힣A-Za-z0-9]+|[^가-힣A-Za-z0-9]+$/g, "");
    if (!/^[가-힣A-Za-z]+$/.test(word)) continue;   // empty, or has a number in it ("2단계", "3분")
    if (NOT_INGREDIENT.has(word) || ADVERB.test(word)) continue;
    if ((VERB_FORM.test(word) && !NOUN_ENDING_LIKE_VERB.test(word)) || VERB_EO.has(word)) continue;
    const noun = word.length >= 2 && !KEEP_WHOLE.has(word) ? word.replace(PARTICLE, "") : word;
    if (!noun || NOT_INGREDIENT.has(noun) || out.includes(noun)) continue;
    out.push(noun);
  }
  return out;
}

// a thing that is not cut in slices: a liquid, a sauce, a powder, a seasoning, cooked rice or noodles. "물 썰기" is not offered.
const NOT_SLICED = /(소스|가루|기름|오일|육수|국물|양념|시럽|식초|간장|된장|고추장|쌈장|케첩|마요네즈|소금|설탕|후추|참깨|들깨|우유|크림|맛술|와인|청주|미림)$|^(물|술|깨|즙|꿀|밥|죽|면|국수|스파게티|파스타|소면|당면|라면|국|탕|찌개)$/;

// ---- the AI's own name for the stretch ----
/** the name the AI gave the stretch that `step` covers now: the AI step it overlaps the most (the earlier one on a tie). undefined: the draft has no
 *  AI steps (split by hand, a sample) or the step overlaps none of them. */
export function originalLabel(first: readonly FirstStep[] | undefined, step: Span): string | undefined {
  let best: string | undefined;
  let most = 0;
  for (const f of first ?? []) {
    const overlap = Math.min(f.end, step.end) - Math.max(f.start, step.start);
    if (overlap > most) { most = overlap; best = f.label; }
  }
  return best;
}

export type Suggestions = {
  original?: string;   // the AI's first name for this step, when it differs from the name now
  names: string[];     // cooking words with the step's ingredient words
};

/** What to offer under the name box. `label` is the step's saved name (not what is being typed: the chips stay put while a person types). */
export function suggestNames(o: { label: string; step: Span; first?: readonly FirstStep[] }): Suggestions {
  const now = tidy(o.label);
  const ai = originalLabel(o.first, o.step);
  const original = ai !== undefined && tidy(ai) && tidy(ai) !== now ? tidy(ai) : undefined;
  const mine = ingredientWords(now);
  const words = (mine.length ? mine : ingredientWords(original ?? "")).slice(0, MAX_WORDS);
  const head = words.join("·");
  const sliceable = !words.some((w) => NOT_SLICED.test(w));
  const names: string[] = [];
  for (const verb of SUGGEST_VERBS) {
    if (verb === "썰기" && !sliceable) continue;
    const name = head ? `${head} ${verb}` : verb;
    if (name.length <= MAX_NAME && name !== now && name !== original && !names.includes(name)) names.push(name);
  }
  return { original, names };
}
