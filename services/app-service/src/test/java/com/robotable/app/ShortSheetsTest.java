package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.GradientPaint;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.Ellipse2D;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;

import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortFonts.Face;
import com.robotable.app.ShortRender.Look;

/**
 * S15P31E109-747: 눈으로 보는 도구(평소에는 건너뛴다). 승인된 시안(C:\qa_vid\preview\mock.py)과 같은 요리·같은 단계·같은 배경 프레임으로
 * 서버가 그린 카드를 시안과 같은 판으로 내보낸다.
 * <pre>
 * -DshortSheets=&lt;폴더&gt;  [-DshortFrames=&lt;f30.png f120.png f250.png f520.png 가 있는 폴더&gt;]
 *     시안N_이름.png (세 장씩 반으로 줄인 판), 시안_전체.png, cards/&lt;look&gt;_&lt;in|st|end&gt;.png (720x1280 그대로),
 *     진행점_단계수별.png (진행 타임라인의 점이 단계 1~20개일 때 아래쪽 모습)
 *     frames 를 안 주면 코드로 그린 가짜 팬 사진을 바탕으로 쓴다.
 * -DshortThumbs=&lt;폴더&gt;
 *     앱 스타일 고르기 화면의 미리보기: &lt;look&gt;.jpg 144x256, 단계 카드 + 가짜 팬 사진(실제 영상 장면이 아니다)
 * </pre>
 */
class ShortSheetsTest {
    static final String DISH = "크림 리조또", STEP = "새우 베이컨 버섯 볶기";
    static final int N = 10, IDX = 2, MIN = 10;
    static final String[] NAMES = {"레트로예능", "매거진커버", "네온야식", "큰숫자카운터", "스티커라벨", "폴라로이드", "진행타임라인", "와이드스트레치"};
    /** 시안이 카드 종류(첫 장면·단계·마무리)마다 고른 배경 프레임 */
    static final int[][] FRAME = {{30, 250, 520}, {120, 250, 520}, {30, 250, 520}, {120, 250, 520}, {30, 250, 520}, {120, 250, 520}, {30, 250, 520}, {120, 250, 520}};

    static List<String> labels() {
        List<String> out = new ArrayList<>();
        for (int i = 0; i < N; i++) out.add(i == IDX ? STEP : "단계 " + (i + 1));
        return out;
    }

    static Facts facts() {
        List<Integer> at = new ArrayList<>();
        for (int i = 0; i < N; i++) at.add(i == IDX ? 93 : i * 40);
        return new Facts("", "", "2026-11-13", at);
    }

