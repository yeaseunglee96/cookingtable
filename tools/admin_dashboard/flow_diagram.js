/* 단계와 연결을 정의한 자료(spec)를 SVG 문자열로 그리는 재사용 도구. 내용은 모르고 모양만 안다.
   팀 SVG 규약(data-step · data-label · flow-line)을 지켜서 figure.fig 안에 넣으면 단계 재생이 그대로 된다.

   spec = { id, title, desc, states: {키: 표시 글자}, steps: [{ title, who, state, human?, flag? }], loopBack?: 글자 }
   FlowDiagram.svg(spec, columns): columns는 한 줄의 칸 수. 좁은 화면은 1로 그려 글자가 줄어들지 않게 한다. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const W = 280, H = 132, GAP_X = 40, GAP_Y = 44, PAD = 8;

  function svg(spec, columns) {
    const cols = Math.max(1, columns || 3);
    const rows = Math.ceil(spec.steps.length / cols);
    // 다음 줄은 방향을 뒤집어 화살표가 끊기지 않게 잇는다
    const place = (i) => {
      const r = Math.floor(i / cols), c = i % cols;
      return { x: PAD + (r % 2 ? cols - 1 - c : c) * (W + GAP_X), y: PAD + r * (H + GAP_Y) };
    };
    const width = PAD * 2 + cols * W + (cols - 1) * GAP_X;
    const bottom = PAD + rows * H + (rows - 1) * GAP_Y;
    const height = bottom + (spec.loopBack ? 48 : PAD);
    let out = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="${esc(spec.id)}-t ${esc(spec.id)}-d">
      <title id="${esc(spec.id)}-t">${esc(spec.title)}</title><desc id="${esc(spec.id)}-d">${esc(spec.desc)}</desc>
      <defs><marker id="${esc(spec.id)}-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="fd-head"/></marker></defs>`;
    spec.steps.forEach((s, i) => {
      const { x, y } = place(i);
      const n = i + 1;
      out += `<g data-step="${n}" data-label="${esc(s.title)}">
        <rect class="d-box fd-box fd-${esc(s.state)}" x="${x}" y="${y}" width="${W}" height="${H}" rx="12"/>
        <text class="fd-num" x="${x + 16}" y="${y + 28}" font-size="14">${n}</text>
        <text class="fd-title" x="${x + 38}" y="${y + 28}" font-size="17">${esc(s.title)}</text>
        <text class="d-mute" x="${x + 16}" y="${y + 54}" font-size="14">${esc(s.who)}</text>
        ${s.human ? `<text class="fd-human" x="${x + 16}" y="${y + 78}" font-size="14">${esc(s.human)}</text>` : ""}
        ${s.flag ? `<text class="fd-flag" x="${x + 16}" y="${y + 78}" font-size="14">${esc(s.flag)}</text>` : ""}
        <text class="fd-state" x="${x + 16}" y="${y + H - 16}" font-size="14">${esc(spec.states[s.state])}</text></g>`;
      if (i < spec.steps.length - 1) {
        const to = place(i + 1), same = to.y === y;
        const d = same
          ? (to.x > x ? `M${x + W + 4} ${y + H / 2}H${to.x - 6}` : `M${x - 4} ${y + H / 2}H${to.x + W + 6}`)
          : `M${x + W / 2} ${y + H + 4}V${to.y - 6}`;
        out += `<path class="d-line flow-line" data-step="${n + 1}" data-label="${esc(spec.steps[i + 1].title)}" d="${d}" marker-end="url(#${esc(spec.id)}-arrow)"/>`;
      }
    });
    if (spec.loopBack) {
      out += `<text class="d-mute" x="${PAD + 16}" y="${bottom + 32}" font-size="14">${esc(spec.loopBack)}</text>`;
    }
    return out + "</svg>";
  }

  window.FlowDiagram = { svg };
})();
