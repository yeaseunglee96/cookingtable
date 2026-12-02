package com.robotable.app;

import java.awt.Color;
import java.awt.GradientPaint;
import java.awt.RenderingHints;
import java.awt.geom.AffineTransform;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.List;

import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageTypeSpecifier;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.metadata.IIOMetadata;
import javax.imageio.metadata.IIOMetadataNode;
import javax.imageio.stream.MemoryCacheImageOutputStream;

import org.w3c.dom.NodeList;

import com.robotable.app.ShortCanvas.Dots;
import com.robotable.app.ShortCanvas.Fit;
import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortFonts.Face;
import com.robotable.app.ShortFonts.Text;
import com.robotable.app.ShortRender.Look;

/**
 * 인스타그램 카드뉴스 8가지 (S15P31E109-870). 숏폼 영상의 자막 카드(ShortLooks, S15P31E109-747)와 같은 8가지 디자인을 4:5 사진 카드로 그린다:
 * 같은 색·같은 글꼴(제목·단계 번호·"완성!"은 리틱체, 작은 설명은 Pretendard)·같은 글자 맞춤(ShortCanvas.fit)·같은 장식(레트로 막대, 매거진 테두리,
 * 네온 빛번짐, 큰 숫자, 스티커, 폴라로이드 종이, 타임라인 점, 와이드 줄)이다. 카드는 {@code 720x900} 좌표로 그리고 1.5 배인 1080x1350 으로 낸다(글자는 윤곽선이라 또렷하다).
 * 글꼴 파일(리틱체)은 라이선스상 서버 밖으로 나가지 않는다: 앱에는 이 서버가 그린 그림(JPEG)만 간다.
 *
 * <p>숏폼은 영상 위에 얹는 투명 그림이라 720x1280(9:16)이다. 카드는 사진이 바탕인 4:5 이므로 높이가 380 짧다. 시안의 위치를 그대로 옮기되
 * <b>위쪽 글(제목·머리글)은 그 자리</b>, <b>가운데 글은 190 위로</b>, <b>아래쪽 글(단계 이름·진행 점)은 380 가까이 위로</b> 올려
 * 화면 가장자리와의 거리가 숏폼 시안과 같게 한다({@link #mid}·{@link #bot}). 폴라로이드만 종이 위의 정사각형 사진 칸이 세로로 줄지 않아야 해서 따로 짠다.
 * 숏폼에 없던 것: 표지에는 어느 디자인이나 단계 수가 보이고, 끝 카드의 작은 표시는 "쿠킹테이블로 만든 레시피"다.
 *
 * <p>바탕 사진은 카드 전체를 덮게(cover) 맞춘다. 사진이 없는 단계는 어두운 바탕에 글만 그린다.
 */
final class CardLooks {
    static final int W = 720, H = 900;
    static final double SCALE = 1.5;
    static final int OUT_W = 1080, OUT_H = 1350;

    private static final Color YELLOW = ShortLooks.YELLOW, ORANGE = ShortLooks.ORANGE, PINK = ShortLooks.PINK, CYAN = ShortLooks.CYAN;
    private static final Color STICKER_YELLOW = ShortLooks.STICKER_YELLOW, STICKER_PINK = ShortLooks.STICKER_PINK, STICKER_GREEN = ShortLooks.STICKER_GREEN;
    private static final Color DARK = ShortLooks.DARK, OFF_DOT = ShortLooks.OFF_DOT;
    private static final Color PAPER = ShortLooks.PAPER, PAPER_EDGE = ShortLooks.PAPER_EDGE, RUST = ShortLooks.RUST, COCOA = ShortLooks.COCOA, MUTED = ShortLooks.MUTED;
    private static final Face REATIC = Face.REATIC, NARROW = Face.NARROW, WIDE = Face.WIDE, BOLD = Face.BOLD;

    /** 끝 카드 아래쪽의 작은 표시 */
    static final String CREDIT = "쿠킹테이블로 만든 레시피";

    /** 카드 한 장이 무엇인가: 표지, 단계, 마무리 */
    enum Kind { COVER, STEP, END }

    private final ShortFonts fonts;

    CardLooks(ShortFonts fonts) { this.fonts = fonts; }

