// SNS 카드 한 장을 휴대폰 화면의 View 로 그린다 (S15P31E109-747). 웹은 같은 카드를 캔버스에 그린다(snscards.web.ts).
// 어떤 카드에 어떤 글이 들어가는지는 cardskin.ts 의 명세가, 스타일마다 어떻게 그리는지는 같은 파일의 skin 이 정한다.
// 모든 좌표는 1080×1350 카드 기준 px 이고 u() 가 화면 크기(300 폭)로 줄인다. 저장할 때는 view-shot 이 1080×1350 으로 다시 키워 담는다.
// 글꼴은 앱에 실린 Pretendard 만 쓴다(리틱체는 서버에서만 쓰는 글꼴이다). 글자 테두리는 번짐 그림자로, 그라데이션은 얇은 띠 여러 장으로 흉내 낸다.
import { Image, Text, View, type TextStyle, type ViewStyle } from "react-native";
import { emOf, fitText, shadeAt, type CardSkin, type CardSpec, type CoverCard, type IngrCard, type StepCard, type SumCard } from "../lib/cardskin";
import { FONT } from "../lib/theme";

export const CW = 300;
const W = 1080, H = 1350, K = CW / W;
const u = (n: number) => n * K;
const PLACE = ["#f2c79a", "#b9d48f", "#e8875f", "#f3d58b", "#b8855a", "#d4875f"];

type TP = { t: string; x: number; y: number; size: number; weight?: number; color: string; align?: "left" | "center" | "right"; w?: number; lh?: number; lines?: number; stroke?: string; glow?: string; shadow?: boolean; spacing?: number };
// y is the baseline of the first line, like the canvas version
function Txt({ t, x, y, size, weight = 800, color, align = "left", w = 920, lh, lines = 1, stroke, glow, shadow, spacing }: TP) {
  const L = lh ?? size * 1.25, left = align === "left" ? x : align === "center" ? x - w / 2 : x - w;
  const halo: TextStyle = glow ? { textShadowColor: glow, textShadowRadius: u(size * 0.45), textShadowOffset: { width: 0, height: 0 } }
    : stroke ? { textShadowColor: stroke, textShadowRadius: u(Math.max(5, size * 0.16)), textShadowOffset: { width: 0, height: 0 } }
    : shadow ? { textShadowColor: "rgba(0,0,0,.55)", textShadowRadius: u(12), textShadowOffset: { width: 0, height: u(2) } } : {};
  const st: TextStyle = { position: "absolute", left: u(left), top: u(y - (L / 2 + size * 0.3)), width: u(w), fontSize: u(size), lineHeight: u(L), color, textAlign: align, fontFamily: weight >= 600 ? FONT.bold : FONT.regular, includeFontPadding: false, ...(spacing ? { letterSpacing: u(spacing) } : null), ...halo };
  return <Text numberOfLines={lines} style={st}>{t}</Text>;
}

type BP = { x: number; y: number; w: number; h: number; bg?: string; r?: number; border?: string; bw?: number; rot?: number; lift?: boolean; children?: React.ReactNode };
function Box({ x, y, w, h, bg, r = 0, border, bw = 0, rot, lift, children }: BP) {
  const st: ViewStyle = {
    position: "absolute", left: u(x), top: u(y), width: u(w), height: u(h), backgroundColor: bg, borderRadius: u(r), borderColor: border, borderWidth: u(bw),
    ...(rot ? { transform: [{ rotate: `${rot}deg` }] } : null),
    ...(lift ? { shadowColor: "#000", shadowOpacity: 0.28, shadowRadius: u(30), shadowOffset: { width: 0, height: u(16) }, elevation: 8 } : null),
  };
  return <View style={st}>{children}</View>;
}

// S15P31E109-916: this stays react-native's Image while the rest of the app draws with expo-image. These cards are captured to JPEG files
// (SnsCards: captureRef), and the capture has only ever been checked with react-native's Image; expo-image draws into its own native view
// (and fades and loads on its own schedule), so a capture could take the card before its photo is in it. The cards are drawn once, not scrolled.
function Pic({ uri, x, y, w, h, i = 0, r = 0 }: { uri?: string | null; x: number; y: number; w: number; h: number; i?: number; r?: number }) {
  return (
    <View style={{ position: "absolute", left: u(x), top: u(y), width: u(w), height: u(h), borderRadius: u(r), overflow: "hidden", backgroundColor: PLACE[i % 6] }}>
      {uri ? <Image source={{ uri }} style={{ width: u(w), height: u(h) }} resizeMode="cover" /> : null}
    </View>
  );
}

