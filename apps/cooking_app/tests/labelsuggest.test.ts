// 이름 추천 (S15P31E109-799): the names offered under the name box of "단계 고치기". Pure logic: no model, no server, no device.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { ingredientWords, MAX_NAME, MAX_WORDS, originalLabel, SUGGEST_VERBS, suggestNames, tidy } from "../src/lib/labelsuggest";

// names the AI and the people of this team really write (tests/*.ts and the AI drafts of the team)
test("ingredient words are read from a name by its shape: nouns first, the action last", () => {
  const cases: [string, string[]][] = [
    ["양파 볶기", ["양파"]],
    ["양파·마늘 볶기", ["양파", "마늘"]],
    ["양파·버섯·베이컨 볶기", ["양파", "버섯", "베이컨"]],
    ["양파 넣고 볶기", ["양파"]],
    ["김치 넣고 볶기", ["김치"]],
    ["밥 넣고 재료와 볶기", ["밥", "재료"]],
    ["소스와 면 섞기", ["소스", "면"]],                       // 와 is a particle, not part of the word
    ["팬에 기름 두르기", ["기름"]],                            // 팬 is a tool, 에 a particle
    ["파르메산 치즈 넣기", ["파르메산", "치즈"]],
    ["소고기·채소 볶기", ["소고기", "채소"]],                    // 소고기 ends like a verb form (…기) and is a noun
    ["닭고기 볶기", ["닭고기"]],
    ["토마토소스 넣고 섞기", ["토마토소스"]],
    ["재료 섞으며 볶음밥 볶기", ["재료", "볶음밥"]],             // 섞으며 is a verb form
    ["청경채 뒤적이기", ["청경채"]],
    ["오징어·새우 넣기", ["오징어", "새우"]],                    // a fish that ends in 어 is a noun
    ["사과 썰기", ["사과"]],                                    // 사과 is an apple, not 사 + 과
    ["파 넣기", ["파"]],
    ["후추 뿌리기", ["후추"]],
    ["팽이버섯 넣고 마무리", ["팽이버섯"]],                      // 마무리 is about the action
    ["양파 썰기 (뒤)", ["양파"]],                               // the marker in brackets is not a word
    ["BBQ 소스 바르기", ["BBQ", "소스"]],
    ["양파·양파 볶기", ["양파"]],                                // each once
  ];
  for (const [label, words] of cases) assert.deepEqual(ingredientWords(label), words, label);
});

test("a name with no ingredient in it has no ingredient words", () => {
  for (const label of ["볶기", "썰기", "볶기·섞기", "자르기", "손질", "팬 달구기", "웍 달구기", "웍 기울여 섞기", "그릇에 담기", "그대로 익히기", "천천히 젓기",
    "노릇하게 굽기", "단계 1", "단계 12", "", "   ", "3분 끓이기", "2단계"]) assert.deepEqual(ingredientWords(label), [], JSON.stringify(label));
});

test("the AI's name for a step is the AI step it overlaps the most", () => {
  const first = [{ label: "재료 손질", start: 0, end: 30 }, { label: "양파 볶기", start: 30, end: 90 }, { label: "그릇에 담기", start: 90, end: 120 }];
  assert.equal(originalLabel(first, { start: 30, end: 90 }), "양파 볶기");
  assert.equal(originalLabel(first, { start: 35, end: 80 }), "양파 볶기", "a step moved a little keeps its AI name");
  assert.equal(originalLabel(first, { start: 20, end: 100 }), "양파 볶기", "a step grown over its neighbours: the biggest overlap");
  assert.equal(originalLabel(first, { start: 0, end: 15 }), "재료 손질", "a step made by 나누기 from the first one");
  assert.equal(originalLabel(first, { start: 15, end: 45 }), "재료 손질", "tie: the earlier AI step");
  assert.equal(originalLabel(first, { start: 130, end: 140 }), undefined, "nothing overlaps");
  assert.equal(originalLabel(first, { start: 90, end: 90 }), undefined, "an empty stretch overlaps nothing");
  assert.equal(originalLabel(undefined, { start: 0, end: 10 }), undefined, "split by hand: no AI steps");
  assert.equal(originalLabel([], { start: 0, end: 10 }), undefined);
});

