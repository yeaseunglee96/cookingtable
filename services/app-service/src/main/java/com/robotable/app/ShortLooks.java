package com.robotable.app;

import java.awt.Color;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.util.List;

import com.robotable.app.ShortCanvas.Dots;
import com.robotable.app.ShortCanvas.Fit;
import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortFonts.Face;
import com.robotable.app.ShortFonts.Text;
import com.robotable.app.ShortRender.Look;

/**
 * 숏폼 자막 카드 8가지 (S15P31E109-747). 제품 책임자가 승인한 시안(C:\qa_vid\preview\mock.py, 720x1280 기준)을 그대로 옮겼다.
 * 카드는 투명 그림이고 영상 장면 위에 얹힌다. 제목·단계 번호·"완성!"은 리틱체, 작은 설명은 Pretendard.
 * <pre>
 * retro    레트로 예능   노란 테두리 제목, 아래쪽 부드러운 그늘 위 STEP 과 노란 마커 자막, 위쪽 노란 진행 막대(단계마다 채움)
 * magazine 매거진 커버   흰 테두리 선, COOKING TABLE, 왼쪽 정렬 큰 제목과 번호
 * neon     네온 야식     어둡게 깔고 분홍·하늘색 빛번짐 글자
 * counter  큰 숫자 카운터 오렌지 큰 단계 숫자와 "/ 전체"
 * sticker  스티커 라벨   기울어진 둥근 스티커
 * polaroid 폴라로이드    크림 종이에 정사각형 사진 칸(영상이 비쳐 보인다)
 * timeline 진행 타임라인 아래 선 위 진행 점: 점 수 = 단계 수, 단계에 닿을 때마다 하나씩 채워진다
 * wide     와이드 스트레치 위아래 부드러운 그늘, 노란 가는 줄 두 개 사이의 넓은 제목
 * </pre>
 * 글자는 모두 폭에 맞춰 줄이거나 줄바꿈한다(ShortCanvas.fit). 위치는 시안과 같다. 달라진 것: 시안의 "10분 컷", "10분 레시피"처럼 조리 시간으로
 * 읽히는 말은 "촬영 영상 N분"으로(앱 규칙: 촬영한 영상 길이일 뿐 실제 조리 시간이 아니다), 시안이 손으로 쓴 영어 제목(RISOTTO)은 요리 이름으로,
 * 시안에 없던 사람이 쓴 한 줄 소개(hook)·CTA·쿠킹테이블 표시(mark)는 자리가 있는 곳에만 넣는다.
 */
final class ShortLooks {
    static final int W = ShortRender.W, H = ShortRender.H;

    static final Color YELLOW = new Color(0xFFD400), ORANGE = new Color(0xFF7A2F), PINK = new Color(0xFF2FB4), CYAN = new Color(0x28E7FF);
    static final Color STICKER_YELLOW = new Color(0xFFE14D), STICKER_PINK = new Color(0xFF5C8A), STICKER_GREEN = new Color(0x7CE3A0);
    static final Color DARK = new Color(0x111111), OFF_DOT = new Color(0x555555);
    static final Color PAPER = new Color(0xF6EFE6), PAPER_EDGE = new Color(0xE3D8C8), RUST = new Color(0xB04A1D), COCOA = new Color(0x2B1D14), MUTED = new Color(0x7A6656);

    private static final Face REATIC = Face.REATIC, NARROW = Face.NARROW, WIDE = Face.WIDE, BOLD = Face.BOLD;

    private final ShortFonts fonts;

    ShortLooks(ShortFonts fonts) { this.fonts = fonts; }

    /** 카드 한 장이 무엇인가: 첫 장면(인트로), 단계, 마무리 */
    private enum Kind { INTRO, STEP, END }

    /** 카드에 필요한 값. i = 단계 번호(0부터, 단계 카드만), n = 단계 수 */
    private record Ctx(String dish, int n, int i, int minutes, String hook, String cta, String label, Facts f, boolean mark) {
        String no() { return String.format("%02d", i + 1); }
        String shoot() { return "촬영 영상 " + minutes + "분"; }
        String clock() { return f.clock(i); }
        int filled(Kind k) { return k == Kind.INTRO ? 0 : k == Kind.END ? n : i + 1; }
        double fraction(Kind k) { return n <= 0 ? 0 : k == Kind.INTRO ? 0 : k == Kind.END ? 1 : (i + 1) / (double) n; }
    }