// a soft shade without a gradient library: N see-through layers that each reach to the edge, so the shade deepens in small steps and no seam shows
// between slices (layers that only cover their own slice left light and dark lines across the picture). The depth follows the same eased curve
// as the web canvas (shadeAt): soft at the top, deepest where the title sits. Layer i adds just what is missing to reach the wanted depth at its slice.
const LAYERS = 24;
function FadeDown({ y0, alpha }: { y0: number; alpha: number }) {
  if (alpha <= 0) return null;
  let before = 0;
  return <>{Array.from({ length: LAYERS }, (_, i) => {
    const want = shadeAt((i + 0.5) / LAYERS, alpha), a = Math.max(0, 1 - (1 - want) / (1 - before));
    before = want;
    const top = y0 + ((H - y0) * i) / LAYERS;
    return <View key={i} style={{ position: "absolute", left: 0, width: CW, top: u(top), height: u(H - top), backgroundColor: `rgba(0,0,0,${a.toFixed(4)})` }} />;
  })}</>;
}
function FadeUp({ y1, alpha }: { y1: number; alpha: number }) {
  const a = (1 - Math.pow(1 - alpha, 1 / LAYERS)).toFixed(4);
  return <>{Array.from({ length: LAYERS }, (_, i) => <View key={i} style={{ position: "absolute", left: 0, width: CW, top: 0, height: u((y1 * (LAYERS - i)) / LAYERS), backgroundColor: `rgba(0,0,0,${a})` }} />)}</>;
}

function Pill({ t, bg, fg, size = 30 }: { t: string; bg: string; fg: string; size?: number }) {
  const h = u(size * 1.9);
  return <Text style={{ backgroundColor: bg, color: fg, fontFamily: FONT.bold, fontSize: u(size), height: h, lineHeight: h, paddingHorizontal: u(size * 0.7), borderRadius: h / 2, overflow: "hidden", textAlignVertical: "center", includeFontPadding: false }}>{t}</Text>;
}
function PillRow({ cv, c, y, left }: { cv: CardSkin["cover"]; c: CoverCard; y: number; left: boolean }) {
  return (
    <View style={{ position: "absolute", top: u(y), left: left ? u(88) : 0, right: left ? 0 : 0, flexDirection: "row", gap: u(12), justifyContent: left ? "flex-start" : "center" }}>
      {c.pills.map((p, i) => <Pill key={i} t={p.text} bg={p.hot ? cv.pill[0] : "rgba(255,255,255,.92)"} fg={p.hot ? cv.pill[1] : "#1d1814"} />)}
    </View>
  );
}

