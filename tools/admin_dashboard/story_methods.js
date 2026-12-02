/* 방법론 글(story.js)에 끼워 넣는 「방법별 결과」 절(2026-11-10, S15P31E109-535).
   예전 「방법 평가」 화면(#/methods)이 카드로 보여 주던 내용을 방법론 글과 같은 읽기 형식으로 풀어 쓴다.
   값은 method_cards.js(window.METHOD_CARDS) 그대로다. 여기서 숫자를 새로 만들거나 고치지 않는다.
   방법마다 영상·정답·점수가 달라 방법끼리 순위를 만들지 않는다. 그림은 한 방법 안의 같은 조건끼리만 견준다. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // 절 순서와 머리말. group은 method_cards.js의 groups 번호다(0 = 단계 끝 판단, 1 = 경계 찾기).
  const SECTIONS = [
    { group: 1, title: "방법별 결과: 단계 경계 찾기",
      intro: "영상 전체에서 동작이 바뀌는 시각을 찾는 방법들입니다. 앞에서 설명한 S1(후보 시각 고르기)과, 그 위에 AI 모델의 판독을 더한 방법이 여기에 듭니다." },
    { group: 0, title: "방법별 결과: 단계가 끝났는지 판단하기",
      intro: "경계 찾기와는 다른 질문입니다. 요리하는 사람을 지켜보다가 「이 단계를 다 했으니 다음 단계로 넘어가도 된다」를 그 자리에서 정하는 방법들입니다. 너무 일찍 넘기면 끝나기 전에 넘어가고, 너무 늦추면 끝난 뒤에 기다리게 됩니다." },
  ];

  const num = (ch, v) => `${ch.signed && v > 0 ? "+" : ""}${ch.digits != null ? v.toFixed(ch.digits) : v}`.replace("-", "−") + (ch.unit || "");
  const tick = (ch, v) => `${String(v).replace("-", "−")}${ch.unit || ""}`;

  // 점 하나가 값, 가로 막대가 95% 구간, 세로 점선이 기준선이다. 모양은 method_cards.css의 mc-* 를 쓴다.
  function chart(ch) {
    const pos = (v) => `${((Math.min(ch.max, Math.max(ch.min, v)) - ch.min) / (ch.max - ch.min)) * 100}%`;
    const refs = (ch.refs || []).map((r, i) => `<span class="mc-ref${i ? " alt" : ""}" style="left:${pos(r.at)}"></span>`).join("");
    const hasCi = ch.rows.some((r) => r.lo != null);
    const said = ch.rows.map((r) => `${r.label} ${r.v != null ? num(ch, r.v) : "측정 없음"}`).join(", ");
    return `<div class="mc-chart" role="group" aria-label="${esc(ch.title)}: ${esc(said)}"><p class="sm-chart-title">${esc(ch.title)}</p>
      ${ch.rows.map((r) => `<div class="mc-row"><span class="mc-label">${esc(r.label)}${r.note ? `<small>${esc(r.note)}</small>` : ""}</span>
        <span class="mc-track">${refs}${r.lo != null ? `<span class="mc-ci" style="left:${pos(r.lo)};width:calc(${pos(r.hi)} - ${pos(r.lo)})"></span>` : ""}${r.v != null ? `<span class="mc-dot" style="left:${pos(r.v)}"></span>` : ""}</span>
        <span class="mc-val">${r.v != null ? esc(num(ch, r.v)) : "측정 없음"}${r.lo != null ? `<small>95% ${esc(num(ch, r.lo))} ~ ${esc(num(ch, r.hi))}</small>` : r.ciMissing && r.v != null ? "<small>구간 측정 없음</small>" : ""}</span></div>`).join("")}
      <div class="mc-axis"><span></span><span class="mc-ticks">${ch.ticks.map((t) => `<span style="left:${pos(t)}">${esc(tick(ch, t))}</span>`).join("")}</span><span></span></div>
      ${(ch.refs || []).length || hasCi ? `<ul class="mc-legend">${(ch.refs || []).map((r, i) => `<li><i class="${i ? "alt" : ""}"></i>${esc(r.label)}</li>`).join("")}${hasCi ? '<li><i class="ci"></i>95% 구간</li>' : ""}</ul>` : ""}</div>`;
  }

  function method(c) {
    return `<h3>${esc(c.name)}</h3>
<p class="sm-verdict"><strong>${esc(c.headline)}.</strong> ${esc(c.headsub)}</p>
<h4>무엇을 하나</h4>
<p>${esc(c.plain)}</p>
<h4>무엇으로 어떻게 쟀나</h4>
<div class="table-wrap"><table><tbody>
<tr><th scope="row">영상</th><td>${esc(c.data.target)}</td></tr>
<tr><th scope="row">개수</th><td>${esc(c.data.count)}</td></tr>
<tr><th scope="row">정답을 만든 쪽</th><td>${esc(c.data.truth)}</td></tr>
<tr><th scope="row">판정 기준</th><td>${esc(c.criteria)}</td></tr>
</tbody></table></div>
<h4>점수 읽는 법</h4>
<ul>${c.score.map((x) => `<li><strong>${esc(x.name)}</strong>: ${esc(x.meaning)} 범위는 ${esc(x.range)}. 우연 수준은 ${esc(x.chance)}${/[.다]$/.test(x.chance) ? "" : "."}</li>`).join("")}</ul>
<h4>결과</h4>
<div class="sm-charts">${c.charts.map(chart).join("")}</div>
${c.ciNote ? `<p class="sm-small">${esc(c.ciNote)}</p>` : ""}
<h4>장점</h4>
<ul>${c.pros.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
<h4>한계</h4>
<ul>${c.cons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
<p class="sm-small">근거 파일: ${c.sources.map((x) => `${esc(x.ref)} · <code>${esc(x.path)}</code>`).join(" / ")}</p>`;
  }

  function html() {
    const M = window.METHOD_CARDS;
    if (!M) return "";
    return SECTIONS.map((s, n) => {
      const cards = M.cards.filter((c) => c.group === s.group);
      return `<h2>${esc(s.title)}</h2>
<p>${esc(s.intro)}</p>
${n === 0 ? `<p>아래 방법은 모두 같은 순서로 적었습니다. 무엇을 하는 방법인지, 어떤 영상과 누가 만든 정답으로 쟀는지, 점수를 어떻게 읽는지, 결과가 어땠는지, 장점과 한계가 무엇인지입니다. 방법마다 쓴 영상과 정답, 점수 종류가 달라 <strong>방법끼리 순위는 매기지 않습니다</strong>. 견주는 것은 한 그림 안의 같은 조건끼리만입니다. 수치는 2026-11-09에 각 근거 파일에서 옮긴 값입니다.</p>
<p>그림 읽는 법: 둥근 점이 잰 값, 점을 지나는 가로 막대가 95% 구간(같은 시험을 다시 해도 값이 들어올 것으로 보는 범위), 세로 점선이 기준선입니다. 구간을 재지 않은 값에는 「구간 측정 없음」이라고 적었습니다.</p>` : ""}
<p>이 절의 방법 ${cards.length}개: ${cards.map((c) => esc(c.name)).join(", ")}.</p>
${cards.map(method).join("\n")}`;
    }).join("\n");
  }

  window.StoryMethods = { html, count: () => (window.METHOD_CARDS ? window.METHOD_CARDS.cards.length : 0) };
})();
