// QA 시험 (S15P31E109-537): 게시물(블로그·카페·SNS 글) 생성을 여러 기록 모양에 돌려 본다.
// 평소 `npm test` 목록에는 넣지 않았다. 돌릴 때: npx tsx --test tests/qa_generation.test.ts
// 글은 앱 안의 함수(domain.ts blog/sns/cafe, postdeco.ts)가 만든다. 서버도 모델도 부르지 않는다.
// S15P31E109-978: 블로그 HTML 은 숏폼 스타일과 따로 고르는 블로그 스타일 10가지(blogdesign.ts)로 그린다. 글 말투 8가지 × 블로그 스타일 10가지를 모두 돌린다.
// 시험 하나 = QA 항목 하나. 실패한 시험이 곧 재현 방법이다.
import assert from "node:assert/strict";
import { test } from "node:test";
import { blog, cafe, sns } from "../src/lib/domain";
import { BLOG_DESIGNS } from "../src/lib/blogdesign";
import { blogDecoHtml, cafeDecoHtml } from "../src/lib/postdeco";
import { TONES } from "../src/lib/style";
import type { Rec, Step } from "../src/lib/types";

const tones = TONES.map(([t]) => t);
const designs = BLOG_DESIGNS.map(([d]) => d);
const steps = (n: number, each = 40): Step[] => Array.from({ length: n }, (_, i) => ({ label: `단계 ${i + 1} 볶기`, start: i * each, end: (i + 1) * each }));
const rec = (over: Partial<Rec> = {}): Rec => ({
  id: "qa1", dish: "김치볶음밥", date: "2026-11-10", duration: 160, train: false, mark: true, mime: "video/mp4", steps: steps(4), ...over,
} as Rec);