// ---------- 1. cover ----------
function Cover({ c, sk, photo }: { c: CoverCard; sk: CardSkin; photo?: string | null }) {
  const cv = sk.cover, P = sk.pal;
  if (cv.kind === "paper") {
    // 폴라로이드: cream table, a white print turned a little, the square photo and the caption written under it
    const ttl = fitText(c.title, 800, 76, 40, 1);
    return (
      <>
        <Box x={0} y={0} w={W} h={H} bg={P.bg} />
        <Box x={90} y={95} w={900} h={1130} bg="#FFFFFF" r={8} rot={-1.4} lift>
          <Pic uri={photo} x={40} y={40} w={820} h={820} i={5} />
          {c.kicker ? <Txt t={c.kicker} x={450} y={925} size={28} color={P.accent} align="center" w={820} spacing={5} /> : null}
          <Txt t={ttl.lines[0]} x={450} y={1003} size={ttl.size} color={cv.title} align="center" w={820} />
          <Txt t={c.pills.map((p) => p.text).join(" · ")} x={450} y={1059} size={30} weight={600} color={P.muted} align="center" w={820} />
          {c.note ? <Txt t={c.note} x={450} y={1105} size={30} weight={500} color={P.body} align="center" w={820} /> : null}
        </Box>
        <Txt t={c.cta} x={W / 2} y={1300} size={40} color={P.accent} align="center" spacing={2} />
      </>
    );
  }
  const left = cv.align === "left", x = left ? 88 : W / 2, al = left ? "left" : "center", ruled = cv.frame === "rules";
  const t = fitText(c.title, W - 176 - (cv.sticker ? 90 : 0), ruled ? 120 : 108, 56, 2);
  const lh = Math.round(t.size * 1.14), lastBase = ruled ? (c.note ? 1096 : 1158) : cv.sticker ? (c.note ? 1108 : 1160) : c.note ? 1148 : 1196;
  const firstBase = lastBase - (t.lines.length - 1) * lh, top = firstBase - t.size * 0.84, bottom = lastBase + t.size * 0.28;
  let yb = top - (ruled ? 62 : 34);
  const kickerY = yb;
  if (c.kicker) yb -= 34 + 28;
  const cy = (top + bottom) / 2, bh = t.lines.length * lh + 56;
  return (
    <>
      <Pic uri={photo} x={0} y={0} w={W} h={H} i={5} />
      {cv.shade ? <Box x={0} y={0} w={W} h={H} bg={`rgba(0,0,0,${cv.shade})`} /> : null}
      <FadeDown y0={480} alpha={cv.fade} />
      {cv.frame === "line" ? <Box x={44} y={44} w={W - 88} h={H - 88} border="rgba(255,255,255,.92)" bw={5} /> : null}
      {ruled ? <><Box x={60} y={top - 34} w={W - 120} h={6} bg={cv.pill[0]} /><Box x={60} y={bottom + 28} w={W - 120} h={6} bg={cv.pill[0]} /></> : null}
      {c.kicker ? <Txt t={c.kicker} x={x} y={kickerY} size={34} color={cv.pill[0]} align={al} w={W - 176} spacing={4} shadow /> : null}
      <PillRow cv={cv} c={c} y={yb - 57} left={left} />
      {cv.sticker ? (
        // 스티커 라벨: a yellow sticker, turned a little, under the title
        <View style={{ position: "absolute", left: 0, top: u(cy - bh / 2), width: CW, height: u(bh), alignItems: "center", justifyContent: "center", transform: [{ rotate: "-2.9deg" }] }}>
          <View style={{ backgroundColor: "#FFE14D", borderColor: "#111111", borderWidth: u(9), borderRadius: u(40), paddingHorizontal: u(48), justifyContent: "center", height: u(bh), shadowColor: "#000", shadowOpacity: 0.3, shadowRadius: u(18), shadowOffset: { width: 0, height: u(8) }, elevation: 6 }}>
            <Text style={{ color: cv.title, fontFamily: FONT.bold, fontSize: u(t.size), lineHeight: u(lh), textAlign: "center", includeFontPadding: false }}>{t.lines.join("\n")}</Text>
          </View>
        </View>
      ) : <Txt t={t.lines.join("\n")} x={x} y={firstBase} size={t.size} color={cv.title} align={al} w={W - 176} lh={lh} lines={2} stroke={cv.stroke} glow={cv.glow} shadow={!cv.stroke && !cv.glow} />}
      {c.note ? <Txt t={c.note} x={x} y={ruled ? bottom + 88 : 1218} size={36} weight={500} color="rgba(255,255,255,.92)" align={al} w={W - 176} shadow /> : null}
      <Txt t={c.cta} x={x} y={1282} size={34} weight={700} color="#FFFFFF" align={al} w={W - 176} spacing={ruled ? 6 : 0} shadow />
    </>
  );
}

