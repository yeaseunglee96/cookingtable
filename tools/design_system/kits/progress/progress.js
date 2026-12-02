/* progress — 진행·단계 표시 키트의 선택 스크립트 (S15P31E109-832). 인라인 스크립트 없이 <script src>로 읽는다.
   없어도 CSS만으로 그려진다. 이 파일은 다음만 한다.
   - PK.set(el, v): 값(0~1)을 --v와 aria-valuenow에 넣고, 안의 [data-pk-text]를 "47%"로 바꾼다.
   - PK.count(el, to): 숫자를 to까지 따라 올린다(움직임 줄이기 설정이면 바로 그 값).
   - 처음 읽을 때: .pk-segs 칸에 --i(순번)·--n(칸 수), [data-pk-count] 숫자 올리기, [data-pk-value] 값 넣기. */
(function () {
  "use strict";
  const reduce = () => window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (v) => Math.max(0, Math.min(1, Number(v) || 0));
  const fmt = (n, d) => Number(n).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: d });

  function set(el, v) {
    v = clamp(v);
    el.style.setProperty("--v", v);
    if (el.getAttribute("role") === "progressbar") {
      el.setAttribute("aria-valuemin", "0"); el.setAttribute("aria-valuemax", "100"); el.setAttribute("aria-valuenow", String(Math.round(v * 100)));
    }
    el.querySelectorAll("[data-pk-text]").forEach((t) => { t.textContent = `${Math.round(v * 100)}%`; });
    return v;
  }

  function count(el, to, ms) {
    to = Number(to); const d = (String(el.dataset.pkDigits || "") || (String(to).split(".")[1] || "").length) | 0;
    if (reduce() || !isFinite(to)) { el.textContent = fmt(to, d); return; }
    const from = Number(String(el.textContent).replace(/[^\d.-]/g, "")) || 0, t0 = performance.now(), dur = ms || 900;
    const step = (now) => {
      const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(from + (to - from) * e, d);
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function segs(root) {
    (root || document).querySelectorAll(".pk-segs").forEach((s) => {
      const cells = [...s.children]; s.style.setProperty("--n", cells.length);
      cells.forEach((c, i) => c.style.setProperty("--i", i));
    });
  }

  function init(root) {
    root = root || document;
    segs(root);
    root.querySelectorAll("[data-pk-value]").forEach((el) => set(el, el.dataset.pkValue));
    root.querySelectorAll("[data-pk-count]").forEach((el) => count(el, el.dataset.pkCount));
  }

  window.PK = { set, count, segs, init };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => init()); else init();
})();