    /** 카드 한 장을 영상 장면 위에 얹은 모습(영상 칸이 있으면 그 칸에 장면을 맞춰 넣는다) */
    static BufferedImage over(BufferedImage frame, BufferedImage card, Look look) {
        var im = new BufferedImage(720, 1280, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = im.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        var box = look.area();
        double s = Math.max((double) box.w() / frame.getWidth(), (double) box.h() / frame.getHeight());
        int dw = (int) Math.round(frame.getWidth() * s), dh = (int) Math.round(frame.getHeight() * s);
        g.setClip(box.x(), box.y(), box.w(), box.h());
        g.drawImage(frame, box.x() + (box.w() - dw) / 2, box.y() + (box.h() - dh) / 2, dw, dh, null);
        g.setClip(null);
        g.drawImage(card, 0, 0, null);
        g.dispose();
        return im;
    }

    // ---------- 가짜 팬 사진(저작물 아님, 코드로 그린다) ----------
    /** 부엌 조리대 위 프라이팬: 0 기름만, 1 재료, 2 크림 소스, 3 완성(주걱) */
    static BufferedImage pan(int variant) {
        var im = new BufferedImage(720, 1280, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = im.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setPaint(new GradientPaint(0, 0, new Color(0xB8B8B2), 0, 1280, new Color(0x2A2A2B)));
        g.fillRect(0, 0, 720, 1280);
        g.setColor(new Color(0x77777A)); g.fill(new Ellipse2D.Double(-20, 190, 760, 760));   // rim
        g.setColor(new Color(0x1B1B1C)); g.fill(new Ellipse2D.Double(8, 218, 704, 704));       // pan
        Random r = new Random(747 + variant);
        Color[] foods = {new Color(0xEBA39B), new Color(0xF2C9A0), new Color(0xD7E3B0), new Color(0x8C5C3E), new Color(0xF4EFE2)};
        int blobs = new int[] {0, 70, 160, 120}[variant];
        if (variant >= 2) { g.setColor(new Color(0xE9DEC6)); g.fill(new Ellipse2D.Double(28, 238, 664, 664)); }
        else if (variant == 0) { g.setColor(new Color(0x2B2A29)); g.fill(new Ellipse2D.Double(80, 330, 520, 420)); }
        for (int i = 0; i < blobs; i++) {
            double a = r.nextDouble() * Math.PI * 2, d = Math.sqrt(r.nextDouble()) * 300, s = 22 + r.nextDouble() * 46;
            g.setColor(new Color(foods[r.nextInt(foods.length)].getRGB() & 0xFFFFFF | 0xC8000000, true));
            g.fill(new Ellipse2D.Double(360 + Math.cos(a) * d - s / 2, 570 + Math.sin(a) * d - s / 2, s, s * (0.6 + r.nextDouble() * 0.5)));
        }
        if (variant == 3) { g.setColor(new Color(0xD9D3B8)); g.fillRoundRect(380, 250, 400, 120, 90, 90); }
        g.dispose();
        return im;
    }

    static BufferedImage frame(Path dir, int t, int variantIfMissing) throws Exception {
        if (dir != null && Files.exists(dir.resolve("f" + t + ".png"))) return ImageIO.read(dir.resolve("f" + t + ".png").toFile());
        return pan(variantIfMissing);
    }

    @Test void renderMockupSheets() throws Exception {
        String out = System.getProperty("shortSheets"), frames = System.getProperty("shortFrames");
        Assumptions.assumeTrue(out != null, "set -DshortSheets=<folder> to draw the sheets");
        Path dir = Path.of(out), cards = dir.resolve("cards"), fr = frames == null ? null : Path.of(frames);
        Files.createDirectories(cards);
        var fonts = ShortFonts.shared();
        var looks = new ShortLooks(fonts);
        var labels = labels();
        var facts = facts();
        var boards = new ArrayList<BufferedImage>();
        for (int d = 0; d < Look.KEYS.size(); d++) {
            Look look = Look.of(Look.KEYS.get(d));
            var board = new BufferedImage(720 * 3 + 80, 1280 + 140, BufferedImage.TYPE_INT_RGB);
            Graphics2D g = board.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setColor(Color.WHITE); g.fillRect(0, 0, board.getWidth(), board.getHeight());
            var title = fonts.text(Face.BOLD, 56, NAMES[d]);
            g.setColor(new Color(0x111111)); g.fill(title.outline(20, 30 + fonts.ascent(Face.BOLD, 56)));
            for (int k = 0; k < 3; k++) {
                BufferedImage card = k == 0 ? looks.title(look, DISH, N, MIN, "", labels, facts, true) : k == 1 ? looks.step(look, IDX, labels, MIN, facts, DISH, true) : looks.end(look, DISH, true, "", N, MIN, facts);
                int t = FRAME[d][k];
                BufferedImage im = over(frame(fr, t, t == 30 ? 0 : t == 120 ? 1 : t == 250 ? 2 : 3), card, look);
                ImageIO.write(im, "png", cards.resolve(look.key() + "_" + new String[] {"in", "st", "end"}[k] + ".png").toFile());
                g.drawImage(im, 20 + k * (720 + 20), 120, null);
            }
            g.dispose();
            var half = new BufferedImage(board.getWidth() / 2, board.getHeight() / 2, BufferedImage.TYPE_INT_RGB);
            Graphics2D h = half.createGraphics();
            h.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
            h.drawImage(board, 0, 0, half.getWidth(), half.getHeight(), null);
            h.dispose();
            ImageIO.write(half, "png", dir.resolve("시안" + (d + 1) + "_" + NAMES[d] + ".png").toFile());
            boards.add(half);
        }
        var sheet = new BufferedImage(boards.get(0).getWidth() * 2, boards.get(0).getHeight() * 4, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = sheet.createGraphics();
        g.setColor(Color.WHITE); g.fillRect(0, 0, sheet.getWidth(), sheet.getHeight());
        for (int i = 0; i < boards.size(); i++) g.drawImage(boards.get(i), (i % 2) * boards.get(i).getWidth(), (i / 2) * boards.get(i).getHeight(), null);
        g.dispose();
        ImageIO.write(sheet, "png", dir.resolve("시안_전체.png").toFile());
        assertTrue(Files.exists(dir.resolve("시안_전체.png")));
    }

    /** 진행 타임라인의 점이 단계 수(1~20)만큼 그려지고 단계마다 채워지는 모습: 단계 수별로 가운데 단계 카드의 아래쪽을 쌓는다 */
    @Test void renderDotStrips() throws Exception {
        String out = System.getProperty("shortSheets");
        Assumptions.assumeTrue(out != null, "set -DshortSheets=<folder> to draw the dot strips");
        Path dir = Path.of(out);
        Files.createDirectories(dir);
        var fonts = ShortFonts.shared();
        var looks = new ShortLooks(fonts);
        Look look = Look.of("timeline");
        int[] counts = {1, 2, 3, 5, 8, 10, 13, 16, 20};
        BufferedImage back = pan(1);
        int strip = 90, band = 40, rowH = band + strip;
        var sheet = new BufferedImage(720, 10 + counts.length * (rowH + 8), BufferedImage.TYPE_INT_RGB);
        Graphics2D g = sheet.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setColor(Color.WHITE); g.fillRect(0, 0, sheet.getWidth(), sheet.getHeight());
        int y = 10;
        for (int n : counts) {
            var labels = new ArrayList<String>();
            for (int i = 0; i < n; i++) labels.add("단계 " + (i + 1));
            int at = n / 2;
            BufferedImage im = over(back, looks.step(look, at, labels, MIN, Facts.NONE, DISH, true), look);
            var cap = fonts.text(Face.BOLD, 26, "단계 " + n + "개 · " + (at + 1) + "단계째 → 점 " + (at + 1) + "개가 채워진다");
            g.setColor(new Color(0x111111)); g.fill(cap.outline(24, y + 28));
            g.drawImage(im.getSubimage(0, 1165, 720, strip), 0, y + band, null);
            y += rowH + 8;
        }
        g.dispose();
        ImageIO.write(sheet, "png", dir.resolve("진행점_단계수별.png").toFile());
        assertTrue(Files.exists(dir.resolve("진행점_단계수별.png")));
    }

    @Test void renderStyleThumbnails() throws Exception {
        String out = System.getProperty("shortThumbs");
        Assumptions.assumeTrue(out != null, "set -DshortThumbs=<folder> to draw the style previews");
        Path dir = Path.of(out);
        Files.createDirectories(dir);
        var looks = new ShortLooks(ShortFonts.shared());
        BufferedImage back = pan(2);
        for (String k : Look.KEYS) {
            Look look = Look.of(k);
            BufferedImage im = over(back, looks.step(look, IDX, labels(), MIN, facts(), DISH, true), look);
            var small = new BufferedImage(144, 256, BufferedImage.TYPE_INT_RGB);
            Graphics2D g = small.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
            g.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
            // two halvings look smoother than one big step
            var mid = new BufferedImage(360, 640, BufferedImage.TYPE_INT_RGB);
            Graphics2D m = mid.createGraphics();
            m.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
            m.drawImage(im, 0, 0, 360, 640, null); m.dispose();
            g.drawImage(mid, 0, 0, 144, 256, null); g.dispose();
            ImageWriter w = ImageIO.getImageWritersByFormatName("jpg").next();
            ImageWriteParam p = w.getDefaultWriteParam();
            p.setCompressionMode(ImageWriteParam.MODE_EXPLICIT); p.setCompressionQuality(0.85f);
            try (var os = ImageIO.createImageOutputStream(dir.resolve(k + ".jpg").toFile())) {
                w.setOutput(os); w.write(null, new IIOImage(small, null, null), p);
            } finally { w.dispose(); }
            assertTrue(Files.size(dir.resolve(k + ".jpg")) > 1000);
        }
    }
}