// ---------- 2. ingredients ----------
function Ingr({ c, sk, photo }: { c: IngrCard; sk: CardSkin; photo?: string | null }) {
  const P = sk.pal, ig = sk.ingr, yk = ig.rules ? 190 : 140, hs = fitText(c.head, W - 128, 76, 44, 1), yh = c.kicker ? yk + 92 : yk + 74;
  const list = c.items, gap = list.length <= 6 ? 92 : 64, size = list.length <= 6 ? 52 : 42, y0 = ig.rules ? yh + 130 : 350, tx = ig.bullet === "num" ? 134 : 112;
  return (
    <>
      <Box x={0} y={0} w={W} h={H} bg={P.bg} />
      {ig.rules ? <Box x={64} y={96} w={W - 128} h={6} bg={P.accent} /> : null}
      {c.kicker ? <Txt t={c.kicker} x={64} y={yk} size={34} color={P.accent} spacing={3} /> : null}
      <Txt t={hs.lines[0]} x={64} y={yh} size={hs.size} weight={900} color={P.ink} w={W - 128} />
      {ig.rules ? <Box x={64} y={yh + 38} w={W - 128} h={6} bg={P.accent} /> : null}
      {ig.rail && list.length > 1 ? <Box x={80} y={y0 - size * 0.32} w={5} h={(list.length - 1) * gap} bg={P.track} /> : null}
      {list.map((x, i) => {
        const y = y0 + i * gap, cy = y - size * 0.32;
        return (
          <View key={i}>
            {ig.bullet === "dot" ? <Box x={72} y={cy - 10} w={20} h={20} r={10} bg={P.accent} />
              : ig.bullet === "square" ? <Box x={66} y={cy - 10} w={20} h={20} r={5} bg={P.accent} />
              : ig.bullet === "bar" ? <Box x={64} y={cy - 4} w={32} h={8} bg={P.accent} />
              : <Box x={57} y={cy - 27} w={54} h={54} r={27} bg={P.accent} />}
            {ig.bullet === "num" ? <Txt t={String(i + 1)} x={84} y={cy + 10} size={30} color={P.bg} align="center" w={54} /> : null}
            <Txt t={x} x={tx} y={y} size={size} weight={600} color={P.ink} w={W - tx - 64} />
          </View>
        );
      })}
      {c.more > 0 ? <Txt t={`외 ${c.more}가지`} x={64} y={y0 + list.length * gap - 6} size={34} weight={600} color={P.muted} /> : null}
      {photo ? <Pic uri={photo} x={64} y={990} w={W - 128} h={260} r={28} /> : null}
      {c.mark ? <Txt t={c.mark} x={64} y={1300} size={26} weight={600} color={P.muted} /> : null}
    </>
  );
}

// ---------- 3. one card per step ----------
function Progress({ c, sk }: { c: StepCard; sk: CardSkin }) {
  const st = sk.step, n = c.total;
  if (st.progress === "bars") {
    const bw = Math.min(72, (W - 128 - (n - 1) * 10) / n), total = n * bw + (n - 1) * 10;
    return <>{Array.from({ length: n }, (_, j) => <Box key={j} x={(W - total) / 2 + j * (bw + 10)} y={56} w={bw} h={14} r={7} bg={j < c.filled ? st.pc : "rgba(255,255,255,.38)"} />)}</>;
  }
  if (st.progress === "dots") {
    const gapX = Math.min(48, (W - 200) / Math.max(1, n - 1)), total = (n - 1) * gapX, left = sk.cover.align === "left" || st.layout === "top";
    const x0 = left ? 76 : (W - total) / 2, y = st.layout === "top" ? 1296 : 1290;
    return <>{Array.from({ length: n }, (_, j) => j < c.filled
      ? <Box key={j} x={x0 + j * gapX - 12} y={y - 12} w={24} h={24} r={12} bg={st.pc} />
      : <Box key={j} x={x0 + j * gapX - 10} y={y - 10} w={20} h={20} r={10} border={st.layout === "top" ? sk.pal.track : "rgba(255,255,255,.5)"} bw={4} />)}</>;
  }
  if (st.progress === "line") {
    const x0 = 84, x1 = W - 84, y = 1290, gapX = n > 1 ? (x1 - x0) / (n - 1) : 0;
    return (
      <>
        <Box x={x0} y={y - 3} w={x1 - x0} h={6} bg="rgba(255,255,255,.35)" />
        <Box x={x0} y={y - 3} w={gapX * (c.filled - 1)} h={6} bg={st.pc} />
        {Array.from({ length: n }, (_, j) => { const r = j === c.i ? 17 : 11; return <Box key={j} x={x0 + j * gapX - r} y={y - r} w={r * 2} h={r * 2} r={r} bg={j < c.filled ? st.pc : "#6a625a"} />; })}
      </>
    );
  }
  return null;
}

