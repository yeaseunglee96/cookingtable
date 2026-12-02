// Parser checks: node tools/reports/md_report/test.js
"use strict";
const assert = require("assert");
const { parse, inline, plain } = require("./parse");

const md = `# 제목

| 항목 | 내용 |
|---|---|
| 정답 성격 | B 개인 사람 검수 |

<!-- 양식 안내는 출력에 나오지 않는다 -->

## 요약

**쉽게 말하면:** 한 문장. \`code\` 와 [링크](https://example.com).

- 첫째
    - 하위 항목
- 둘째
  이어지는 줄

1. 하나
2. 둘

**표 1.** 결과

| 방법 | 프레임 | 재현율 |
|---|---:|---:|
| a \\| b | 23.08 | 98.8% |

![그림](figures/x.svg)

**그림 1.** 설명

\`\`\`sh
python run.py
\`\`\`
`;

const b = parse(md);
const types = b.map((x) => x.type);
assert.deepStrictEqual(types, ["title", "table", "h2", "p", "list", "list", "caption", "table", "image", "caption", "code"]);
assert.strictEqual(b[1].meta, true, "first 항목|내용 table after the title is the metadata block");
assert.strictEqual(b[7].meta, false);
assert.deepStrictEqual(b[4].items.map((i) => i.level), [0, 1, 0]);
assert.strictEqual(b[4].items[2].text, "둘째 이어지는 줄");
assert.strictEqual(b[5].ordered, true);
assert.deepStrictEqual(b[7].rows[0], ["a | b", "23.08", "98.8%"]);
assert.deepStrictEqual(b[7].align, ["left", "right", "right"]);
assert.ok(!md.includes("양식 안내") || !JSON.stringify(b).includes("양식 안내"), "HTML comments are dropped");
const t = inline("**굵게 `c`** 와 [l](u)");
assert.deepStrictEqual(t.map((x) => [x.kind, !!x.bold]), [["text", true], ["code", true], ["text", false], ["link", false]]);
assert.strictEqual(plain("**a** `b` [c](d)"), "a b c");
console.log("md_report parse: ok");

// content-rule checker
const { check } = require("./check");
const doc = (header, sections, extra = "") => `# 질문\n\n| 항목 | 내용 |\n|---|---|\n${header.map((h) => `| ${h} | 값 |`).join("\n")}\n\n` +
  sections.map((s) => `## ${s}\n\n${s === "요약" ? "**쉽게 말하면:** 한 줄." : "본문."}\n`).join("\n") + extra;
const V2H = ["작성 · 상태", "Jira", "질문", "대상", "정답 성격", "정답 밀도", "평가 층", "매칭 · 허용 오차", "예산", "기준선 · 상한", "개발 · 평가 분할", "모델 · 비용", "코드 · 자료"];
const SEC = ["요약", "1. 질문과 범위", "2. 정답 자료", "3. 방법과 비교 대상", "4. 측정 방법", "5. 결과", "6. 무엇을 놓쳤나 (사례)", "7. 다음 단계에 주는 것 (제안)", "8. 한계", "9. 재현", "10. 정정 이력"];
const errs = (p) => p.filter((x) => x.level === "error").map((x) => x.msg);
assert.deepStrictEqual(errs(check(doc(V2H, SEC), "v2")), [], "complete v2 document passes");
assert.ok(errs(check(doc(V2H.filter((h) => h !== "예산"), SEC), "v2")).some((m) => m.includes("예산")), "missing header row is an error");
assert.ok(errs(check(doc(V2H, SEC.filter((s) => s !== "8. 한계")), "v2")).some((m) => m.includes("한계")), "missing section is an error");
assert.ok(check(doc(V2H, SEC, "\n[이름] 남음\n"), "v2").some((x) => x.level === "warn" && x.msg.includes("[이름]")), "leftover placeholder warns");
assert.ok(!check(doc(V2H, SEC, "\n[링크](u) 와 [ ] 할 일\n"), "v2").some((x) => x.level === "warn"), "links and task boxes are not placeholders");
const V21H = V2H.filter((h) => h !== "정답 밀도" && h !== "모델 · 비용").concat("판독 주체");
const cause = "\n## 6. 무엇을 놓쳤나\n\n| 영상 | 원인 분류 |\n|---|---|\n| a | 구간화 |\n| b | 엉뚱한 말 |\n";
const p21 = check(doc(V21H, SEC.filter((s) => !s.startsWith("6.")), cause), "v2.1");
assert.deepStrictEqual(errs(p21).length, 1, "only the unknown cause word is an error");
assert.ok(errs(p21)[0].includes("엉뚱한 말"));
console.log("md_report check: ok");