    // =====================================================================================================
    // 바깥에서 부르는 곳: 첫 장면, 단계 장면, 마무리 장면
    // =====================================================================================================
    BufferedImage title(Look look, String dish, int n, int minutes, String hook, List<String> labels, Facts f, boolean mark) {
        return title(look, dish, n, minutes, hook, labels, f, mark, null);
    }

    BufferedImage title(Look look, String dish, int n, int minutes, String hook, List<String> labels, Facts f, boolean mark, List<Rectangle2D> ink) {
        return make(look, Kind.INTRO, new Ctx(clip(dish, MAX_NAME), n, 0, minutes, clip(hook, MAX_NAME), "", "", f, mark), ink);
    }

    BufferedImage step(Look look, int i, List<String> labels, int minutes, Facts f, String dish, boolean mark) {
        return step(look, i, labels, minutes, f, dish, mark, null);
    }

    BufferedImage step(Look look, int i, List<String> labels, int minutes, Facts f, String dish, boolean mark, List<Rectangle2D> ink) {
        return make(look, Kind.STEP, new Ctx(clip(dish, MAX_NAME), labels.size(), i, minutes, "", "", clip(ShortCaptions.clean(labels.get(i)), MAX_LABEL), f, mark), ink);
    }

    BufferedImage end(Look look, String dish, boolean mark, String cta, int n, int minutes, Facts f) {
        return end(look, dish, mark, cta, n, minutes, f, null);
    }

    BufferedImage end(Look look, String dish, boolean mark, String cta, int n, int minutes, Facts f, List<Rectangle2D> ink) {
        return make(look, Kind.END, new Ctx(clip(dish, MAX_NAME), n, 0, minutes, "", clip(cta, MAX_NAME), "", f, mark), ink);
    }

    /** 글자 수 상한(코드 포인트): 요리 이름·소개·마무리는 API 가 40자로 막지만 단계 이름은 막지 않는다. 아주 긴 글을 줄바꿈 계산에 넣으면 시간이 오래 걸려 미리 자른다
     *  (두 줄에 넣을 수 있는 양을 훨씬 넘으므로 그림은 달라지지 않는다) */
    static final int MAX_NAME = 80, MAX_LABEL = 100;

    private static String clip(String s, int max) {
        String t = s == null ? "" : s.strip();
        return t.codePointCount(0, t.length()) <= max ? t : t.substring(0, t.offsetByCodePoints(0, max));
    }

    // ---------- 이모지 그림 ----------
    // 여덟 디자인은 이모지를 그리지 않는다(시안에 없다). ShortCaptions.stepEmoji 가 고르는 이모지에 그림이 있는지 확인하는 시험(ShortCaptionsTest)과
    // resources/emoji 가 아직 이 함수를 쓴다. 이모지 표를 정리할 때 함께 지울 수 있다.
    private static final java.util.Map<String, BufferedImage> EMOJI = new java.util.concurrent.ConcurrentHashMap<>();
    private static final BufferedImage NONE = new BufferedImage(1, 1, BufferedImage.TYPE_INT_ARGB);

    static BufferedImage emojiImage(String e) {
        StringBuilder hex = new StringBuilder();
        e.codePoints().filter(cp -> cp != 0xFE0F).forEach(cp -> hex.append(hex.length() > 0 ? "-" : "").append(Integer.toHexString(cp)));
        BufferedImage im = EMOJI.computeIfAbsent(hex.toString(), k -> {
            try (java.io.InputStream in = ShortLooks.class.getResourceAsStream("/emoji/" + k + ".png")) {
                BufferedImage r = in == null ? null : javax.imageio.ImageIO.read(in);
                return r == null ? NONE : r;
            } catch (Exception ex) { return NONE; }
        });
        return im == NONE ? null : im;
    }

