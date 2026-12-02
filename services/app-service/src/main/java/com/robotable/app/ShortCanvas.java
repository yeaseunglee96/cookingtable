package com.robotable.app;

import java.awt.AlphaComposite;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.GradientPaint;
import java.awt.Graphics2D;
import java.awt.Paint;
import java.awt.RenderingHints;
import java.awt.Shape;
import java.awt.geom.AffineTransform;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Rectangle2D;
import java.awt.geom.RoundRectangle2D;
import java.awt.image.BufferedImage;
import java.util.ArrayList;
import java.util.List;

import com.robotable.app.ShortFonts.Face;
import com.robotable.app.ShortFonts.Run;
import com.robotable.app.ShortFonts.Text;

/**
 * 카드 한 장(720x1280, 투명)을 그리는 도구 모음 (S15P31E109-747). 디자인(ShortLooks)은 이 도구로 시안의 좌표를 그대로 옮긴다.
 * 글자는 {@link ShortFonts} 로 만들고, 폭에 맞춰 줄이거나 줄바꿈하며({@link #fit}), 그린 글자의 자리를 {@code ink} 에 알려 준다
 * (시험이 "모든 글자가 화면 안에 들어갔는가"를 그림이 아니라 자리로 확인한다).
 *
 * <p>S15P31E109-870: 인스타그램 카드(CardLooks)는 같은 도구를 다른 크기로 쓴다. 좌표는 늘 그림 크기 {@code w x h}(논리 단위)로 적고,
 * 실제 그림은 {@code scale} 배 크기(카드는 720x900 을 1.5 배 = 1080x1350)다. 글자는 윤곽선이라 키워도 또렷하다.
 * 크기를 주지 않으면 예전과 똑같이 720x1280, 배율 1 이다: 숏폼 카드 8가지 x 1·3·8·20단계의 화소 해시가 이 변경 전과 같음을 확인했고,
 * ShortCanvasSizeTest 가 새 인자의 뜻(카드 크기·배율·가운데 맞춤·그늘·스티커)을 지킨다.
 */
final class ShortCanvas {
    static final int W = ShortRender.W, H = ShortRender.H;

    final BufferedImage im;
    final Graphics2D g;
    final ShortFonts fonts;
    /** 그리는 좌표의 크기(논리 단위). 숏폼 720x1280, 카드 720x900 */
    final int w, h;
    /** 논리 단위 하나가 실제 그림에서 몇 칸인가 (숏폼 1, 카드 1.5) */
    final double scale;
    private final List<Rectangle2D> ink;   // null: 아무도 보지 않는다

    ShortCanvas(ShortFonts fonts, List<Rectangle2D> ink) { this(fonts, ink, W, H, 1.0); }

