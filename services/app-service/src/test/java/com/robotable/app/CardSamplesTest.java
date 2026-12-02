package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;

import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortRender.Look;

/**
 * S15P31E109-870: 8가지 디자인의 카드뉴스 견본을 PNG 로 저장해 눈으로 확인한다(시험 서버가 그린 그림 그대로). 다음 시스템 속성을 줄 때만 돈다:
 * <pre>
 *   -Dcards.photos=사진_폴더   (.jpg 여러 장: 단계 사진으로 차례로 쓴다)
 *   -Dcards.out=저장_폴더      (디자인마다 폴더가 생긴다: retro/00_cover.png, 01_step.png … 마지막 end.png, 디자인 8가지를 한 장에 모은 sheet_*.png)
 * </pre>
 * 사진이 없으면 건너뛴다. 모델·유료 호출은 없다.
 */
class CardSamplesTest {
    static final List<String> KEYS = List.of("retro", "magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide");
    static final CardLooks LOOKS = new CardLooks(ShortFonts.shared());
    static final List<String> BULGOGI = List.of("팬에 기름 두르기", "양파·고추·마늘 볶기", "양념 소고기 투하", "팽이버섯 넣고 마무리");

    static List<BufferedImage> photos(Path dir) throws Exception {
        List<Path> jpgs;
        try (Stream<Path> s = Files.list(dir)) { jpgs = s.filter(p -> p.toString().toLowerCase().endsWith(".jpg")).sorted().toList(); }
        List<BufferedImage> out = new ArrayList<>();
        for (Path p : jpgs) out.add(ImageIO.read(p.toFile()));
        return out;
    }

    @Test void saveSamplesOfAllEightLooks() throws Exception {
        String in = System.getProperty("cards.photos"), to = System.getProperty("cards.out");
        Assumptions.assumeTrue(in != null && to != null, "set -Dcards.photos and -Dcards.out to save the samples");
        List<BufferedImage> ph = photos(Path.of(in));
        assertFalse(ph.isEmpty());
        Path out = Path.of(to);
        Files.createDirectories(out);
        String dish = System.getProperty("cards.dish", "불고기").replace('_', ' ');   // spaces are written as _ on the command line
        int steps = Integer.getInteger("cards.steps", BULGOGI.size()), n = steps;
        List<String> labels = new ArrayList<>(BULGOGI);
        while (labels.size() < steps) labels.add("단계 " + (labels.size() + 1) + " 마무리 손질");
        labels = labels.subList(0, steps);
        // like the endpoint: more steps than the carousel has room for are merged into at most 8 step cards
        var groups = CardNews.group(labels, CardNews.MAX_STEP_CARDS);
        List<Integer> at = new ArrayList<>();
        for (var g : groups) at.add(20 + g.from().get(0) * 55);
        labels = groups.stream().map(CardNews.Group::label).toList();
        n = labels.size();
        Facts f = new Facts("쉬움", "2", "2026-11-13", at);
        String hook = System.getProperty("cards.hook", "").replace('_', ' ');
        List<BufferedImage> sheetRows = new ArrayList<>();
        var sizes = new StringBuilder("look  cards  jpeg KB (average / largest) at quality " + CardNews.QUALITY + "\n");
        for (String k : KEYS) {
            Look look = Look.of(k);
            Path dir = out.resolve(k);
            Files.createDirectories(dir);
            List<BufferedImage> cards = new ArrayList<>();
            cards.add(LOOKS.cover(look, ph.get(ph.size() - 1), dish, n, 4, hook, f, true, null));
            for (int i = 0; i < n; i++) cards.add(LOOKS.step(look, ph.get(i % ph.size()), i, labels, 4, f, dish, true, null));
            cards.add(LOOKS.end(look, ph.get(ph.size() - 1), dish, true, "저장해두고 오늘 바로 해보세요", n, 4, f, null));
            long total = 0, largest = 0;
            for (BufferedImage c : cards) { int len = CardLooks.jpeg(c, CardNews.QUALITY).length; total += len; largest = Math.max(largest, len); }
            sizes.append(String.format("%-9s %d  %d / %d%n", k, cards.size(), total / cards.size() / 1024, largest / 1024));
            for (int i = 0; i < cards.size(); i++) {
                BufferedImage c = cards.get(i);
                assertEquals(1080, c.getWidth());
                assertEquals(1350, c.getHeight());
                String name = i == 0 ? "00_cover" : i == cards.size() - 1 ? "99_end" : String.format("%02d_step", i);
                ImageIO.write(c, "png", dir.resolve(name + ".png").toFile());
            }
            // one row of the contact sheet: all the cards of the look side by side at a third of the size
            sheetRows.add(row(cards));
        }
        Files.writeString(out.resolve("jpeg_sizes.txt"), sizes.toString());
        // contact sheets: four looks per sheet so that every card can be looked at
        for (int s = 0; s < 2; s++) {
            List<BufferedImage> rows = sheetRows.subList(s * 4, s * 4 + 4);
            int w = rows.stream().mapToInt(BufferedImage::getWidth).max().orElse(1), h = rows.stream().mapToInt(BufferedImage::getHeight).sum();
            BufferedImage sheet = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
            var g = sheet.createGraphics();
            g.setColor(new Color(0x202020)); g.fillRect(0, 0, w, h);
            int y = 0;
            for (var r : rows) { g.drawImage(r, 0, y, null); y += r.getHeight(); }
            g.dispose();
            ImageIO.write(sheet, "png", out.resolve("sheet_" + (s == 0 ? "1-4" : "5-8") + ".png").toFile());
        }
    }

    static BufferedImage row(List<BufferedImage> cards) {
        int cw = 360, ch = 450, gap = 6;
        BufferedImage r = new BufferedImage(cards.size() * (cw + gap), ch + gap, BufferedImage.TYPE_INT_RGB);
        var g = r.createGraphics();
        g.setRenderingHint(java.awt.RenderingHints.KEY_INTERPOLATION, java.awt.RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        g.setColor(new Color(0x202020)); g.fillRect(0, 0, r.getWidth(), r.getHeight());
        for (int i = 0; i < cards.size(); i++) g.drawImage(cards.get(i), i * (cw + gap), 0, cw, ch, null);
        g.dispose();
        return r;
    }
}