    /** 진행 점의 자리(시안 7): 선 y=1200, 가로 60..660 */
    static Dots timelineDots(int n) { return ShortCanvas.dots(n, 60, 660, 1200); }

    private BufferedImage make(Look look, Kind k, Ctx x, List<Rectangle2D> ink) {
        ShortCanvas c = new ShortCanvas(fonts, ink);
        switch (look.key()) {
            case "magazine" -> magazine(c, k, x);
            case "neon" -> neon(c, k, x);
            case "counter" -> counter(c, k, x);
            case "sticker" -> sticker(c, k, x);
            case "polaroid" -> polaroid(c, k, x);
            case "timeline" -> timeline(c, k, x);
            case "wide" -> wide(c, k, x);
            default -> retro(c, k, x);
        }
        return c.done();
    }

    // ---------- 공통 조각 ----------
    private static float lineH(Fit f, float factor) { return f.px() * factor; }

    /** 줄들을 왼쪽 x, 첫 줄 위쪽 top 에서 아래로 쌓는다 */
    private static void stackLeft(ShortCanvas c, Fit f, float x, float top, float factor, Color fill, float stroke, Color ring) {
        for (int k = 0; k < f.lines().size(); k++) c.left(f.lines().get(k), x, top + k * lineH(f, factor), fill, stroke, ring);
    }

    private static void stackCenter(ShortCanvas c, Fit f, float top, float factor, Color fill, float stroke, Color ring) {
        for (int k = 0; k < f.lines().size(); k++) c.center(f.lines().get(k), top + k * lineH(f, factor), fill, stroke, ring);
    }

    /** 끝 카드 아래쪽의 작은 "쿠킹테이블로 만든 숏폼" 표시(시안에 자리가 없는 디자인용, 사람이 끈 경우엔 그리지 않는다) */
    private static void credit(ShortCanvas c, Ctx x, float top, Color fill, float stroke) {
        if (!x.mark()) return;
        c.center(c.text(BOLD, 24, "쿠킹테이블로 만든 숏폼"), top, fill, stroke, Color.BLACK);
    }

    // =====================================================================================================
    // 1. 레트로 예능: 노란 테두리 제목, 그늘 위 자막(마커), 위쪽 노란 막대
    // =====================================================================================================
    private void retro(ShortCanvas c, Kind k, Ctx x) {
        switch (k) {
            case INTRO -> {
                Fit kicker = c.fit(REATIC, x.hook().isBlank() ? "오늘의 요리" : x.hook(), 44, 24, 600, 1);
                c.center(kicker.lines().get(0), 180, Color.WHITE, 4, Color.BLACK);
                Fit dish = c.fit(REATIC, x.dish(), 104, 40, 612, 3);
                stackCenter(c, dish, 240, 1.1f, YELLOW, 9, Color.BLACK);
                Fit facts = c.fit(BOLD, x.n() + "단계 · " + x.shoot(), 34, 22, 600, 1);
                c.center(facts.lines().get(0), 370 + (dish.lines().size() - 1) * lineH(dish, 1.1f), Color.WHITE, 4, Color.BLACK);
            }
            case STEP -> {
                c.rampDown(820, 150);
                Fit cap = c.fit(BOLD, x.label(), 50, 30, 580, 2);
                float lh = lineH(cap, 1.22f), up = (cap.lines().size() - 1) * lh;
                c.center(c.text(REATIC, 52, "STEP " + x.no()), 930 - up, YELLOW, 6, Color.BLACK);
                for (int j = 0; j < cap.lines().size(); j++) {
                    Text t = cap.lines().get(j);
                    if (t.isEmpty()) continue;
                    float top = 1003 - up + j * lh, base = c.base(t, top), x0 = (float) ((W - t.width()) / 2);
                    // 마커: 글자 아래 절반을 노랗게 칠한다 (시안: 기준선 위 18 px ~ 아래 8 px, 글자 크기 50 px 일 때)
                    c.round(YELLOW, x0 - 10, base - 0.36 * cap.px(), t.width() + 20, 0.52 * cap.px(), 8);
                    c.draw(t, x0, base, Color.WHITE, 5, DARK);
                }
            }
            default -> {
                c.center(c.text(REATIC, 150, "완성!"), 470, YELLOW, 11, Color.BLACK);
                Fit dish = c.fit(BOLD, x.dish(), 44, 26, 600, 2);
                stackCenter(c, dish, 660, 1.2f, Color.WHITE, 4, Color.BLACK);
                if (!x.cta().isBlank()) {
                    Fit cta = c.fit(BOLD, x.cta(), 34, 22, 600, 1);
                    c.center(cta.lines().get(0), 660 + dish.lines().size() * lineH(dish, 1.2f) + 14, YELLOW, 4, Color.BLACK);
                }
                credit(c, x, 1190, Color.WHITE, 3);
            }
        }
        // 위쪽 막대: 단계마다 한 칸씩 차오른다(첫 장면은 비어 있고 마지막은 가득)
        c.rect(YELLOW, 0, 0, W * x.fraction(k), 10);
    }