    ShortCanvas(ShortFonts fonts, List<Rectangle2D> ink, int w, int h, double scale) {
        this.fonts = fonts; this.ink = ink; this.w = w; this.h = h; this.scale = scale;
        this.im = new BufferedImage((int) Math.round(w * scale), (int) Math.round(h * scale), BufferedImage.TYPE_INT_ARGB);
        this.g = im.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_FRACTIONALMETRICS, RenderingHints.VALUE_FRACTIONALMETRICS_ON);
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        g.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
        g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
        if (scale != 1.0) g.scale(scale, scale);
    }

    BufferedImage done() { g.dispose(); return im; }

    // ---------- 면 ----------
    static Color rgb(int hex) { return new Color(hex); }
    static Color alpha(Color c, int a) { return new Color(c.getRed(), c.getGreen(), c.getBlue(), a); }

    void rect(Paint c, double x, double y, double w, double h) { g.setPaint(c); g.fill(new Rectangle2D.Double(x, y, w, h)); }
    void round(Paint c, double x, double y, double w, double h, double radius) { g.setPaint(c); g.fill(new RoundRectangle2D.Double(x, y, w, h, radius * 2, radius * 2)); }

    /** 전체를 a(0..1)만큼 어둡게: 시안의 Brightness(1 - a) */
    void dim(double a) { rect(new Color(0, 0, 0, (int) Math.round(255 * a)), 0, 0, w, h); }

    /** y0 에서 투명, 아래로 갈수록 짙어져 맨 아래에서 alpha(0..255)인 검은 막: 시안의 grad() */
    void rampDown(int y0, int alpha) {
        g.setPaint(new GradientPaint(0, y0, new Color(0, 0, 0, 0), 0, h, new Color(0, 0, 0, alpha)));
        g.fillRect(0, y0, w, h - y0);
    }

    /** 맨 위에서 alpha, y1 에서 투명인 검은 막 */
    void rampUp(int y1, int alpha) {
        g.setPaint(new GradientPaint(0, 0, new Color(0, 0, 0, alpha), 0, y1, new Color(0, 0, 0, 0)));
        g.fillRect(0, 0, w, y1);
    }

    /** 사각형 자리를 뚫어 아래 영상이 보이게 한다 */
    void hole(double x, double y, double w, double h) {
        var old = g.getComposite();
        g.setComposite(AlphaComposite.Clear);
        g.fill(new Rectangle2D.Double(x, y, w, h));
        g.setComposite(old);
    }

    // ---------- 글자 ----------
    Text text(Face f, float px, String s) { return fonts.text(f, px, s); }

    /** 글자 위쪽 기준 y(top) → 기준선 */
    float base(Text t, float top) { return top + fonts.ascent(t.face, t.px); }

    /** 기준선 (x, baseline) 에 글자를 그린다: 테두리(stroke px, 바깥으로) 뒤 채우기. 그린 자리는 ink 에 남긴다. */
    void draw(Text t, float x, float baseline, Paint fill, float stroke, Color ring) {
        Shape sh = t.outline(x, baseline);
        paint(sh, fill, stroke, ring);
        note(sh.getBounds2D(), stroke);
    }

    void paint(Shape sh, Paint fill, float stroke, Color ring) {
        if (stroke > 0) {
            g.setStroke(new BasicStroke(stroke * 2, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
            g.setPaint(ring); g.draw(sh);
        }
        g.setPaint(fill); g.fill(sh);
    }

    void note(Rectangle2D b, float stroke) {
        if (ink != null) ink.add(new Rectangle2D.Double(b.getX() - stroke, b.getY() - stroke, b.getWidth() + 2 * stroke, b.getHeight() + 2 * stroke));
    }

    /** 가운데 맞춘 글자(시안의 ctext): 위쪽 기준 top */
    void center(Text t, float top, Paint fill, float stroke, Color ring) { draw(t, (float) ((w - t.width()) / 2), base(t, top), fill, stroke, ring); }
    void center(Text t, float top, Paint fill) { center(t, top, fill, 0, Color.BLACK); }

    /** 왼쪽 x, 위쪽 기준 top 인 글자 */
    void left(Text t, float x, float top, Paint fill) { draw(t, x, base(t, top), fill, 0, Color.BLACK); }
    void left(Text t, float x, float top, Paint fill, float stroke, Color ring) { draw(t, x, base(t, top), fill, stroke, ring); }

    /** 오른쪽 끝 right 에 맞춘 글자 */
    void right(Text t, float right, float top, Paint fill) { draw(t, (float) (right - t.width()), base(t, top), fill, 0, Color.BLACK); }

    // ---------- 폭에 맞추기 ----------
    /** 한 줄 글자들과 고른 크기 */
    record Fit(float px, List<Text> lines) {
        double widest() { return lines.stream().mapToDouble(Text::width).max().orElse(0); }
    }

    /**
     * s 를 폭 maxW 안에 넣는다. 먼저 한 줄로 maxPx 의 80 % 까지 줄여 보고(조금 줄여 한 줄이 되면 그게 더 보기 좋다),
     * 안 되면 maxLines 줄까지 허용해 maxPx 에서 minPx 까지 줄인다. 띄어쓰기에서 줄을 바꾸고(한 글자 낱말은 앞말에 붙인다),
     * 낱말 하나가 폭보다 길면 글자 사이에서 끊는다. minPx 에서도 안 들어가면 마지막 줄을 "…"으로 줄인다.
     */
    Fit fit(Face face, String s, float maxPx, float minPx, float maxW, int maxLines) { return fit(face, s, maxPx, minPx, maxW, maxLines, 0, 1); }

    /** 위와 같고, 줄이 여럿이면 글 덩어리 높이(줄 수 x 글자 크기 x lineFactor)가 maxBlockH 를 넘지 않게 글자를 더 줄인다(0 이면 제한 없음) */
    Fit fit(Face face, String s, float maxPx, float minPx, float maxW, int maxLines, float maxBlockH, float lineFactor) {
        String text = s == null ? "" : s.strip();
        float onePx = Math.max(minPx, (float) Math.floor(maxPx * 0.8f));
        for (float px = maxPx; px >= onePx - 0.01f; px -= 2) {
            List<Text> one = wrap(face, px, text, maxW);
            if (one.size() <= 1) return new Fit(px, one.isEmpty() ? List.of(fonts.text(face, px, "")) : one);
        }
        for (float px = maxPx; px >= minPx - 0.01f; px -= 2) {
            List<Text> ls = wrap(face, px, text, maxW);
            if (ls.size() <= maxLines && (maxBlockH <= 0 || ls.size() * px * lineFactor <= maxBlockH)) return new Fit(px, ls.isEmpty() ? List.of(fonts.text(face, px, "")) : ls);
        }
        List<Text> ls = wrap(face, minPx, text, maxW);
        List<Text> kept = new ArrayList<>(ls.subList(0, Math.min(maxLines, ls.size())));
        if (ls.size() > maxLines) {
            // the last line gives up letters until it and its "…" fit; what was left unsaid is only ever the end of the name
            StringBuilder tail = new StringBuilder();
            for (Run r : kept.get(kept.size() - 1).runs) tail.append(r.text());
            String t = tail.toString();
            while (t.length() > 1 && fonts.width(face, minPx, t + "…") > maxW) t = t.substring(0, t.length() - 1);
            kept.set(kept.size() - 1, fonts.text(face, minPx, t + "…"));
        }
        return new Fit(minPx, kept);
    }

    private List<Text> wrap(Face face, float px, String text, float maxW) {
        List<Text> out = new ArrayList<>();
        String line = "";
        for (String w : ShortRender.words(text)) {
            String t = line.isEmpty() ? w : line + " " + w;
            if (fonts.width(face, px, t) <= maxW) { line = t; continue; }
            if (!line.isEmpty()) { out.add(fonts.text(face, px, line)); line = ""; }
            // a word that is longer than a whole line: broken between letters
            if (fonts.width(face, px, w) > maxW) {
                StringBuilder part = new StringBuilder();
                for (int i = 0; i < w.length(); ) {
                    int cp = w.codePointAt(i); i += Character.charCount(cp);
                    if (part.length() > 0 && fonts.width(face, px, part.toString() + new String(Character.toChars(cp))) > maxW) { out.add(fonts.text(face, px, part.toString())); part.setLength(0); }
                    part.appendCodePoint(cp);
                }
                line = part.toString();
            } else line = w;
        }
        if (!line.isEmpty()) out.add(fonts.text(face, px, line));
        return out;
    }

    // ---------- 빛번짐(네온) ----------
    /** 빛 흉내 내기의 값. 아래 glow() 설명 참조: 시안의 더하기에 가장 가깝도록 시안 세 장에서 맞춘 값(평균 오차 7.8/255) */
    static final double GLOW_K = 1.1, GLOW_BASE = 80;

    /**
     * 모양 둘레에 번지는 빛: 모양을 표준편차 sigma 로 흐려 짙기 c(0..1)를 얻는다. 시안은 흐린 색 글자를 영상에 "더했다"(결과 = 바탕 + 색 x c, 밝아진다).
     * 카드는 영상 위에 겹쳐 얹는 투명 그림이라 더할 수 없어서, 겹치기(결과 = 바탕 + 투명도 x (색 - 바탕))로 가장 가깝게 흉내 낸다:
     * 투명도 = c x GLOW_K x gain, 색 = GLOW_BASE + 빛색 / GLOW_K (조금 밝은 빛색). 중간 밝기(약 80) 바탕에서 더하기와 같고, 어두운 바탕에서는
     * 조금 더 밝게, 밝은 바탕에서는 조금 어둡게 나온다.
     */
    void glow(Shape shape, Color color, double sigma, double gain) {
        int pad = (int) Math.ceil(sigma * 3) + 2;
        Rectangle2D b = shape.getBounds2D();
        int x0 = Math.max(0, (int) Math.floor(b.getX()) - pad), y0 = Math.max(0, (int) Math.floor(b.getY()) - pad);
        int x1 = Math.min(this.w, (int) Math.ceil(b.getMaxX()) + pad), y1 = Math.min(this.h, (int) Math.ceil(b.getMaxY()) + pad);
        int w = x1 - x0, h = y1 - y0;
        if (w <= 0 || h <= 0) return;
        BufferedImage mask = new BufferedImage(w, h, BufferedImage.TYPE_BYTE_GRAY);
        Graphics2D mg = mask.createGraphics();
        mg.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        mg.setColor(Color.WHITE);
        mg.fill(AffineTransform.getTranslateInstance(-x0, -y0).createTransformedShape(shape));
        mg.dispose();
        byte[] px = ((java.awt.image.DataBufferByte) mask.getRaster().getDataBuffer()).getData();
        float[] a = new float[w * h];
        for (int i = 0; i < a.length; i++) a[i] = (px[i] & 255) / 255f;
        blur(a, w, h, sigma);
        int lift = (Math.min(255, (int) Math.round(GLOW_BASE + color.getRed() / GLOW_K)) << 16)
                 | (Math.min(255, (int) Math.round(GLOW_BASE + color.getGreen() / GLOW_K)) << 8)
                 | Math.min(255, (int) Math.round(GLOW_BASE + color.getBlue() / GLOW_K));
        int[] argb = new int[w * h];
        for (int i = 0; i < argb.length; i++) argb[i] = Math.min(255, Math.round(a[i] * (float) (GLOW_K * gain) * 255f)) << 24 | lift;
        BufferedImage layer = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        layer.setRGB(0, 0, w, h, argb, 0, w);
        g.drawImage(layer, x0, y0, null);
    }

    /** 가우시안 흐리기(가로 한 번, 세로 한 번) */
    static void blur(float[] a, int w, int h, double sigma) {
        int r = (int) Math.ceil(sigma * 3);
        float[] k = new float[2 * r + 1];
        float sum = 0;
        for (int i = -r; i <= r; i++) sum += k[i + r] = (float) Math.exp(-(i * (double) i) / (2 * sigma * sigma));
        for (int i = 0; i < k.length; i++) k[i] /= sum;
        float[] t = new float[a.length];
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            float s = 0;
            for (int i = -r; i <= r; i++) { int xx = x + i; if (xx >= 0 && xx < w) s += a[y * w + xx] * k[i + r]; }
            t[y * w + x] = s;
        }
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            float s = 0;
            for (int i = -r; i <= r; i++) { int yy = y + i; if (yy >= 0 && yy < h) s += t[yy * w + x] * k[i + r]; }
            a[y * w + x] = s;
        }
    }

    // ---------- 스티커 ----------
    /**
     * 모서리가 둥근 스티커(검은 테두리 5 px)에 글자를 넣고 각도 angle(도, 시안의 PIL 과 같이 반시계 방향이 +)만큼 기울여 가운데 (cx, cy)에 놓는다.
     * 크기: 가로 = 글자 폭 + 60, 세로 = 글자 크기 + 50 (+ 두 번째 줄부터 줄 간격). 기울인 모습이 화면 양쪽 28 px 여백을 넘으면 안쪽으로 민다.
     */
    void sticker(Fit fit, Color bg, Color fg, double angle, double cx, double cy) {
        double lineH = fit.px() * 1.2, tw = fit.widest() + 60, th = fit.px() + 50 + (fit.lines().size() - 1) * lineH;
        AffineTransform tx = stickerAt(cx, cy, angle, tw, th);
        Rectangle2D b = tx.createTransformedShape(new Rectangle2D.Double(0, 0, tw, th)).getBounds2D();
        double dx = b.getMinX() < 28 ? 28 - b.getMinX() : b.getMaxX() > w - 28 ? (w - 28) - b.getMaxX() : 0;
        if (dx != 0) { tx = stickerAt(cx + dx, cy, angle, tw, th); b = tx.createTransformedShape(new Rectangle2D.Double(0, 0, tw, th)).getBounds2D(); }
        var old = g.getTransform();
        g.transform(tx);
        g.setPaint(Color.BLACK); g.fill(new RoundRectangle2D.Double(0, 0, tw, th, 44, 44));
        g.setPaint(bg); g.fill(new RoundRectangle2D.Double(5, 5, tw - 10, th - 10, 34, 34));
        for (int i = 0; i < fit.lines().size(); i++) {
            Text t = fit.lines().get(i);
            paint(t.outline((float) ((tw - t.width()) / 2), base(t, (float) (18 + i * lineH))), fg, 0, Color.BLACK);
        }
        g.setTransform(old);
        note(b, 0);
    }

    private static AffineTransform stickerAt(double cx, double cy, double angle, double tw, double th) {
        AffineTransform tx = new AffineTransform();
        tx.translate(cx, cy); tx.rotate(-Math.toRadians(angle)); tx.translate(-tw / 2, -th / 2);
        return tx;
    }

    // ---------- 진행 점 ----------
    /** 점의 자리: 가운데 x 들, 한가운데 y, 바깥 반지름 r */
    record Dots(float[] x, float y, float r) {
        int count() { return x.length; }
        float ring() { return Math.min(3f, Math.max(1.2f, r * 0.27f)); }
    }

    /**
     * 점 n 개를 left..right 안에(점의 바깥 가장자리 기준) 고르게 놓는다. 점 사이가 지름의 0.35배(=반지름 2.7배 간격) 아래로
     * 좁아지지 않게 크기를 줄인다: 10개는 시안의 반지름 11 px, 20개도 11 px, 40개는 5 px. 하나면 가운데에 한 개.
     */
    static Dots dots(int n, float left, float right, float y) {
        float r = 11f;
        if (n > 1) r = Math.max(2.5f, Math.min(r, (right - left) / (2f + 2.7f * (n - 1))));
        float[] xs = new float[n];
        if (n == 1) xs[0] = (left + right) / 2;
        else for (int i = 0; i < n; i++) xs[i] = left + r + i * (right - left - 2 * r) / (n - 1);
        return new Dots(xs, y, r);
    }

    /** 앞의 filled 개는 on, 나머지는 off 색으로 채우고 흰 테두리를 두른 점 */
    void dots(Dots d, int filled, Color on, Color off, Color ring) {
        for (int i = 0; i < d.count(); i++) {
            g.setPaint(ring); g.fill(new Ellipse2D.Float(d.x()[i] - d.r(), d.y() - d.r(), 2 * d.r(), 2 * d.r()));
            float in = d.r() - d.ring();
            g.setPaint(i < filled ? on : off); g.fill(new Ellipse2D.Float(d.x()[i] - in, d.y() - in, 2 * in, 2 * in));
        }
    }
}
