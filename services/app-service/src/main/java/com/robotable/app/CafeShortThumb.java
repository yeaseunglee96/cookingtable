package com.robotable.app;

import java.awt.AlphaComposite;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Path2D;
import java.awt.geom.RoundRectangle2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.imageio.ImageIO;

/**
 * 카페 글의 숏폼 (S15P31E109-548). The Naver cafe API takes text and photos only, no video, so when the post carries a
 * YouTube short's address (the app puts "🎬 숏폼으로 보기" + the address in, S15P31E109-546) the server draws one photo
 * that looks like a video — a step photo, darkened, with a big red ▶ and "숏폼으로 보기" — puts it near the top of the post
 * and wraps it in a link to the short. If Naver drops the link, the photo and the address line below still say where to go.
 * No React, no network: pure functions, unit tested.
 */
final class CafeShortThumb {
    private CafeShortThumb() {}

    static final int W = 720;
    private static final Pattern SHORT = Pattern.compile("https://(?:www\\.)?(?:youtube\\.com/shorts/|youtu\\.be/)([A-Za-z0-9_-]{6,20})");
    private static final Pattern MARK = Pattern.compile("<img src='#(\\d+)' />");

    /** the first YouTube short address in the post body, or null */
    static String shortUrl(String content) {
        Matcher m = SHORT.matcher(content == null ? "" : content);
        return m.find() ? m.group(0) : null;
    }

    /**
     * The body with the thumbnail as photo #0: every existing photo marker moves one up, and the linked thumbnail goes
     * right after the first paragraph (the post's opening line). Single quotes only: the cafe API refuses straight double quotes.
     */
    static String withThumb(String content, String url, int max) {
        Matcher m = MARK.matcher(content);
        StringBuilder sb = new StringBuilder();
        // a step photo pushed past the cafe's limit by the thumbnail is left out, so its marker goes too
        while (m.find()) { int k = Integer.parseInt(m.group(1)) + 1; m.appendReplacement(sb, k < max ? "<img src='#" + k + "' />" : ""); }
        m.appendTail(sb);
        String body = sb.toString();
        String block = "<p><a href='" + url + "'><img src='#0' /></a></p><p><b>▶ 사진을 누르면 숏폼이 재생돼요</b></p>";
        int end = body.indexOf("</p>");
        return end < 0 ? block + body : body.substring(0, end + 4) + "<p><br></p>" + block + body.substring(end + 4);
    }

    /** a 720-wide JPEG: the photo (or a cream card when there is none) darkened, a red ▶ disc and "숏폼으로 보기" */
    static byte[] draw(byte[] photo) throws Exception {
        BufferedImage src = photo == null ? null : ImageIO.read(new ByteArrayInputStream(photo));
        int h = src == null ? 720 : Math.max(360, Math.min(1280, (int) Math.round(W * (double) src.getHeight() / src.getWidth())));
        BufferedImage out = new BufferedImage(W, h, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = out.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        if (src != null) g.drawImage(src, 0, 0, W, h, null);
        else { g.setColor(new Color(0xFB, 0xF1, 0xE4)); g.fillRect(0, 0, W, h); }
        g.setComposite(AlphaComposite.getInstance(AlphaComposite.SRC_OVER, 0.35f));
        g.setColor(Color.BLACK); g.fillRect(0, 0, W, h);
        g.setComposite(AlphaComposite.SrcOver);
        // the play disc, YouTube red with a white triangle
        int r = 70, cx = W / 2, cy = h / 2 - 20;
        g.setColor(new Color(0xE5, 0x39, 0x35)); g.fill(new Ellipse2D.Double(cx - r, cy - r, 2 * r, 2 * r));
        g.setColor(Color.WHITE); g.setStroke(new BasicStroke(4)); g.draw(new Ellipse2D.Double(cx - r, cy - r, 2 * r, 2 * r));
        Path2D tri = new Path2D.Double(); tri.moveTo(cx - 22, cy - 34); tri.lineTo(cx + 38, cy); tri.lineTo(cx - 22, cy + 34); tri.closePath(); g.fill(tri);
        // the label in a dark pill under the disc
        Font f = font(36f); g.setFont(f);
        String label = "숏폼으로 보기";
        FontMetrics fm = g.getFontMetrics();
        int tw = fm.stringWidth(label), px = 28, ty = cy + r + 30;
        g.setColor(new Color(0, 0, 0, 170)); g.fill(new RoundRectangle2D.Double(cx - tw / 2.0 - px, ty, tw + 2 * px, fm.getHeight() + 16, 40, 40));
        g.setColor(Color.WHITE); g.drawString(label, cx - tw / 2, ty + 8 + fm.getAscent());
        g.dispose();
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        ImageIO.write(out, "jpg", bo);
        return bo.toByteArray();
    }

    private static Font font(float px) {
        try (InputStream in = CafeShortThumb.class.getResourceAsStream("/fonts/Pretendard-Bold.ttf")) {
            if (in != null) return Font.createFont(Font.TRUETYPE_FONT, in).deriveFont(px);
        } catch (Exception ignored) { /* fall back to the system face */ }
        return new Font(Font.SANS_SERIF, Font.BOLD, (int) px);
    }

    /** the photos to send: the thumbnail first, then the step photos, kept within the cafe's limit (the last step photo goes) */
    static <T> List<T> withFirst(T thumb, List<T> photos, int max) {
        java.util.ArrayList<T> all = new java.util.ArrayList<>();
        all.add(thumb); all.addAll(photos);
        return all.size() > max ? all.subList(0, max) : all;
    }
}