    // =====================================================================================================
    // 2. 매거진 커버: 영상을 15 % 어둡게, 흰 테두리 선, 왼쪽 정렬 큰 글자
    // =====================================================================================================
    private void magazine(ShortCanvas c, Kind k, Ctx x) {
        c.dim(0.15);
        // 흰 테두리 선: 24..696 x 24..1256, 3 px
        c.rect(Color.WHITE, 24, 24, 673, 3); c.rect(Color.WHITE, 24, 1254, 673, 3);
        c.rect(Color.WHITE, 24, 24, 3, 1233); c.rect(Color.WHITE, 694, 24, 3, 1233);
        if (x.mark()) c.left(c.text(NARROW, 34, "COOKING TABLE"), 48, 48, Color.WHITE);
        String day = dayOf(x.f().date());
        if (!day.isEmpty()) c.right(c.text(NARROW, 34, "No." + day), 672, 48, Color.WHITE);
        switch (k) {
            case INTRO -> {
                Fit dish = c.fit(REATIC, x.dish(), 150, 44, 624, 3);
                stackLeft(c, dish, 48, 110, 1.067f, Color.WHITE, 0, Color.BLACK);
                if (!x.hook().isBlank()) {
                    Fit hook = c.fit(BOLD, x.hook(), 34, 22, 624, 1);
                    c.left(hook.lines().get(0), 48, 1090, Color.WHITE);
                }
                c.left(c.text(NARROW, 32, x.n() + " STEPS  ·  " + x.minutes() + " MIN VIDEO"), 48, 1150, Color.WHITE);
            }
            case STEP -> {
                c.left(c.text(REATIC, 120, x.no()), 48, 980, Color.WHITE);
                c.rect(Color.WHITE, 48, 1119, 252, 3);
                Fit cap = c.fit(BOLD, x.label(), 40, 26, 624, 2);
                stackLeft(c, cap, 48, 1140, 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(REATIC, 170, "완성"), 48, 960, Color.WHITE);
                String bottom = x.mark() ? "쿠킹테이블로 만든 숏폼" : x.cta().isBlank() ? x.dish() : x.cta();
                Fit line = c.fit(BOLD, bottom, 32, 20, 624, 1);
                c.left(line.lines().get(0), 48, 1150, Color.WHITE);
            }
        }
    }

    /** 2026-11-09 → "9" (날짜를 못 읽으면 "") */
    static String dayOf(String date) {
        var m = java.util.regex.Pattern.compile("^(\\d{4})-(\\d{1,2})-(\\d{1,2})").matcher(date == null ? "" : date);
        if (!m.find()) return "";
        int mo = Integer.parseInt(m.group(2)), d = Integer.parseInt(m.group(3));
        return mo < 1 || mo > 12 || d < 1 || d > 31 ? "" : String.valueOf(d);
    }