function StepFull({ c, sk, photo }: { c: StepCard; sk: CardSkin; photo?: string | null }) {
  const st = sk.step, cv = sk.cover, left = cv.align === "left", x = left ? 84 : W / 2, al = left ? "left" : "center", maxW = W - 168;
  const bar = st.progress === "dots" || st.progress === "line";
  const body = fitText(c.body, maxW, 38, 38, 2).lines, bodyTop = (bar ? 1196 : 1236) - (body.length - 1) * 52;
  const lab = fitText(c.label, maxW, 82, 52, 2), lhl = Math.round(lab.size * 1.12);
  const labLast = bodyTop - (st.rules ? 96 : 66), labFirst = labLast - (lab.lines.length - 1) * lhl, labTop = labFirst - lab.size * 0.84;
  const base = labTop - (st.rules ? 56 : 26) - (st.progress === "count" ? 6 : 0);
  return (
    <>
      <Pic uri={photo} x={0} y={0} w={W} h={H} i={c.i} />
      {cv.shade ? <Box x={0} y={0} w={W} h={H} bg={`rgba(0,0,0,${cv.shade})`} /> : null}
      <FadeDown y0={400} alpha={Math.max(cv.fade, 0.62)} />
      {st.progress === "bars" || st.noAt !== "stack" ? <FadeUp y1={320} alpha={0.42} /> : null}
      <Progress c={c} sk={sk} />
      <Txt t={body.join("\n")} x={x} y={bodyTop} size={38} weight={500} color="rgba(255,255,255,.93)" align={al} w={maxW} lh={52} lines={2} shadow />
      {st.cap === "marker" ? lab.lines.map((l, i) => { const w = emOf(l) * lab.size * 0.96, y = labFirst + i * lhl; return <Box key={i} x={left ? x - 14 : x - w / 2 - 14} y={y - lab.size * 0.36} w={w + 28} h={lab.size * 0.4} bg="rgba(255,212,0,.96)" />; }) : null}
      <Txt t={lab.lines.join("\n")} x={x} y={labFirst} size={lab.size} weight={900} color="#FFFFFF" align={al} w={maxW} lh={lhl} lines={2} stroke={cv.stroke} shadow={!cv.stroke} />
      {st.noAt === "top-left" ? <Txt t={c.no} x={76} y={56 + st.noSize * 0.78} size={st.noSize} weight={900} color={st.noColor} shadow w={700} />
        : st.noAt === "top-center" ? <Txt t={c.no} x={W / 2} y={130 + st.noSize * 0.78} size={st.noSize} weight={900} color={st.noColor} align="center" glow={st.noGlow} spacing={6} />
        : <>
          <Txt t={c.no} x={x} y={base} size={st.noSize} weight={900} color={st.noColor} align={al} w={maxW} stroke={cv.stroke} glow={st.noGlow} shadow={!cv.stroke} spacing={st.noSize > 100 ? -6 : 1} />
          {st.progress === "count" ? <Txt t={`/ ${c.total}`} x={x + emOf(c.no) * st.noSize * 0.92 + 22} y={base} size={Math.round(st.noSize * 0.3)} weight={800} color={st.pc} w={400} shadow /> : null}
          {st.rules ? <><Box x={60} y={base - st.noSize * 0.84 - 34} w={W - 120} h={4} bg={cv.pill[0]} /><Box x={60} y={labLast + 34} w={W - 120} h={4} bg={cv.pill[0]} /></> : null}
        </>}
      {c.mark ? <Txt t={c.mark} x={W - 64} y={1328} size={22} weight={600} color="rgba(255,255,255,.75)" align="right" w={400} /> : null}
    </>
  );
}

// 스티커 라벨: the photo on top, the step name on a white sticker, the step number on a pink one
function StepTop({ c, sk, photo }: { c: StepCard; sk: CardSkin; photo?: string | null }) {
  const st = sk.step, P = sk.pal, lab = fitText(c.label, W - 128 - 90, 68, 44, 2), lh = Math.round(lab.size * 1.14), bh = lab.lines.length * lh + 46;
  const body = fitText(c.body, W - 128, 36, 36, 2).lines;
  return (
    <>
      <Box x={0} y={0} w={W} h={H} bg={P.bg} />
      <Pic uri={photo} x={0} y={0} w={W} h={880} i={c.i} />
      <View style={{ position: "absolute", left: u(64), top: u(1010), height: u(bh), justifyContent: "center", backgroundColor: "#FFFFFF", borderColor: "#111111", borderWidth: u(8), borderRadius: u(30), paddingHorizontal: u(37), transform: [{ rotate: "-1deg" }], shadowColor: "#000", shadowOpacity: 0.2, shadowRadius: 0, shadowOffset: { width: u(8), height: u(10) }, elevation: 4 }}>
        <Text style={{ color: "#111111", fontFamily: FONT.bold, fontSize: u(lab.size), lineHeight: u(lh), includeFontPadding: false }}>{lab.lines.join("\n")}</Text>
      </View>
      <View style={{ position: "absolute", left: u(64), top: u(880 - st.noSize * 0.85), transform: [{ rotate: "-2.6deg" }] }}>
        <Pill t={c.no} bg={P.accent} fg={st.noColor} size={st.noSize} />
      </View>
      <Txt t={body.join("\n")} x={64} y={1010 + bh + 62} size={36} weight={500} color={P.body} w={W - 128} lh={48} lines={2} />
      <Progress c={c} sk={sk} />
      {c.mark ? <Txt t={c.mark} x={W - 64} y={1324} size={22} weight={600} color={P.muted} align="right" w={400} /> : null}
    </>
  );
}