test("the suggestions: the AI's name first when it differs, then the cooking words on the ingredient words, never the name it already has", () => {
  const first = [{ label: "양파 썰기", start: 0, end: 20 }, { label: "양파 볶기", start: 20, end: 60 }];
  const s = suggestNames({ label: "양파 볶기", step: { start: 20, end: 60 }, first });
  assert.equal(s.original, undefined, "the AI's name is the name now: nothing to offer back");
  assert.deepEqual(s.names, ["양파 넣기", "양파 끓이기", "양파 썰기", "양파 섞기", "양파 담기"], "볶기 is left out: it is the name now");
  const changed = suggestNames({ label: "마늘 넣기", step: { start: 20, end: 60 }, first });
  assert.equal(changed.original, "양파 볶기", "the name was changed: the AI's name can come back");
  assert.deepEqual(changed.names, ["마늘 볶기", "마늘 끓이기", "마늘 썰기", "마늘 섞기", "마늘 담기"], "built on the words of the name now, not the AI's");
  assert.deepEqual(SUGGEST_VERBS, ["넣기", "볶기", "끓이기", "썰기", "섞기", "담기"], "the six words, in the owner's order");
});

test("every cooking word is offered once with all of the ingredient words (at most three)", () => {
  const s = suggestNames({ label: "베이컨·버섯·마늘·새우 넣기", step: { start: 0, end: 10 } });
  assert.equal(MAX_WORDS, 3);
  assert.deepEqual(s.names, ["베이컨·버섯·마늘 넣기", "베이컨·버섯·마늘 볶기", "베이컨·버섯·마늘 끓이기", "베이컨·버섯·마늘 썰기", "베이컨·버섯·마늘 섞기", "베이컨·버섯·마늘 담기"],
    "four words in the name, three in the chips: even 넣기 is a different name than the one it has");
  const two = suggestNames({ label: "양파·마늘 볶기", step: { start: 0, end: 10 } });
  assert.deepEqual(two.names.map((n) => n.split(" ")[0]), ["양파·마늘", "양파·마늘", "양파·마늘", "양파·마늘", "양파·마늘"]);
  assert.equal(new Set(two.names).size, two.names.length, "no name twice");
});

test("a name with no ingredient word gets the bare cooking words; a name that is itself one of them is left out", () => {
  assert.deepEqual(suggestNames({ label: "볶기·섞기", step: { start: 0, end: 10 } }).names, ["넣기", "볶기", "끓이기", "썰기", "섞기", "담기"]);
  assert.deepEqual(suggestNames({ label: "썰기", step: { start: 0, end: 10 } }).names, ["넣기", "볶기", "끓이기", "섞기", "담기"]);
  assert.deepEqual(suggestNames({ label: "그릇에 담기", step: { start: 0, end: 10 } }).names, ["넣기", "볶기", "끓이기", "썰기", "섞기", "담기"], "a tool or place is not an ingredient");
  assert.deepEqual(suggestNames({ label: "단계 3", step: { start: 0, end: 10 } }).names, ["넣기", "볶기", "끓이기", "썰기", "섞기", "담기"], "a default name");
});

test("a name with no ingredient word falls back to the ingredient words of the AI's name", () => {
  const first = [{ label: "김치·밥 볶기", start: 0, end: 40 }];
  const s = suggestNames({ label: "단계 1", step: { start: 0, end: 40 }, first });
  assert.equal(s.original, "김치·밥 볶기");
  assert.deepEqual(s.names, ["김치·밥 넣기", "김치·밥 끓이기", "김치·밥 섞기", "김치·밥 담기"], "볶기 is the AI's name, which is already offered; 썰기 is not for cooked rice");
});