    /** 2026-11-09 → "2026.11.09" (날짜를 못 읽으면 "") */
    static String dotted(String date) {
        var m = java.util.regex.Pattern.compile("^(\\d{4})-(\\d{1,2})-(\\d{1,2})").matcher(date == null ? "" : date);
        if (!m.find() || dayOf(date).isEmpty()) return "";
        return m.group(1) + "." + String.format("%02d", Integer.parseInt(m.group(2))) + "." + String.format("%02d", Integer.parseInt(m.group(3)));
    }

    // =====================================================================================================
    // 3. 네온 야식: 영상을 45 % 어둡게, 흰 글자 둘레에 분홍·하늘색 빛번짐
    // =====================================================================================================
    private static final double GLOW_SIGMA = 14, GLOW_GAIN = 1.0;

    /** 가운데 맞춘 네온 글자: 빛(color)을 먼저 번지게 하고 흰 글자를 올린다 */
    private static void neonLine(ShortCanvas c, Text t, float top, Color color) {
        float base = c.base(t, top);
        var sh = t.outline((float) ((W - t.width()) / 2), base);
        c.glow(sh, color, GLOW_SIGMA, GLOW_GAIN);
        c.paint(sh, Color.WHITE, 0, Color.BLACK);
        c.note(sh.getBounds2D(), 0);
    }

    private void neon(ShortCanvas c, Kind k, Ctx x) {
        c.dim(0.45);
        switch (k) {
            case INTRO -> {
                Fit kicker = c.fit(REATIC, x.hook().isBlank() ? "야식 타임" : x.hook(), 70, 30, 620, 1);
                neonLine(c, kicker.lines().get(0), 420, PINK);
                Fit dish = c.fit(REATIC, x.dish(), 110, 40, 620, 3);
                for (int j = 0; j < dish.lines().size(); j++) neonLine(c, dish.lines().get(j), 520 + j * lineH(dish, 1.12f), CYAN);
            }
            case STEP -> {
                neonLine(c, c.text(REATIC, 140, x.no()), 900, PINK);
                Fit cap = c.fit(BOLD, x.label(), 46, 28, 620, 2);
                float up = (cap.lines().size() - 1) * lineH(cap, 1.2f);
                for (int j = 0; j < cap.lines().size(); j++) neonLine(c, cap.lines().get(j), 1070 - up + j * lineH(cap, 1.2f), CYAN);
            }
            default -> {
                neonLine(c, c.text(REATIC, 160, "완성!"), 480, PINK);
                Fit tag = c.fit(BOLD, x.cta().isBlank() ? "오늘도 맛있게" : x.cta(), 44, 26, 620, 2);
                for (int j = 0; j < tag.lines().size(); j++) neonLine(c, tag.lines().get(j), 680 + j * lineH(tag, 1.2f), CYAN);
                credit(c, x, 1190, new Color(255, 255, 255, 200), 0);
            }
        }
    }