    /** 카드에 필요한 값. i = 단계 번호(0부터, 단계 카드만), n = 카드로 보이는 단계 수 */
    private record Ctx(String dish, int n, int i, int minutes, String hook, String cta, String label, Facts f, boolean mark) {
        String no() { return String.format("%02d", i + 1); }
        String shoot() { return "촬영 영상 " + minutes + "분"; }
        String facts() { return n + "단계 · " + shoot(); }
        String clock() { return f.clock(i); }
        int filled(Kind k) { return k == Kind.COVER ? 0 : k == Kind.END ? n : i + 1; }
        double fraction(Kind k) { return n <= 0 ? 0 : k == Kind.COVER ? 0 : k == Kind.END ? 1 : (i + 1) / (double) n; }
    }

    // =====================================================================================================
    // 바깥에서 부르는 곳: 표지, 단계, 마무리. 돌려주는 그림은 1080x1350, 불투명
    // =====================================================================================================
    BufferedImage cover(Look look, BufferedImage photo, String dish, int n, int minutes, String hook, Facts f, boolean mark, List<Rectangle2D> ink) {
        return make(look, Kind.COVER, new Ctx(clip(dish, ShortLooks.MAX_NAME), n, 0, minutes, clip(hook, ShortLooks.MAX_NAME), "", "", f, mark), photo, ink);
    }

    BufferedImage step(Look look, BufferedImage photo, int i, List<String> labels, int minutes, Facts f, String dish, boolean mark, List<Rectangle2D> ink) {
        return make(look, Kind.STEP, new Ctx(clip(dish, ShortLooks.MAX_NAME), labels.size(), i, minutes, "", "", clip(ShortCaptions.clean(labels.get(i)), ShortLooks.MAX_LABEL), f, mark), photo, ink);
    }

    BufferedImage end(Look look, BufferedImage photo, String dish, boolean mark, String cta, int n, int minutes, Facts f, List<Rectangle2D> ink) {
        return make(look, Kind.END, new Ctx(clip(dish, ShortLooks.MAX_NAME), n, 0, minutes, "", clip(cta, ShortLooks.MAX_NAME), "", f, mark), photo, ink);
    }

    private static String clip(String s, int max) {
        String t = s == null ? "" : s.strip();
        return t.codePointCount(0, t.length()) <= max ? t : t.substring(0, t.offsetByCodePoints(0, max));
    }

    /** 폴라로이드의 사진 칸(종이 위): 4:5 카드에서는 인쇄 사진 한 장이 카드를 거의 채운다 */
    static final ShortRender.Box PHOTO = new ShortRender.Box(60, 92, 600, 600);

    private BufferedImage make(Look look, Kind k, Ctx x, BufferedImage photo, List<Rectangle2D> ink) {
        ShortCanvas c = new ShortCanvas(fonts, ink, W, H, SCALE);
        boolean polaroid = "polaroid".equals(look.key());
        if (polaroid) {
            c.rect(PAPER, 0, 0, W, H);
            drawPhoto(c, photo, PHOTO.x(), PHOTO.y(), PHOTO.w(), PHOTO.h(), new Color(0xCFC4B4));
        } else {
            drawPhoto(c, photo, 0, 0, W, H, DARK);
        }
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
        return opaque(c.done());
    }

    /** 위쪽 글 그대로, 가운데 글은 190, 아래쪽 글은 380 위로: 숏폼 시안(1280)에서 카드(900)로 높이가 줄어든 만큼 */
    static float mid(float y) { return y - (ShortRender.H - H) / 2f; }
    static float bot(float y) { return y - (ShortRender.H - H); }

    // ---------- 바탕 사진 ----------
    /** 사진을 (x, y, w, h)(논리 좌표) 칸을 덮게 가운데를 잘라 그린다. 사진이 없으면 fallback 색 바탕. 실제 화소에 그려 또렷하다 */
    static void drawPhoto(ShortCanvas c, BufferedImage src, double x, double y, double w, double h, Color fallback) {
        var g = c.g;
        var old = g.getTransform();
        var oldClip = g.getClip();
        int dx = (int) Math.round(x * c.scale), dy = (int) Math.round(y * c.scale), dw = (int) Math.round(w * c.scale), dh = (int) Math.round(h * c.scale);
        g.setTransform(new AffineTransform());
        g.setClip(dx, dy, dw, dh);
        if (src == null || src.getWidth() < 1 || src.getHeight() < 1) {
            g.setPaint(new GradientPaint(0, dy, fallback.brighter(), 0, dy + dh, fallback));
            g.fillRect(dx, dy, dw, dh);
        } else {
            double k = Math.max((double) dw / src.getWidth(), (double) dh / src.getHeight());
            BufferedImage use = src;
            double kk = k;
            // a photo much bigger than the card is halved step by step first: one big bicubic step would skip pixels and shimmer
            while (kk < 0.5 && use.getWidth() >= 2 && use.getHeight() >= 2) {
                use = halve(use);
                kk *= 2;
            }
            int sw = (int) Math.round(use.getWidth() * kk), sh = (int) Math.round(use.getHeight() * kk);
            g.setPaint(fallback);
            g.fillRect(dx, dy, dw, dh);
            g.drawImage(use, dx + (dw - sw) / 2, dy + (dh - sh) / 2, sw, sh, null);
        }
        g.setClip(oldClip);
        g.setTransform(old);
    }