test("a liquid, a sauce or a powder is not cut in slices: 썰기 is not offered for it", () => {
  for (const label of ["물 넣기", "소스 끓이기", "간장 넣기", "고춧가루 뿌리기", "참기름 두르기", "토마토소스 섞기", "소금 넣기", "밥 볶기", "육수 붓기"]) {
    const s = suggestNames({ label, step: { start: 0, end: 10 } });
    assert.ok(!s.names.some((n) => n.endsWith("썰기")), `${label}: ${s.names.join(" | ")}`);
    assert.ok(s.names.length >= 4, label);
  }
  // …but an ingredient that is cut keeps it, and so does a mix when everything in it can be cut
  assert.ok(suggestNames({ label: "양파 볶기", step: { start: 0, end: 10 } }).names.includes("양파 썰기"));
  assert.ok(suggestNames({ label: "치즈 넣기", step: { start: 0, end: 10 } }).names.includes("치즈 썰기"));
  assert.ok(!suggestNames({ label: "양파·소금 넣기", step: { start: 0, end: 10 } }).names.some((n) => n.endsWith("썰기")), "one word that is not cut spoils the phrase");
});

test("the AI's name is offered once: not again among the cooking words", () => {
  const first = [{ label: "양파 넣기", start: 0, end: 30 }];
  const s = suggestNames({ label: "양파 볶기", step: { start: 0, end: 30 }, first });
  assert.equal(s.original, "양파 넣기");
  assert.ok(!s.names.includes("양파 넣기"), "the AI's name is the first chip, not also a cooking word");
  assert.deepEqual(s.names, ["양파 끓이기", "양파 썰기", "양파 섞기", "양파 담기"]);
});

test("spaces are tidied before names are compared, and nothing is offered twice", () => {
  assert.equal(tidy("  양파   볶기 "), "양파 볶기");
  const first = [{ label: "양파  볶기", start: 0, end: 30 }];
  const s = suggestNames({ label: " 양파 볶기", step: { start: 0, end: 30 }, first });
  assert.equal(s.original, undefined, "the same name with other spaces is the same name");
  assert.ok(!s.names.includes("양파 볶기"));
});

test("a name longer than the app service takes (60 characters) is never offered", () => {
  assert.equal(MAX_NAME, 60);
  const long = ["가".repeat(30), "나".repeat(30)].join("·");          // two ingredient words of 30 characters each
  const s = suggestNames({ label: `${long} 볶기`, step: { start: 0, end: 10 } });
  assert.deepEqual(s.names, [], "every cooking word would make it longer than 60");
  const fits = suggestNames({ label: `${"가".repeat(25)} 볶기`, step: { start: 0, end: 10 } });
  assert.ok(fits.names.length > 0 && fits.names.every((n) => n.length <= MAX_NAME), "a long word that still fits is offered");
});

test("suggestions are a plain function of the name and the AI steps: no model, no server, no randomness", () => {
  const args = { label: "양파 볶기", step: { start: 0, end: 10 }, first: [{ label: "양파 썰기", start: 0, end: 10 }] };
  assert.deepEqual(suggestNames(args), suggestNames(args));
  const frozen = JSON.stringify(args);
  suggestNames(args);
  assert.equal(JSON.stringify(args), frozen, "the input is not changed");
  // the module imports nothing: it cannot call out
  const text = readFileSync(join(__dirname, "..", "src", "lib", "labelsuggest.ts"), "utf8");
  assert.ok(!/^import\s.*from\s+["'](?!\.\.?\/)/m.test(text), "no package import");
  assert.ok(!/\bfetch\b|XMLHttpRequest|\bcall\(|appsvc|Gemini|OpenAI|Anthropic/i.test(text.replace(/\/\/.*$/gm, "")), "no network or model call in the code");
});