    // =====================================================================================================
    // 4. 큰 숫자 카운터: 아래 그늘, 오렌지 큰 숫자와 "/ 전체"
    // =====================================================================================================
    private void counter(ShortCanvas c, Kind k, Ctx x) {
        c.rampDown(600, 230);
        switch (k) {
            case INTRO -> {
                Fit dish = c.fit(REATIC, x.dish(), 110, 40, 640, 3);
                float lh = lineH(dish, 1.1f);
                stackLeft(c, dish, 40, 820 - (dish.lines().size() - 1) * lh, 1.1f, Color.WHITE, 0, Color.BLACK);
                Fit sub = c.fit(BOLD, x.hook().isBlank() ? x.n() + "단계로 정리한 레시피" : x.hook(), 38, 24, 632, 2);
                stackLeft(c, sub, 44, 960, 1.2f, ORANGE, 0, Color.BLACK);
            }
            case STEP -> {
                // 숫자 한 자리는 320 px. 자리가 늘어도 "/ 전체"까지 오른쪽 여백 안에 들어오게 줄인다.
                float px = 320;
                Text num = c.text(NARROW, px, String.valueOf(x.i() + 1)), tot = c.text(NARROW, 70, "/ " + x.n());
                while (px > 120 && 30 + num.width() - 50 * px / 320 + tot.width() > W - 48) {
                    px -= 10;
                    num = c.text(NARROW, px, String.valueOf(x.i() + 1));
                }
                float numBase = c.base(num, 760 + (320 - px) * 0.88f);   // 줄여도 기준선이 같다: 밑에 앉은 숫자
                c.draw(num, 30, numBase, ORANGE, 0, Color.BLACK);
                c.draw(tot, (float) (30 + num.width() - 50 * px / 320), numBase, Color.WHITE, 0, Color.BLACK);
                Fit cap = c.fit(BOLD, x.label(), 46, 28, 632, 2);
                stackLeft(c, cap, 44, 1110 - (cap.lines().size() - 1) * lineH(cap, 1.2f), 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(WIDE, 84, "DONE"), 40, 860, ORANGE);
                Fit dish = c.fit(BOLD, x.dish() + " 완성!", 48, 28, 632, 2);
                stackLeft(c, dish, 44, 1020, 1.2f, Color.WHITE, 0, Color.BLACK);
                float below = 1020 + dish.lines().size() * lineH(dish, 1.2f) + 12;
                // the closing line only when it fits above the small credit at the bottom (a two-line name leaves no room)
                if (!x.cta().isBlank() && below + 36 * 1.2f <= (x.mark() ? 1190 : 1240)) {
                    Fit cta = c.fit(BOLD, x.cta(), 36, 22, 632, 1);
                    c.left(cta.lines().get(0), 44, below, ORANGE);
                }
                if (x.mark()) c.left(c.text(BOLD, 24, "쿠킹테이블로 만든 숏폼"), 44, 1196, new Color(255, 255, 255, 200));
            }
        }
    }

    // =====================================================================================================
    // 5. 스티커 라벨: 기울어진 둥근 스티커
    // =====================================================================================================
    private void sticker(ShortCanvas c, Kind k, Ctx x) {
        switch (k) {
            case INTRO -> {
                c.sticker(c.fit(REATIC, x.dish(), 90, 34, 560, 3), STICKER_YELLOW, DARK, 5, W / 2.0, 300);
                c.sticker(c.fit(REATIC, x.hook().isBlank() ? "촬영 " + x.minutes() + "분!" : x.hook(), 54, 28, 500, 1), STICKER_PINK, Color.WHITE, -7, W / 2.0 + 140, 440);
            }
            case STEP -> {
                c.sticker(c.fit(REATIC, "STEP " + (x.i() + 1), 48, 30, 440, 1), STICKER_GREEN, DARK, -6, 190, 930);
                c.sticker(c.fit(BOLD, x.label(), 44, 26, 560, 2), Color.WHITE, DARK, 2, W / 2.0, 1060);
            }
            default -> {
                c.sticker(c.fit(REATIC, "완성!", 130, 60, 560, 1), STICKER_YELLOW, DARK, -5, W / 2.0, 560);
                c.sticker(c.fit(BOLD, x.cta().isBlank() ? "저장하고 따라 해요" : x.cta(), 40, 24, 560, 2), Color.WHITE, DARK, 4, W / 2.0, 760);
                credit(c, x, 1190, Color.WHITE, 3);
            }
        }
    }

    // =====================================================================================================
    // 6. 폴라로이드: 크림 종이, 정사각형 사진 칸(60,260 · 600x600)은 뚫려 있다
    // =====================================================================================================
    /** 폴라로이드의 사진 칸 */
    static final ShortRender.Box PHOTO = new ShortRender.Box(60, 260, 600, 600);