    private static BufferedImage halve(BufferedImage src) {
        int w = Math.max(1, src.getWidth() / 2), h = Math.max(1, src.getHeight() / 2);
        BufferedImage out = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        var g = out.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
        g.drawImage(src, 0, 0, w, h, null);
        g.dispose();
        return out;
    }

    /** 투명 그림을 흰 바탕 없이 그대로 RGB 로(바탕 사진이 모든 화소를 덮었으므로 투명한 곳이 없다) */
    private static BufferedImage opaque(BufferedImage argb) {
        BufferedImage out = new BufferedImage(argb.getWidth(), argb.getHeight(), BufferedImage.TYPE_INT_RGB);
        var g = out.createGraphics();
        g.drawImage(argb, 0, 0, null);
        g.dispose();
        return out;
    }

    // ---------- 공통 조각 ----------
    private static float lineH(Fit f, float factor) { return f.px() * factor; }

    private static void stackLeft(ShortCanvas c, Fit f, float x, float top, float factor, Color fill, float stroke, Color ring) {
        for (int k = 0; k < f.lines().size(); k++) c.left(f.lines().get(k), x, top + k * lineH(f, factor), fill, stroke, ring);
    }

    private static void stackCenter(ShortCanvas c, Fit f, float top, float factor, Color fill, float stroke, Color ring) {
        for (int k = 0; k < f.lines().size(); k++) c.center(f.lines().get(k), top + k * lineH(f, factor), fill, stroke, ring);
    }

    /** 끝 카드 아래쪽의 작은 쿠킹테이블 표시(사람이 끈 경우엔 그리지 않는다) */
    private static void credit(ShortCanvas c, Ctx x, float top, Color fill, float stroke) {
        if (!x.mark()) return;
        c.center(c.text(BOLD, 24, CREDIT), top, fill, stroke, Color.BLACK);
    }

    // =====================================================================================================
    // 1. 레트로 예능: 노란 테두리 제목, 그늘 위 자막(마커), 위쪽 노란 막대
    // =====================================================================================================
    private void retro(ShortCanvas c, Kind k, Ctx x) {
        switch (k) {
            case COVER -> {
                Fit kicker = c.fit(REATIC, x.hook().isBlank() ? "오늘의 요리" : x.hook(), 44, 24, 600, 1);
                c.center(kicker.lines().get(0), 150, Color.WHITE, 4, Color.BLACK);
                Fit dish = c.fit(REATIC, x.dish(), 104, 40, 612, 3);
                stackCenter(c, dish, 210, 1.1f, YELLOW, 9, Color.BLACK);
                Fit facts = c.fit(BOLD, x.facts(), 34, 22, 600, 1);
                c.center(facts.lines().get(0), 340 + (dish.lines().size() - 1) * lineH(dish, 1.1f), Color.WHITE, 4, Color.BLACK);
            }
            case STEP -> {
                c.rampDown(520, 150);
                Fit cap = c.fit(BOLD, x.label(), 50, 30, 580, 2);
                float lh = lineH(cap, 1.22f), up = (cap.lines().size() - 1) * lh;
                c.center(c.text(REATIC, 52, "STEP " + x.no()), 590 - up, YELLOW, 6, Color.BLACK);
                for (int j = 0; j < cap.lines().size(); j++) {
                    Text t = cap.lines().get(j);
                    if (t.isEmpty()) continue;
                    float top = 663 - up + j * lh, base = c.base(t, top), x0 = (float) ((W - t.width()) / 2);
                    c.round(YELLOW, x0 - 10, base - 0.36 * cap.px(), t.width() + 20, 0.52 * cap.px(), 8);
                    c.draw(t, x0, base, Color.WHITE, 5, DARK);
                }
            }
            default -> {
                c.center(c.text(REATIC, 150, "완성!"), 280, YELLOW, 11, Color.BLACK);
                Fit dish = c.fit(BOLD, x.dish(), 44, 26, 600, 2);
                stackCenter(c, dish, 470, 1.2f, Color.WHITE, 4, Color.BLACK);
                if (!x.cta().isBlank()) {
                    Fit cta = c.fit(BOLD, x.cta(), 34, 22, 600, 1);
                    c.center(cta.lines().get(0), 470 + dish.lines().size() * lineH(dish, 1.2f) + 14, YELLOW, 4, Color.BLACK);
                }
                credit(c, x, 820, Color.WHITE, 3);
            }
        }
        // 위쪽 막대: 단계마다 한 칸씩 차오른다(표지는 비어 있고 마지막은 가득)
        c.rect(YELLOW, 0, 0, W * x.fraction(k), 10);
    }

