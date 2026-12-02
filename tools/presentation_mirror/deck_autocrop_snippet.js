  // OBS 칸 자동 자르기(2026-11-22): 받은 창(Discord 등)에서 검은 띠로 둘러싸인 가장 큰 영상 영역만 찾아 칸에 꽉 차게 보여 준다.
  // 1초마다 작은 캔버스로 프레임을 읽어 위치를 다시 잰다. 배너·입력줄·버튼 같은 UI가 영상 밖에 있으면 잘려 나간다
  const acCanvas = document.createElement('canvas'), acCtx = acCanvas.getContext('2d', { willReadFrequently: true });
  function acRun(flags) { let b = [0, 0], s = -1; flags.push(false); flags.forEach((f, i) => { if (f && s < 0) s = i; else if (!f && s >= 0) { if (i - s > b[1] - b[0]) b = [s, i]; s = -1; } }); return b; }
  function acDetect(v) {
    const vw = v.videoWidth, vh = v.videoHeight; if (!vw || !vh) return null;
    const W = 320, H = Math.round(W * vh / vw); acCanvas.width = W; acCanvas.height = H;
    acCtx.drawImage(v, 0, 0, W, H); const d = acCtx.getImageData(0, 0, W, H).data;
    const dark = (x, y) => { const i = (y * W + x) * 4; return d[i] + d[i + 1] + d[i + 2] < 36; };
    const rows = []; for (let y = 0; y < H; y++) { let n = 0; for (let x = 0; x < W; x++) n += dark(x, y); rows.push(n < W * 0.95); }
    const [y0, y1] = acRun(rows);
    const cols = []; for (let x = 0; x < W; x++) { let n = 0; for (let y = y0; y < y1; y++) n += dark(x, y); cols.push(n < (y1 - y0) * 0.95); }
    const [x0, x1] = acRun(cols);
    if ((x1 - x0) < W * 0.4 || (y1 - y0) < H * 0.4) return null;
    const k = vw / W, p = 2; return { x: x0 * k + p, y: y0 * k + p, w: (x1 - x0) * k - 2 * p, h: (y1 - y0) * k - 2 * p, vw, vh };
  }
  // 기본 확대: 잘라 낸 영상의 가운데를 기준으로 상하좌우를 같은 비율로 더 덜어 낸다. [ 키 축소, ] 키 확대(1.0~2.0배)
  let acZoom = 1.15;
  function acApply(v, c0) {
    v._acC = c0;
    const box = v.parentElement, bw = box.clientWidth, bh = box.clientHeight; if (!bw || !bh) return;
    const vw0 = v.videoWidth, vh0 = v.videoHeight;
    const base = c0 || (vw0 && vh0 ? { x: 0, y: 0, w: vw0, h: vh0, vw: vw0, vh: vh0 } : null);
    if (!base) { v.style.cssText = ''; return; }
    const w = base.w / acZoom, h = base.h / acZoom;
    const c = { x: base.x + (base.w - w) / 2, y: base.y + (base.h - h) / 2, w, h, vw: base.vw, vh: base.vh };
    const s = Math.min(bw / c.w, bh / c.h);
    v.style.cssText = `inset:auto;object-fit:fill;width:${c.vw * s}px;height:${c.vh * s}px;left:${(bw - c.w * s) / 2 - c.x * s}px;top:${(bh - c.h * s) / 2 - c.y * s}px`;
  }
  setInterval(() => {
    deck.querySelectorAll('video.mirror[data-slot="obs"]').forEach(v => {
      if (!v.srcObject || v.readyState < 2 || !v.offsetParent) return;
      try { const c = acDetect(v); const key = c && [c.x, c.y, c.w, c.h].map(Math.round).join(',');
        if (key !== v._acPrev) { v._acPrev = key; return; } // 두 번 연속 같을 때만 적용(깜빡임 방지)
        if (key !== v._acKey) { v._acKey = key; acApply(v, c); }
      } catch (e) {}
    });
  }, 1000);
  addEventListener('keydown', e => {
    if (e.key !== '[' && e.key !== ']') return;
    acZoom = Math.min(2, Math.max(1, Math.round((acZoom + (e.key === ']' ? 0.05 : -0.05)) * 100) / 100));
    deck.querySelectorAll('video.mirror[data-slot="obs"]').forEach(v => { if (v.srcObject) acApply(v, v._acC); });
  });
