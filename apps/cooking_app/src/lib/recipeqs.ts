// 레시피 정보 질문 카드 (0.4.17, 장효준 2026-11-22 최종 미리보기 "이대로"): 입력칸 다섯 개 대신 한 번에 질문 하나, 답은 위에 칩으로 쌓인다.
// 답은 지금까지와 똑같은 Info 칸(ingr·serv·level·note·tip, servConfirmed·levelConfirmed)에 같은 모양으로 들어간다 — 저장·서버로 보내는 형식(infosync)은 그대로다.
// 이 파일은 순수 규칙(질문, 재료 후보, 답을 Info 에 넣고 읽기)만 둔다. 화면은 components/RecipeQuestions.tsx.
import type { Info } from "./types";

export type QKey = "serv" | "level" | "ingr" | "note" | "tip";
export type Question = { key: QKey; label: string; ask: string; hint?: string; multi?: boolean; free?: boolean; max: number; placeholder?: string };

// 순서는 미리보기와 같다: 고르기만 하면 되는 것 먼저, 적어야 하는 것은 뒤에
export const QUESTIONS: Question[] = [
  { key: "serv", label: "인분", ask: "몇 인분이에요?", max: 2 },
  { key: "level", label: "난이도", ask: "만들기 어땠어요?", max: 20 },
  { key: "ingr", label: "재료", ask: "들어간 재료를 골라 주세요", hint: "단계 이름에서 찾은 재료예요. 양은 직접 적어도 돼요", multi: true, max: 300, placeholder: "직접 적기 (예: 소고기 300g)" },
  { key: "note", label: "한 줄 소개", ask: "한 줄로 소개하면?", hint: "단계 이름으로 만든 예시예요", max: 60, placeholder: "직접 적기" },
  { key: "tip", label: "나만의 팁", ask: "나만의 팁이 있나요?", free: true, max: 120, placeholder: "예: 밥은 하루 지난 걸로" },
];

export const SERV_OPTS = ["1", "2", "3", "4"];
export const LEVEL_OPTS = ["쉬움", "보통", "어려움"];

// 단계 이름·요리 이름에서 찾을 재료 이름. 긴 이름부터 찾고, 이미 찾은 글자 안의 짧은 이름(대파 안의 '파')은 다시 세지 않는다.
const INGREDIENTS = [
  "감자", "고구마", "당근", "양파", "대파", "쪽파", "마늘", "생강", "닭고기", "닭가슴살", "돼지고기", "삼겹살", "소고기", "다진 고기", "고기", "계란", "달걀",
  "두부", "김치", "밥", "라면", "국수", "파스타", "스파게티", "우동", "떡", "토마토", "버섯", "양송이", "팽이버섯", "새우", "오징어", "베이컨", "햄", "소시지",
  "스팸", "참치", "연어", "어묵", "치즈", "우유", "버터", "생크림", "양배추", "배추", "애호박", "호박", "고추", "청양고추", "피망", "파프리카", "오이", "부추",
  "시금치", "콩나물", "숙주", "브로콜리", "옥수수", "멸치", "다시마", "밀가루", "빵", "카레", "짜장", "고추장", "된장", "간장", "케첩", "마요네즈", "식용유",
  "올리브유", "참기름", "들기름", "설탕", "소금", "후추", "깨", "파",
];
const BY_LENGTH = [...INGREDIENTS].sort((a, b) => b.length - a.length);

/** ingredient names found in the step names (and the dish name), in the order they first appear; at most `limit` */
export function ingredientHints(labels: string[], dish = "", limit = 8): string[] {
  const found: { name: string; at: number }[] = [];
  const texts = [...labels, dish];
  texts.forEach((text, ti) => {
    const taken: boolean[] = Array.from({ length: text.length }, () => false);
    for (const name of BY_LENGTH) {
      let from = 0;
      for (;;) {
        const i = text.indexOf(name, from);
        if (i < 0) break;
        from = i + name.length;
        if (taken.slice(i, i + name.length).some(Boolean)) continue;
        for (let k = i; k < i + name.length; k++) taken[k] = true;
        if (!found.some((f) => f.name === name)) found.push({ name, at: ti * 10000 + i });
      }
    }
  });
  // 0.4.18 (0.4.17 폰 QA: '닭고기' 옆에 '고기' 칩이 따로 떴다): 다른 단계에서 찾은 더 긴 이름에 들어 있는 이름(닭고기의 고기, 대파의 파)은 빼고 긴 이름만 둔다
  const names = found.map((f) => f.name);
  return found.filter((f) => !names.some((n) => n !== f.name && n.includes(f.name))).sort((a, b) => a.at - b.at).map((f) => f.name).slice(0, limit);
}

/** the ingredients already written, one per comma (the same split as domain.ts uses for the post) */
export const ingrItems = (ingr: string) => ingr.split(/[,，\n]/).map((x) => x.trim()).filter(Boolean);
/** written back the way people type it in the old field: "감자, 당근 2개" */
export const ingrText = (items: string[]) => items.map((x) => x.trim()).filter(Boolean).join(", ");

/** example one-liners made from the dish and step names (never sent anywhere: a chip the person may tap) */
export function noteHints(dish: string, labels: string[]): string[] {
  const d = dish.trim();
  const named = d && d !== "오늘의 요리";
  const ing = ingredientHints(labels, d, 2);
  const out: string[] = [];
  if (named && ing.length >= 2 && !d.includes(ing[0])) out.push(`${ing[0]} 듬뿍 ${d}`);
  if (named) out.push(`집에서 만든 ${d}`);
  if (labels.length) out.push(`${labels.length}단계로 끝나는 ${named ? d : "집밥"}`);
  if (!named && ing.length) out.push(`${ing.join("·")} 넣은 집밥`);
  return out.filter((x) => x.length <= 60).slice(0, 2);
}

/** the answer to one question, written into the record's Info in the same shape as the old fields */
export function answer(info: Info, key: QKey, value: string): Info {
  const v = value.trim();
  if (key === "serv") return { ...info, serv: v, servConfirmed: true };
  if (key === "level") return { ...info, level: v, levelConfirmed: true };
  if (key === "ingr") return { ...info, ingr: v.slice(0, 300) };
  if (key === "note") return { ...info, note: v.slice(0, 60) };
  return { ...info, tip: v.slice(0, 120) };
}

/** what a question's chip says once it is answered; "" = not answered (the old automatic 2인분·쉬움 count as not chosen, like confirmedInfo) */
export function answered(info: Info, key: QKey): string {
  if (key === "serv") return info.serv && (info.serv !== "2" || info.servConfirmed) ? `${info.serv}인분` : "";
  if (key === "level") return info.level && (info.level !== "쉬움" || info.levelConfirmed) ? info.level : "";
  const v = (info[key] ?? "").trim();
  return v.length > 14 ? `${v.slice(0, 13)}…` : v;
}

/** any question answered: the card opens as the summary of chips instead of "적기 ›" */
export const anyAnswered = (info: Info) => QUESTIONS.some((q) => !!answered(info, q.key));