    // =====================================================================================================
    // 2. 매거진 커버: 사진을 15 % 어둡게, 흰 테두리 선, 왼쪽 정렬 큰 글자
    // =====================================================================================================
    private void magazine(ShortCanvas c, Kind k, Ctx x) {
        c.dim(0.15);
        // 흰 테두리 선: 24..696 x 24..876, 3 px (숏폼 시안은 24..1256: 아래 줄이 화면 아래에서 26 떨어진 것은 같다)
        c.rect(Color.WHITE, 24, 24, 673, 3); c.rect(Color.WHITE, 24, H - 26, 673, 3);
        c.rect(Color.WHITE, 24, 24, 3, H - 47); c.rect(Color.WHITE, 694, 24, 3, H - 47);
        if (x.mark()) c.left(c.text(NARROW, 34, "COOKING TABLE"), 48, 48, Color.WHITE);
        String day = ShortLooks.dayOf(x.f().date());
        if (!day.isEmpty()) c.right(c.text(NARROW, 34, "No." + day), 672, 48, Color.WHITE);
        switch (k) {
            case COVER -> {
                Fit dish = c.fit(REATIC, x.dish(), 150, 44, 624, 3);
                stackLeft(c, dish, 48, 110, 1.067f, Color.WHITE, 0, Color.BLACK);
                if (!x.hook().isBlank()) {
                    Fit hook = c.fit(BOLD, x.hook(), 34, 22, 624, 1);
                    c.left(hook.lines().get(0), 48, bot(1090), Color.WHITE);
                }
                c.left(c.text(NARROW, 32, x.n() + " STEPS  ·  " + x.minutes() + " MIN VIDEO"), 48, bot(1150), Color.WHITE);
            }
            case STEP -> {
                c.left(c.text(REATIC, 120, x.no()), 48, bot(980), Color.WHITE);
                c.rect(Color.WHITE, 48, bot(1119), 252, 3);
                Fit cap = c.fit(BOLD, x.label(), 40, 26, 624, 2);
                stackLeft(c, cap, 48, bot(1140), 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(REATIC, 170, "완성"), 48, bot(960), Color.WHITE);
                String bottom = x.mark() ? CREDIT : x.cta().isBlank() ? x.dish() : x.cta();
                Fit line = c.fit(BOLD, bottom, 32, 20, 624, 1);
                c.left(line.lines().get(0), 48, bot(1150), Color.WHITE);
            }
        }
    }