// 폴라로이드: the photo as a square print on a white sheet, "3번째 컷 / 10" written under it
function StepPaper({ c, sk, photo }: { c: StepCard; sk: CardSkin; photo?: string | null }) {
  const st = sk.step, P = sk.pal, lab = fitText(c.label, 820, 62, 38, 1), body = fitText(c.body, 820, 32, 32, 1).lines[0];
  return (
    <>
      <Box x={0} y={0} w={W} h={H} bg={P.bg} />
      <Box x={90} y={125} w={900} h={1130} bg="#FFFFFF" r={8} rot={1.1} lift>
        <Pic uri={photo} x={40} y={40} w={820} h={820} i={c.i} />
        <Txt t={c.no} x={40} y={907} size={st.noSize} color={st.noColor} spacing={1} w={820} />
        <Txt t={lab.lines[0]} x={40} y={979} size={lab.size} color={P.ink} w={820} />
        <Txt t={body} x={40} y={1035} size={32} weight={500} color={P.body} w={820} />
      </Box>
      {c.mark ? <Txt t={c.mark} x={W - 64} y={1324} size={22} weight={600} color={P.muted} align="right" w={400} /> : null}
    </>
  );
}

// ---------- 4. the whole recipe on one page ----------
function Sum({ c, sk, thumbs }: { c: SumCard; sk: CardSkin; thumbs: (string | null | undefined)[] }) {
  const P = sk.pal, ts = fitText(c.title, W - 128, 68, 40, 1), n = c.rows.length, rowH = Math.min(200, Math.floor(980 / n));
  const nw = Math.max(...c.rows.map((r) => emOf(r.no))) * 30 * 0.92;
  return (
    <>
      <Box x={0} y={0} w={W} h={H} bg={P.bg} />
      <Txt t={c.head} x={64} y={110} size={32} color={P.accent} spacing={2} />
      <Txt t={ts.lines[0]} x={64} y={190} size={ts.size} weight={900} color={P.ink} w={W - 128} />
      <Txt t={c.meta} x={64} y={244} size={32} weight={600} color={P.muted} w={W - 128} />
      {c.rows.map((r, i) => {
        const y = 290 + i * rowH, th = rowH - 22, tw = Math.round(th * 1.33), nx = 64 + tw + 30, lx = nx + nw + 26, lab = fitText(r.label, W - 64 - lx, Math.round(Math.min(40, th / 2.4)), 24, 1);
        return (
          <View key={i}>
            <Pic uri={thumbs[i]} x={64} y={y} w={tw} h={th} i={i} r={4} />
            <Txt t={r.no} x={nx} y={y + th / 2 + 11} size={30} color={P.accent} w={nw + 40} />
            <Txt t={lab.lines[0]} x={lx} y={y + th / 2 + 13} size={lab.size} weight={700} color={P.ink} w={W - 64 - lx} />
          </View>
        );
      })}
      {c.mark ? <Txt t={c.mark} x={64} y={1305} size={26} weight={600} color={P.muted} /> : null}
    </>
  );
}

// one card; photo = the cover picture, thumbs = each step's picture
export function CardView({ card, skin, photo, thumbs }: { card: CardSpec; skin: CardSkin; photo?: string | null; thumbs: (string | null | undefined)[] }) {
  const body = card.kind === "cover" ? <Cover c={card} sk={skin} photo={photo} />
    : card.kind === "ingr" ? <Ingr c={card} sk={skin} photo={photo} />
    : card.kind === "step" ? (skin.step.layout === "top" ? <StepTop c={card} sk={skin} photo={thumbs[card.i]} /> : skin.step.layout === "paper" ? <StepPaper c={card} sk={skin} photo={thumbs[card.i]} /> : <StepFull c={card} sk={skin} photo={thumbs[card.i]} />)
    : <Sum c={card} sk={skin} thumbs={thumbs} />;
  return <View style={{ width: CW, aspectRatio: 4 / 5, overflow: "hidden", backgroundColor: skin.pal.bg }}>{body}</View>;
}