    private void polaroid(ShortCanvas c, Kind k, Ctx x) {
        c.rect(PAPER, 0, 0, W, H);
        c.hole(PHOTO.x(), PHOTO.y(), PHOTO.w(), PHOTO.h());
        // 사진 종이 가장자리: 40,240 ~ 680,1000, 2 px
        c.rect(PAPER_EDGE, 40, 240, 641, 2); c.rect(PAPER_EDGE, 40, 999, 641, 2);
        c.rect(PAPER_EDGE, 40, 240, 2, 761); c.rect(PAPER_EDGE, 679, 240, 2, 761);
        String head = x.mark() ? "COOKING TABLE" : dotted(x.f().date());
        if (!head.isEmpty()) c.left(c.text(NARROW, 30, head), 60, 100, RUST);
        switch (k) {
            case INTRO -> {
                Fit dish = c.fit(REATIC, x.dish(), 90, 34, 600, 3, 125, 1.1f);   // the lines below the paper edge are 240 px high: the name takes at most 125 of them
                stackCenter(c, dish, 1030, 1.1f, COCOA, 0, Color.BLACK);
                Fit sub = c.fit(BOLD, x.hook().isBlank() ? x.n() + "단계 · " + x.shoot() : x.hook(), 36, 22, 600, 1);
                c.center(sub.lines().get(0), Math.max(1150, 1030 + dish.lines().size() * lineH(dish, 1.1f) + 20), MUTED);
            }
            case STEP -> {
                c.center(c.text(NARROW, 44, "STEP " + x.no() + " / " + x.n()), 1020, RUST);
                Fit cap = c.fit(BOLD, x.label(), 48, 28, 600, 2);
                stackCenter(c, cap, 1090, 1.2f, COCOA, 0, Color.BLACK);
            }
            default -> {
                c.center(c.text(REATIC, 120, "완성!"), 1020, RUST);
                Fit dish = c.fit(BOLD, x.dish(), 40, 24, 600, 1);
                c.center(dish.lines().get(0), 1170, COCOA);
            }
        }
    }

    // =====================================================================================================
    // 7. 진행 타임라인: 아래 그늘, 선 위 진행 점(점 수 = 단계 수), 단계에 닿을 때마다 채워진다
    // =====================================================================================================
    private void timeline(ShortCanvas c, Kind k, Ctx x) {
        c.rampDown(800, 210);
        c.rect(Color.WHITE, 60, 1199, 600, 4);
        c.dots(timelineDots(x.n()), x.filled(k), ORANGE, OFF_DOT, Color.WHITE);
        switch (k) {
            case INTRO -> {
                Fit dish = c.fit(REATIC, x.dish(), 100, 40, 600, 3);
                stackLeft(c, dish, 60, 960 - (dish.lines().size() - 1) * lineH(dish, 1.1f), 1.1f, Color.WHITE, 0, Color.BLACK);
                Fit sub = c.fit(NARROW, x.hook().isBlank() ? x.shoot() : x.hook(), 36, 22, 596, 1);
                c.left(sub.lines().get(0), 64, 1090, ORANGE);
            }
            case STEP -> {
                Fit cap = c.fit(BOLD, x.label(), 50, 30, 600, 2);
                float lh = lineH(cap, 1.2f), up = (cap.lines().size() - 1) * lh;
                String clock = x.clock();
                c.left(c.text(NARROW, 40, (x.i() + 1) + "단계" + (clock.isEmpty() ? "" : "  ·  " + clock)), 60, 990 - up, ORANGE);
                stackLeft(c, cap, 60, 1060 - up, 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(REATIC, 130, "완성!"), 60, 980, ORANGE);
                Fit stat = c.fit(BOLD, x.shoot() + " · " + x.n() + "단계" + (x.mark() ? " · 쿠킹테이블" : ""), 38, 22, 596, 1);
                c.left(stat.lines().get(0), 64, 1120, Color.WHITE);
            }
        }
    }