// every kind of post in every style for one record; returns all the texts so a case can look at them
function all(r: Rec) {
  const out: string[] = [];
  for (const tone of tones) {
    const b = blog(r, tone), c = cafe(r, tone), s = sns(r, tone);
    const bhs = designs.map((d) => blogDecoHtml(b.doc, d, () => true)), ch = cafeDecoHtml(c.blocks, tone, () => true);
    for (const t of [b.text, c.text, c.title, s.text, ...bhs, ch]) {
      assert.equal(typeof t, "string");
      assert.ok(t.length > 0, `${tone}: 빈 글`);
      assert.ok(!/undefined|NaN|\[object Object\]|null/.test(t), `${tone}: 글에 undefined·NaN·null 이 섞임: ${t.match(/.{0,20}(undefined|NaN|\[object Object\]|null).{0,20}/)?.[0]}`);
    }
    assert.ok(!/style=/.test(ch) && !/"/.test(ch), `${tone}: 카페 글에 style 속성이나 곧은 큰따옴표(카페 API 가 거절)`);
    out.push(b.text, c.text, s.text, ...bhs, ch);
  }
  return out;
}

test("G01 정상: 4단계 기록으로 8개 글 스타일의 블로그·카페·SNS 글(블로그는 블로그 스타일 10가지로 모두)", () => { all(rec()); });

test("G02 단계 1개짜리 기록", () => { all(rec({ steps: steps(1), duration: 40 })); });

test("G03 단계 2개짜리 기록", () => { all(rec({ steps: steps(2), duration: 80 })); });

test("G04 단계 10개(숏폼 최대)", () => { all(rec({ steps: steps(10), duration: 400 })); });

test("G05 단계 30개(직접 나눈 긴 기록)", () => { all(rec({ steps: steps(30), duration: 1200 })); });

test("G06 단계가 0개인 기록(분석 실패 직후 등)에서도 예외 없이 글 함수가 끝난다(공유 화면이 안내를 띄울 수 있게)", () => {
  all(rec({ steps: [], duration: 160 }));
});

test("G07 아주 짧은 영상(5초, 단계 1개)", () => { all(rec({ steps: [{ label: "달걀 굽기", start: 0, end: 5 }], duration: 5 })); });

test("G08 길이가 0초로 저장된 기록", () => { all(rec({ duration: 0, steps: [{ label: "볶기", start: 0, end: 0 }] })); });

test("G09 아주 긴 영상(3시간, 단계 8개)", () => { all(rec({ steps: steps(8, 1350), duration: 10800 })); });

test("G10 단계 이름에 HTML·특수문자: 블로그 HTML 에 태그가 그대로 들어가면 안 된다", () => {
  const r = rec({ dish: "김치<b>볶음</b>밥", steps: [{ label: "<script>alert(1)</script> 볶기", start: 0, end: 60 }, { label: "간장 & \"설탕\" 넣기 <img src=x onerror=1>", start: 60, end: 160 }] });
  for (const tone of tones) {
    const bhs = designs.map((d) => [d, blogDecoHtml(blog(r, tone).doc, d, () => true)] as const), ch = cafeDecoHtml(cafe(r, tone).blocks, tone, () => true);
    for (const [name, h] of [...bhs, [tone, ch] as const]) {
      assert.ok(!/<script/i.test(h), `${tone}/${name}: <script> 가 그대로 들어감`);
      assert.ok(!/<img src=x/i.test(h), `${tone}/${name}: 사용자가 쓴 <img> 가 그대로 들어감`);
      assert.ok(!/<b>볶음/.test(h), `${tone}/${name}: 요리 이름의 태그가 그대로 들어감`);
    }
  }
  all(r);
});

test("G11 단계 이름이 빈칸", () => { all(rec({ steps: [{ label: "", start: 0, end: 60 }, { label: "   ", start: 60, end: 160 }] })); });

test("G12 단계 이름이 아주 김(300자)과 이모지", () => { all(rec({ steps: [{ label: "아주 ".repeat(100) + "🍳🔥", start: 0, end: 60 }, { label: "담기 👍", start: 60, end: 160 }] })); });

test("G13 요리 이름이 빈칸", () => { all(rec({ dish: "" })); });

test("G14 재료·한 줄 소개·팁·인분·난이도를 모두 채운 기록", () => {
  all(rec({ info: { ingr: "밥 1공기, 김치 100g\n대파 1/2대，참기름 1큰술", serv: "2", level: "보통", note: "냉장고 털이로 딱이에요", tip: "김치는 꼭 볶다가 밥을 넣으세요." } }));
});

test("G15 정보 칸이 전부 빈 문자열인 기록", () => { all(rec({ info: { ingr: "", serv: "", level: "", note: "", tip: "" } })); });

test("G16 단계 시각이 뒤집힌 기록(끝이 시작보다 앞)", () => { all(rec({ steps: [{ label: "볶기", start: 60, end: 10 }, { label: "담기", start: 10, end: 160 }] })); });

test("G17 사진이 하나도 없을 때의 블로그·카페 HTML(<img> 자리가 없어야 함)", () => {
  const r = rec();
  for (const tone of tones) {
    for (const d of designs) assert.ok(!/<img/.test(blogDecoHtml(blog(r, tone).doc, d, () => false)), `${tone}/${d}`);
    assert.ok(!/<img/.test(cafeDecoHtml(cafe(r, tone).blocks, tone, () => false)));
  }
});

test("G18 같은 기록으로 100번 연속 만들기: 결과가 매번 같아야 한다", () => {
  const r = rec();
  const first = JSON.stringify(all(r));
  for (let i = 0; i < 100; i++) assert.equal(JSON.stringify(all(r)), first);
});

test("G19 모르는 스타일 이름이 넘어오면(옛 저장값 등) 오류 없이 기본 스타일로(블로그 스타일 이름도 같다)", () => {
  const r = rec();
  const bad = "nonsense" as never;
  assert.equal(blogDecoHtml(blog(r).doc, bad, () => true), blogDecoHtml(blog(r).doc, "photocard", () => true));
  cafeDecoHtml(cafe(r).blocks, bad, () => true);
  blog(r, bad); cafe(r, bad); sns(r, bad);
});