    // =====================================================================================================
    // 3. 네온 야식: 사진을 45 % 어둡게, 흰 글자 둘레에 분홍·하늘색 빛번짐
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
            case COVER -> {
                Fit kicker = c.fit(REATIC, x.hook().isBlank() ? "야식 타임" : x.hook(), 70, 30, 620, 1);
                neonLine(c, kicker.lines().get(0), mid(420) - 40, PINK);
                Fit dish = c.fit(REATIC, x.dish(), 110, 40, 620, 3);
                float top = mid(520) - 40;
                for (int j = 0; j < dish.lines().size(); j++) neonLine(c, dish.lines().get(j), top + j * lineH(dish, 1.12f), CYAN);
                Fit facts = c.fit(BOLD, x.facts(), 38, 24, 620, 1);
                neonLine(c, facts.lines().get(0), top + dish.lines().size() * lineH(dish, 1.12f) + 24, PINK);
            }
            case STEP -> {
                neonLine(c, c.text(REATIC, 140, x.no()), bot(900) + 40, PINK);
                Fit cap = c.fit(BOLD, x.label(), 46, 28, 620, 2);
                float up = (cap.lines().size() - 1) * lineH(cap, 1.2f);
                for (int j = 0; j < cap.lines().size(); j++) neonLine(c, cap.lines().get(j), bot(1070) + 40 - up + j * lineH(cap, 1.2f), CYAN);
            }
            default -> {
                neonLine(c, c.text(REATIC, 160, "완성!"), mid(480), PINK);
                Fit tag = c.fit(BOLD, x.cta().isBlank() ? "오늘도 맛있게" : x.cta(), 44, 26, 620, 2);
                for (int j = 0; j < tag.lines().size(); j++) neonLine(c, tag.lines().get(j), mid(680) + j * lineH(tag, 1.2f), CYAN);
                credit(c, x, bot(1190) + 10, new Color(255, 255, 255, 200), 0);
            }
        }
    }

    // =====================================================================================================
    // 4. 큰 숫자 카운터: 아래 그늘, 오렌지 큰 숫자와 "/ 전체"
    // =====================================================================================================
    private void counter(ShortCanvas c, Kind k, Ctx x) {
        c.rampDown((int) bot(600) + 100, 230);
        switch (k) {
            case COVER -> {
                Fit dish = c.fit(REATIC, x.dish(), 110, 40, 640, 3);
                float lh = lineH(dish, 1.1f);
                stackLeft(c, dish, 40, bot(820) + 20 - (dish.lines().size() - 1) * lh, 1.1f, Color.WHITE, 0, Color.BLACK);
                Fit sub = c.fit(BOLD, x.hook().isBlank() ? x.n() + "단계로 정리한 레시피" : x.hook(), 38, 24, 632, 2);
                stackLeft(c, sub, 44, bot(960) + 20, 1.2f, ORANGE, 0, Color.BLACK);
                Fit facts = c.fit(BOLD, x.hook().isBlank() ? x.shoot() : x.facts(), 30, 20, 632, 1);
                c.left(facts.lines().get(0), 44, bot(960) + 20 + sub.lines().size() * lineH(sub, 1.2f) + 10, new Color(255, 255, 255, 220));
            }
            case STEP -> {
                // 숫자 한 자리는 320 px. 자리가 늘어도 "/ 전체"까지 오른쪽 여백 안에 들어오게 줄인다.
                float px = 320;
                Text num = c.text(NARROW, px, String.valueOf(x.i() + 1)), tot = c.text(NARROW, 70, "/ " + x.n());
                while (px > 120 && 30 + num.width() - 50 * px / 320 + tot.width() > W - 48) {
                    px -= 10;
                    num = c.text(NARROW, px, String.valueOf(x.i() + 1));
                }
                float numBase = c.base(num, bot(760) + 20 + (320 - px) * 0.88f);
                c.draw(num, 30, numBase, ORANGE, 0, Color.BLACK);
                c.draw(tot, (float) (30 + num.width() - 50 * px / 320), numBase, Color.WHITE, 0, Color.BLACK);
                Fit cap = c.fit(BOLD, x.label(), 46, 28, 632, 2);
                stackLeft(c, cap, 44, bot(1110) + 20 - (cap.lines().size() - 1) * lineH(cap, 1.2f), 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(WIDE, 84, "DONE"), 40, bot(860) + 20, ORANGE);
                Fit dish = c.fit(BOLD, x.dish() + " 완성!", 48, 28, 632, 2);
                float top = bot(1020) + 20;
                stackLeft(c, dish, 44, top, 1.2f, Color.WHITE, 0, Color.BLACK);
                float below = top + dish.lines().size() * lineH(dish, 1.2f) + 12;
                // the closing line only when it fits above the small credit at the bottom (a two-line name leaves no room)
                if (!x.cta().isBlank() && below + 36 * 1.2f <= (x.mark() ? bot(1190) + 30 : bot(1240) + 30)) {
                    Fit cta = c.fit(BOLD, x.cta(), 36, 22, 632, 1);
                    c.left(cta.lines().get(0), 44, below, ORANGE);
                }
                if (x.mark()) c.left(c.text(BOLD, 24, CREDIT), 44, bot(1196) + 20, new Color(255, 255, 255, 200));
            }
        }
    }

    // =====================================================================================================
    // 5. 스티커 라벨: 기울어진 둥근 스티커
    // =====================================================================================================
    private void sticker(ShortCanvas c, Kind k, Ctx x) {
        switch (k) {
            case COVER -> {
                c.sticker(c.fit(REATIC, x.dish(), 90, 34, 560, 3), STICKER_YELLOW, DARK, 5, W / 2.0, 290);
                c.sticker(c.fit(REATIC, x.hook().isBlank() ? "촬영 " + x.minutes() + "분!" : x.hook(), 54, 28, 500, 1), STICKER_PINK, Color.WHITE, -7, W / 2.0 + 140, 470);
                c.sticker(c.fit(REATIC, x.n() + "단계", 44, 28, 300, 1), STICKER_GREEN, DARK, -6, 170, 600);
            }
            case STEP -> {
                c.sticker(c.fit(REATIC, "STEP " + (x.i() + 1), 48, 30, 440, 1), STICKER_GREEN, DARK, -6, 190, bot(930) + 30);
                c.sticker(c.fit(BOLD, x.label(), 44, 26, 560, 2), Color.WHITE, DARK, 2, W / 2.0, bot(1060) + 30);
            }
            default -> {
                c.sticker(c.fit(REATIC, "완성!", 130, 60, 560, 1), STICKER_YELLOW, DARK, -5, W / 2.0, mid(560));
                c.sticker(c.fit(BOLD, x.cta().isBlank() ? "저장하고 따라 해요" : x.cta(), 40, 24, 560, 2), Color.WHITE, DARK, 4, W / 2.0, mid(760));
                credit(c, x, bot(1190) + 10, Color.WHITE, 3);
            }
        }
    }

    // =====================================================================================================
    // 6. 폴라로이드: 크림 종이 위의 인쇄 사진(사진 칸 600x600). 단계 이름은 사진 아래 종이 가장자리 안에 쓴다
    // =====================================================================================================
    /** 인쇄 사진의 종이 가장자리: 40,72 ~ 680,872 */
    private static final int PRINT_X = 40, PRINT_Y = 72, PRINT_W = 640, PRINT_H = 800;

    private void polaroid(ShortCanvas c, Kind k, Ctx x) {
        // 종이 가장자리 2 px (사진 칸 둘레는 바탕 사진이 이미 그려져 있다)
        c.rect(PAPER_EDGE, PRINT_X, PRINT_Y, PRINT_W + 1, 2); c.rect(PAPER_EDGE, PRINT_X, PRINT_Y + PRINT_H - 1, PRINT_W + 1, 2);
        c.rect(PAPER_EDGE, PRINT_X, PRINT_Y, 2, PRINT_H + 1); c.rect(PAPER_EDGE, PRINT_X + PRINT_W - 1, PRINT_Y, 2, PRINT_H + 1);
        String head = x.mark() ? "COOKING TABLE" : ShortLooks.dotted(x.f().date());
        if (!head.isEmpty()) c.left(c.text(NARROW, 30, head), 60, 28, RUST);
        int lip = PHOTO.y() + PHOTO.h();   // 사진 칸 아래 종이: 692..872
        switch (k) {
            case COVER -> {
                // the lip is 180 px: the name (at most two lines), the person's intro line when there is one, and always the step count
                boolean hook = !x.hook().isBlank();
                Fit dish = c.fit(REATIC, x.dish(), hook ? 64 : 84, 30, 600, 2, hook ? 72 : 108, 1.1f);
                float top = lip + 14, bottom = top + dish.lines().size() * lineH(dish, 1.1f) + 6;
                stackCenter(c, dish, top, 1.1f, COCOA, 0, Color.BLACK);
                Fit sub = c.fit(BOLD, hook ? x.hook() : x.facts(), 30, 20, 600, 1);
                c.center(sub.lines().get(0), bottom, MUTED);
                if (hook) {
                    Fit facts = c.fit(BOLD, x.facts(), 26, 18, 600, 1);
                    c.center(facts.lines().get(0), bottom + 36, MUTED);
                }
            }
            case STEP -> {
                c.center(c.text(NARROW, 40, "STEP " + x.no() + " / " + String.format("%02d", x.n())), lip + 12, RUST);
                Fit cap = c.fit(BOLD, x.label(), 40, 24, 580, 2);
                stackCenter(c, cap, lip + 66, 1.2f, COCOA, 0, Color.BLACK);
            }
            default -> {
                c.center(c.text(REATIC, 100, "완성!"), lip + 8, RUST);
                Fit dish = c.fit(BOLD, x.dish(), 36, 22, 580, 1);
                c.center(dish.lines().get(0), lip + 126, COCOA);
            }
        }
    }

    // =====================================================================================================
    // 7. 진행 타임라인: 아래 그늘, 선 위 진행 점(점 수 = 단계 수), 단계에 닿을 때마다 채워진다
    // =====================================================================================================
    /** 진행 점의 자리: 선은 아래에서 80 위, 가로 60..660 */
    static Dots timelineDots(int n) { return ShortCanvas.dots(n, 60, 660, (int) bot(1200) + 20); }

    private void timeline(ShortCanvas c, Kind k, Ctx x) {
        float lineY = bot(1199) + 20;
        c.rampDown((int) bot(800) + 20, 210);
        c.rect(Color.WHITE, 60, lineY, 600, 4);
        c.dots(timelineDots(x.n()), x.filled(k), ORANGE, OFF_DOT, Color.WHITE);
        float shift = 20;
        switch (k) {
            case COVER -> {
                Fit dish = c.fit(REATIC, x.dish(), 100, 40, 600, 3);
                float top = bot(960) + shift - (dish.lines().size() - 1) * lineH(dish, 1.1f);
                stackLeft(c, dish, 60, top, 1.1f, Color.WHITE, 0, Color.BLACK);
                if (!x.hook().isBlank()) {
                    Fit hook = c.fit(BOLD, x.hook(), 32, 22, 600, 1);
                    c.left(hook.lines().get(0), 62, top - 52, Color.WHITE);
                }
                Fit sub = c.fit(NARROW, x.facts(), 36, 22, 596, 1);
                c.left(sub.lines().get(0), 64, bot(1090) + shift, ORANGE);
            }
            case STEP -> {
                Fit cap = c.fit(BOLD, x.label(), 50, 30, 600, 2);
                float lh = lineH(cap, 1.2f), up = (cap.lines().size() - 1) * lh;
                String clock = x.clock();
                c.left(c.text(NARROW, 40, (x.i() + 1) + "단계" + (clock.isEmpty() ? "" : "  ·  " + clock)), 60, bot(990) + shift - up, ORANGE);
                stackLeft(c, cap, 60, bot(1060) + shift - up, 1.2f, Color.WHITE, 0, Color.BLACK);
            }
            default -> {
                c.left(c.text(REATIC, 130, "완성!"), 60, bot(980) + shift, ORANGE);
                Fit stat = c.fit(BOLD, x.shoot() + " · " + x.n() + "단계" + (x.mark() ? " · 쿠킹테이블" : ""), 38, 22, 596, 1);
                c.left(stat.lines().get(0), 64, bot(1120) + shift, Color.WHITE);
            }
        }
    }

    // =====================================================================================================
    // 8. 와이드 스트레치: 위아래 부드러운 그늘, 노란 가는 줄 두 개 사이의 넓은 제목
    // =====================================================================================================
    private void wide(ShortCanvas c, Kind k, Ctx x) {
        c.rampUp(320, 170);
        c.rampDown((int) bot(900) + 40, 170);
        switch (k) {
            case COVER -> {
                rules(c, 70, 168);
                wideIntroTitle(c, c.fit(WIDE, x.dish(), 48, 20, 594, 3, 84, 1.15f), 70, 168, Color.WHITE);
                Fit sub = c.fit(BOLD, x.hook().isBlank() ? x.facts() : x.hook(), 36, 22, 600, 1);
                c.center(sub.lines().get(0), 186, YELLOW, 3, DARK);
                if (!x.hook().isBlank()) {
                    Fit facts = c.fit(BOLD, x.facts(), 34, 22, 600, 1);
                    c.center(facts.lines().get(0), bot(1110) + 30, Color.WHITE, 4, DARK);
                }
            }
            case STEP -> {
                rules(c, 70, 168);
                wideTitle(c, c.fit(WIDE, "STEP " + x.no(), 46, 24, 594, 1), 70, 168, 84, YELLOW);
                Fit cap = c.fit(BOLD, x.label(), 48, 28, 600, 2);
                stackCenter(c, cap, bot(1110) + 30 - (cap.lines().size() - 1) * lineH(cap, 1.2f), 1.2f, Color.WHITE, 4, DARK);
            }
            default -> {
                rules(c, 60, 186);
                wideTitle(c, c.fit(WIDE, "완성", 80, 40, 594, 1), 60, 186, 76, YELLOW);
                if (x.mark()) c.center(c.text(NARROW, 44, "COOKING TABLE"), bot(1110) + 30, Color.WHITE, 3, DARK);
                else {
                    Fit dish = c.fit(BOLD, x.dish(), 44, 26, 600, 2);
                    stackCenter(c, dish, bot(1110) + 30 - (dish.lines().size() - 1) * lineH(dish, 1.2f), 1.2f, Color.WHITE, 4, DARK);
                }
            }
        }
    }

    /** 제목 위아래의 노란 가는 줄(3 px, 좌우 60 px 여백) */
    private static void rules(ShortCanvas c, int y0, int y1) {
        c.rect(YELLOW, 60, y0 - 1, W - 120, 3); c.rect(YELLOW, 60, y1 - 1, W - 120, 3);
    }

    /** 표지의 요리 이름: 몇 줄이든 실제로 그려지는 글자 덩어리를 노란 줄 y0 과 y1 사이 세로 한가운데에 놓는다(ShortLooks.wideIntroTitle 과 같다) */
    private static void wideIntroTitle(ShortCanvas c, Fit f, int y0, int y1, Color fill) {
        List<Text> lines = f.lines();
        float lh = lineH(f, 1.15f);
        double top = Double.MAX_VALUE, bottom = -Double.MAX_VALUE;
        for (int j = 0; j < lines.size(); j++) {
            Text t = lines.get(j);
            if (t.isEmpty()) continue;
            Rectangle2D b = t.outline(0, c.base(t, j * lh)).getBounds2D();
            top = Math.min(top, b.getMinY()); bottom = Math.max(bottom, b.getMaxY());
        }
        if (top > bottom) return;
        float first = (float) ((y0 + y1) / 2.0 - (top + bottom) / 2);
        for (int j = 0; j < lines.size(); j++) c.center(lines.get(j), first + j * lh, fill, 3, DARK);
    }

    /** 줄 사이에 넣는 넓은 제목(단계·마무리 카드): 한 줄이면 시안의 자리(top)에, 두 줄이면 줄 사이 가운데에 */
    private static void wideTitle(ShortCanvas c, Fit f, int y0, int y1, float top, Color fill) {
        if (f.lines().size() == 1) { c.center(f.lines().get(0), top, fill, 3, DARK); return; }
        float lh = lineH(f, 1.15f), block = f.lines().size() * lh, first = (y0 + y1) / 2f - block / 2f;
        for (int j = 0; j < f.lines().size(); j++) c.center(f.lines().get(j), first + j * lh, fill, 3, DARK);
    }

    // =====================================================================================================
    // 그림 → JPEG (인스타그램은 JPEG 만 받는다)
    // =====================================================================================================
    /**
     * JPEG 로 굽는다. 글자 가장자리의 색(노란 글자·분홍 빛)이 번지지 않도록 색을 줄이지 않고(4:4:4) 품질 quality(0..1)로 쓴다.
     * 기본 쓰기 도구는 색을 가로세로 절반으로 줄이는(4:2:0) 값이라 사진은 괜찮지만 글자 둘레가 탁해진다.
     */
    static byte[] jpeg(BufferedImage rgb, float quality) throws IOException {
        ImageWriter w = ImageIO.getImageWritersByFormatName("jpeg").next();
        try {
            ImageWriteParam p = w.getDefaultWriteParam();
            p.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
            p.setCompressionQuality(quality);
            IIOMetadata md = w.getDefaultImageMetadata(ImageTypeSpecifier.createFromRenderedImage(rgb), p);
            String format = "javax_imageio_jpeg_image_1.0";
            var root = (IIOMetadataNode) md.getAsTree(format);
            NodeList comps = root.getElementsByTagName("componentSpec");
            for (int i = 0; i < comps.getLength(); i++) {
                var el = (IIOMetadataNode) comps.item(i);
                el.setAttribute("HsamplingFactor", "1");
                el.setAttribute("VsamplingFactor", "1");
            }
            md.setFromTree(format, root);
            var out = new ByteArrayOutputStream(256 << 10);
            try (var ios = new MemoryCacheImageOutputStream(out)) {
                w.setOutput(ios);
                w.write(null, new IIOImage(rgb, null, md), p);
            }
            return out.toByteArray();
        } finally {
            w.dispose();
        }
    }
}