    // =====================================================================================================
    // 8. 와이드 스트레치: 위아래 부드러운 그늘, 노란 가는 줄 두 개 사이에 넓은 제목
    // =====================================================================================================
    private void wide(ShortCanvas c, Kind k, Ctx x) {
        c.rampUp(320, 170);
        c.rampDown(900, 170);
        switch (k) {
            case INTRO -> {
                rules(c, 70, 168);
                wideIntroTitle(c, c.fit(WIDE, x.dish(), 48, 20, 594, 3, 84, 1.15f), 70, 168, Color.WHITE);   // the name stays between the rules: at most 84 of their 98 px
                Fit sub = c.fit(BOLD, x.hook().isBlank() ? x.n() + "단계 · " + x.shoot() : x.hook(), 36, 22, 600, 1);
                c.center(sub.lines().get(0), 186, YELLOW, 3, DARK);
            }
            case STEP -> {
                rules(c, 70, 168);
                wideTitle(c, c.fit(WIDE, "STEP " + x.no(), 46, 24, 594, 1), 70, 168, 84, YELLOW);
                Fit cap = c.fit(BOLD, x.label(), 48, 28, 600, 2);
                stackCenter(c, cap, 1110 - (cap.lines().size() - 1) * lineH(cap, 1.2f), 1.2f, Color.WHITE, 4, DARK);
            }
            default -> {
                rules(c, 60, 186);
                wideTitle(c, c.fit(WIDE, "완성", 80, 40, 594, 1), 60, 186, 76, YELLOW);
                if (x.mark()) c.center(c.text(NARROW, 44, "COOKING TABLE"), 1110, Color.WHITE, 3, DARK);
                else {
                    Fit dish = c.fit(BOLD, x.dish(), 44, 26, 600, 2);
                    stackCenter(c, dish, 1110 - (dish.lines().size() - 1) * lineH(dish, 1.2f), 1.2f, Color.WHITE, 4, DARK);
                }
            }
        }
    }

    /** 제목 위아래의 노란 가는 줄(3 px, 좌우 60 px 여백) */
    private static void rules(ShortCanvas c, int y0, int y1) {
        c.rect(YELLOW, 60, y0 - 1, W - 120, 3); c.rect(YELLOW, 60, y1 - 1, W - 120, 3);
    }

    /**
     * 첫 장면의 요리 이름 (S15P31E109-801): 몇 줄이든 실제로 그려지는 글자 덩어리를 노란 줄 y0 과 y1 사이 세로 한가운데에 놓는다.
     * 가운데는 글꼴이 말하는 줄 높이가 아니라 글자 윤곽(그려지는 모양)의 위아래로 잰다. 예전에는 한 줄이면 시안의 자리(위쪽 기준 84)에 그대로 놓았는데,
     * 그 자리는 줄 사이 가운데가 아니라 위쪽 줄에 붙어 있어서(글자 48 px 이면 위 줄까지 14 px, 아래 줄까지 36 px) 이름이 한글 한 줄일 때 늘 위로 쏠렸고,
     * 이름이 길어 글자가 줄어들수록(38 px 이면 14 px 와 46 px) 더 쏠렸다. 단계·마무리 카드의 제목({@link #wideTitle})은 그대로다.
     */
    private static void wideIntroTitle(ShortCanvas c, Fit f, int y0, int y1, Color fill) {
        List<Text> lines = f.lines();
        float lh = lineH(f, 1.15f);
        double top = Double.MAX_VALUE, bottom = -Double.MAX_VALUE;
        for (int j = 0; j < lines.size(); j++) {
            Text t = lines.get(j);
            if (t.isEmpty()) continue;
            Rectangle2D b = t.outline(0, c.base(t, j * lh)).getBounds2D();   // 첫 줄의 위쪽을 0 으로 본 이 줄 글자의 위아래
            top = Math.min(top, b.getMinY()); bottom = Math.max(bottom, b.getMaxY());
        }
        if (top > bottom) return;   // 그릴 글자가 없다(이름이 비었다)
        float first = (float) ((y0 + y1) / 2.0 - (top + bottom) / 2);
        for (int j = 0; j < lines.size(); j++) c.center(lines.get(j), first + j * lh, fill, 3, DARK);
    }

    /** 줄 사이에 넣는 넓은 제목(단계·마무리 카드): 한 줄이면 시안의 자리(top)에, 두 줄이면 줄 사이 가운데에 */
    private static void wideTitle(ShortCanvas c, Fit f, int y0, int y1, float top, Color fill) {
        if (f.lines().size() == 1) { c.center(f.lines().get(0), top, fill, 3, DARK); return; }
        float lh = lineH(f, 1.15f), block = f.lines().size() * lh, first = (y0 + y1) / 2f - block / 2f;
        for (int j = 0; j < f.lines().size(); j++) c.center(f.lines().get(j), first + j * lh, fill, 3, DARK);
    }
}
