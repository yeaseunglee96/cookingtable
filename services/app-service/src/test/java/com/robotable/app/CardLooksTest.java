package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Test;

import com.robotable.app.ShortCanvas.Dots;
import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortRender.Look;

/**
 * S15P31E109-870: the eight designs of the shorts, drawn as 1080x1350 Instagram cards (cover, one card per step, ending). Every look draws every card without
 * trouble, the lettering stays inside the card, the timeline's dots are as many as the steps and fill up step by step, the photo fills the card (the
 * polaroid keeps it in its square window), the step count is on every cover, and the JPEG keeps the colours of the lettering sharp.
 */
class CardLooksTest {
    static final List<String> KEYS = List.of("retro", "magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide");
    static final CardLooks LOOKS = new CardLooks(ShortFonts.shared());
    static final String DISH = "크림 리조또";

    static List<String> labels(int n) {
        List<String> out = new ArrayList<>();
        for (int i = 0; i < n; i++) out.add(i == 2 ? "새우 베이컨 버섯 볶기" : "단계 " + (i + 1) + " 볶기");
        return out;
    }

    static Facts facts(int n) {
        List<Integer> at = new ArrayList<>();
        for (int i = 0; i < n; i++) at.add(i == 2 ? 93 : i * 40);
        return new Facts("쉬움", "2", "2026-11-13", at);
    }

    static BufferedImage solid(int w, int h, Color c) {
        var im = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics();
        g.setColor(c); g.fillRect(0, 0, w, h);
        g.dispose();
        return im;
    }

    static final BufferedImage GRAY = solid(1200, 900, new Color(60, 60, 60));

    /** the cover, every step and the ending of one look */
    static List<BufferedImage> cards(Look look, BufferedImage photo, int n, String hook) {
        var labels = labels(n);
        var f = facts(n);
        var all = new ArrayList<BufferedImage>();
        all.add(LOOKS.cover(look, photo, DISH, n, 10, hook, f, true, null));
        for (int i = 0; i < n; i++) all.add(LOOKS.step(look, photo, i, labels, 10, f, DISH, true, null));
        all.add(LOOKS.end(look, photo, DISH, true, "", n, 10, f, null));
        return all;
    }

    static int hash(BufferedImage im) { return java.util.Arrays.hashCode(im.getRGB(0, 0, im.getWidth(), im.getHeight(), null, 0, im.getWidth())); }

    static boolean near(BufferedImage im, int x, int y, Color want, int tol) {
        int p = im.getRGB(x, y);
        return Math.abs(((p >> 16) & 255) - want.getRed()) <= tol && Math.abs(((p >> 8) & 255) - want.getGreen()) <= tol && Math.abs((p & 255) - want.getBlue()) <= tol;
    }

    // ---------- every look draws every card ----------
    @Test void everyLookDrawsACoverEveryStepAndAnEndingAt1080x1350() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            for (int n : new int[] {1, 2, 3, 8}) {
                var all = cards(look, GRAY, n, "");
                assertEquals(n + 2, all.size(), k);
                for (var card : all) {
                    assertEquals(1080, card.getWidth(), k);
                    assertEquals(1350, card.getHeight(), k);
                    assertEquals(BufferedImage.TYPE_INT_RGB, card.getType(), k + ": opaque, ready for a JPEG");
                }
            }
        }
    }

    @Test void withThreeStepsEveryLookHasFiveDifferentCardsAndNoTwoLooksShareACard() {
        Set<Integer> all = new HashSet<>();
        for (String k : KEYS) {
            var cards = cards(Look.of(k), GRAY, 3, "");
            Set<Integer> own = new HashSet<>();
            for (var c : cards) { own.add(hash(c)); all.add(hash(c)); }
            assertEquals(5, own.size(), k + ": cover, three steps and the ending are all different");
        }
        assertEquals(8 * 5, all.size(), "the eight looks draw forty different cards");
    }

    @Test void aMissingPhotoStillGivesEveryCardOnADarkBackground() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            for (var card : cards(look, null, 2, "")) {
                assertNotNull(card);
                if (!k.equals("polaroid")) {
                    // a corner no lettering reaches: the dark fallback, not white or transparent
                    int p = card.getRGB(1075, 700);
                    assertTrue((((p >> 16) & 255) + ((p >> 8) & 255) + (p & 255)) / 3 < 120, k + " has a dark background without a photo");
                }
            }
        }
    }

    @Test void blankAndOddTextDoesNotBreakAnyCard() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            var labels = List.of("", "  ", "😋🔥", "─※é★→", "가".repeat(300), "A".repeat(200), "마늘과 양파를 넣고 아주 천천히 오래오래 볶아서 향을 내기 (뒤)");
            for (int i = 0; i < labels.size(); i++) assertNotNull(LOOKS.step(look, GRAY, i, labels, 1, Facts.NONE, "", false, null));
            assertNotNull(LOOKS.cover(look, GRAY, "가".repeat(40), labels.size(), 1, "한".repeat(40), Facts.NONE, false, null));
            assertNotNull(LOOKS.cover(look, GRAY, "😋", 1, 1, "", new Facts("", "", "not a date", List.of(-5)), true, null));
            assertNotNull(LOOKS.end(look, GRAY, "가".repeat(40), false, "나".repeat(40), 7, 1, Facts.NONE, null));
        }
    }

    // ---------- the lettering stays inside the card ----------
    static final String LONG_DISH = "매콤달콤 간장 닭봉 조림과 감자 샐러드 곁들임 정식 세트";
    static final String LONGEST_DISH = "가나다라마바사아자차카타파하".repeat(3).substring(0, 40);
    static final String LONG_STEP = "마늘과 양파를 넣고 아주 천천히 오래오래 볶아서 향을 내기";
    static final String LONG_HOOK = "퇴근하고 십 분 만에 끝낸 아주 든든한 한 끼 요리 이야기를 해요";

    /** every piece of lettering drawn on the cover, the steps and the ending: where it is, in the card's own 720x900 units */
    static List<Rectangle2D> ink(Look look, String dish, List<String> labels, boolean mark, String hook, String cta) {
        var ink = new ArrayList<Rectangle2D>();
        int n = labels.size();
        var f = facts(n);
        LOOKS.cover(look, GRAY, dish, n, 12, hook, f, mark, ink);
        for (int i = 0; i < n; i++) LOOKS.step(look, GRAY, i, labels, 12, f, dish, mark, ink);
        LOOKS.end(look, GRAY, dish, mark, cta, n, 12, f, ink);
        return ink;
    }

    @Test void longNamesShrinkOrWrapInsteadOfRunningOffTheCard() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            // the polaroid's lettering sits inside its paper edge (40..680 x 72..872); the others keep the safe margin of the shorts
            double minX = k.equals("polaroid") ? 48 : 24, maxX = k.equals("polaroid") ? 672 : 696, maxY = k.equals("polaroid") ? 872 : 900;
            for (String dish : List.of("김치볶음밥", LONG_DISH, LONGEST_DISH)) {
                for (int n : new int[] {1, 4, 8}) {
                    var labels = new ArrayList<>(List.of("기름 두르기", LONG_STEP, "가".repeat(60), "밥 넣기"));
                    while (labels.size() < n) labels.add("단계 " + labels.size());
                    var ink = ink(look, dish, labels.subList(0, n), true, LONG_HOOK, LONG_HOOK);
                    assertFalse(ink.isEmpty());
                    for (Rectangle2D b : ink) {
                        String where = k + " / " + dish.length() + " chars / " + n + " steps: " + b;
                        assertTrue(b.getMinX() >= minX, where);
                        assertTrue(b.getMaxX() <= maxX, where);
                        assertTrue(b.getMinY() >= 0 && b.getMaxY() <= maxY, where);
                    }
                }
            }
        }
    }

    @Test void aHugeStepNameIsCutBeforeLayoutAndStaysFast() {
        String huge = "가나다라 ".repeat(40_000);
        long t0 = System.nanoTime();
        for (String k : KEYS) {
            var ink = new ArrayList<Rectangle2D>();
            LOOKS.step(Look.of(k), GRAY, 0, List.of(huge, "밥 넣기"), 5, Facts.NONE, "불고기", true, ink);
            assertFalse(ink.isEmpty(), k);
            for (var b : ink) assertTrue(b.getMinX() >= 24 && b.getMaxX() <= 696, k + ": " + b);
        }
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 15_000, "eight huge cards took " + (System.nanoTime() - t0) / 1_000_000 + " ms");
    }

    // ---------- progress: the dots of the timeline, the bar of the retro look ----------
    /** the colour runs along one row of the card (device pixels) */
    static int runs(BufferedImage im, int y, Color want, int tol) {
        int runs = 0;
        boolean in = false;
        for (int x = 0; x < im.getWidth(); x++) {
            boolean hit = near(im, x, y, want, tol);
            if (hit && !in) runs++;
            in = hit;
        }
        return runs;
    }

    @Test void theTimelinesDotsAreAsManyAsTheStepsAndFillUpStepByStep() {
        Look look = Look.of("timeline");
        for (int n = 1; n <= CardNews.MAX_STEP_CARDS; n++) {
            Dots d = CardLooks.timelineDots(n);
            assertEquals(n, d.count(), "one dot per step");
            var cards = cards(look, GRAY, n, "");
            for (int c = 0; c < cards.size(); c++) {
                // cover: nothing reached yet; step i: i + 1 dots; ending: all of them
                int filled = c == 0 ? 0 : Math.min(c, n);
                var im = cards.get(c);
                int y = Math.round(d.y() * (float) CardLooks.SCALE);
                for (int k = 0; k < n; k++) {
                    int x = Math.round(d.x()[k] * (float) CardLooks.SCALE);
                    assertTrue(near(im, x, y, k < filled ? ShortLooks.ORANGE : ShortLooks.OFF_DOT, 6), "n=" + n + " card " + c + " dot " + k + (k < filled ? " should be filled" : " should be empty"));
                }
                // and from the picture alone: the filled dots are the orange stretches on the row of the dots, the empty ones the grey stretches
                assertEquals(filled, runs(im, y, ShortLooks.ORANGE, 6), "n=" + n + " card " + c + ": orange dots");
                assertEquals(n - filled, runs(im, y, ShortLooks.OFF_DOT, 6), "n=" + n + " card " + c + ": empty dots");
            }
        }
    }

    @Test void theDotsStayInsideTheCardsMargins() {
        for (int n = 1; n <= CardNews.MAX_STEP_CARDS; n++) {
            Dots d = CardLooks.timelineDots(n);
            assertTrue(d.x()[0] - d.r() >= 60 - 0.01 && d.x()[n - 1] + d.r() <= 660 + 0.01, "n=" + n);
            assertTrue(d.y() + d.r() <= CardLooks.H - 24, "the dots are above the card's bottom margin: " + d.y());
        }
    }

    @Test void theRetroBarGrowsOneStepAtATime() {
        Look look = Look.of("retro");
        int n = 8;
        var cards = cards(look, GRAY, n, "");
        assertFalse(near(cards.get(0), 20, 7, ShortLooks.YELLOW, 3), "nothing yet on the cover");
        for (int i = 0; i < n; i++) {
            var card = cards.get(i + 1);
            int edge = (int) Math.round(1080.0 * (i + 1) / n);
            assertTrue(near(card, edge - 6, 7, ShortLooks.YELLOW, 3), "step " + (i + 1) + " is filled up to " + edge);
            if (i + 1 < n) assertFalse(near(card, edge + 6, 7, ShortLooks.YELLOW, 3), "and not beyond it");
        }
        var end = cards.get(n + 1);
        assertTrue(near(end, 6, 7, ShortLooks.YELLOW, 3) && near(end, 1073, 7, ShortLooks.YELLOW, 3), "full at the ending");
    }

    // ---------- the photo ----------
    @Test void thePhotoFillsTheCardAndATallPhotoIsCroppedAroundItsMiddle() {
        // a step card with a short name: the look keeps the middle of the card free of lettering (stickers and captions are low, bars and rules high)
        for (String k : List.of("retro", "sticker", "wide")) {
            Look look = Look.of(k);
            var red = LOOKS.step(look, solid(900, 1200, new Color(200, 30, 30)), 0, List.of("밥"), 4, Facts.NONE, DISH, true, null);
            assertTrue(near(red, 540, 600, new Color(200, 30, 30), 2), k + ": the photo is the card's background");
            assertTrue(near(red, 1075, 600, new Color(200, 30, 30), 2), k + ": all the way to the edge");
            assertTrue(near(red, 4, 600, new Color(200, 30, 30), 2), k + ": on both sides");
        }
        // a wide photo, red on the left and blue on the right: the card shows the middle, so the border between them is in the middle of the card
        var wide = new BufferedImage(2000, 1000, BufferedImage.TYPE_INT_RGB);
        var g = wide.createGraphics();
        g.setColor(Color.RED); g.fillRect(0, 0, 1000, 1000);
        g.setColor(Color.BLUE); g.fillRect(1000, 0, 1000, 1000);
        g.dispose();
        var landscape = LOOKS.step(Look.of("sticker"), wide, 0, List.of("밥"), 4, Facts.NONE, DISH, true, null);
        assertTrue(near(landscape, 440, 400, Color.RED, 10), "left of the middle is red");
        assertTrue(near(landscape, 640, 400, Color.BLUE, 10), "right of the middle is blue");
        // a tall photo, red above and blue below: cropped around its middle, so the border is the card's middle (y = 675)
        var tall = new BufferedImage(800, 2000, BufferedImage.TYPE_INT_RGB);
        g = tall.createGraphics();
        g.setColor(Color.RED); g.fillRect(0, 0, 800, 1000);
        g.setColor(Color.BLUE); g.fillRect(0, 1000, 800, 1000);
        g.dispose();
        var portrait = LOOKS.step(Look.of("sticker"), tall, 0, List.of("밥"), 4, Facts.NONE, DISH, true, null);
        assertTrue(near(portrait, 900, 500, Color.RED, 10), "above the middle is red");
        assertTrue(near(portrait, 900, 850, Color.BLUE, 10), "below the middle is blue");
    }

    @Test void thePolaroidKeepsThePhotoInItsSquareWindowOnCreamPaper() {
        Look look = Look.of("polaroid");
        var card = LOOKS.step(look, solid(1600, 900, new Color(200, 30, 30)), 1, labels(3), 4, facts(3), DISH, true, null);
        var box = CardLooks.PHOTO;
        int cx = (int) ((box.x() + box.w() / 2) * CardLooks.SCALE), cy = (int) ((box.y() + box.h() / 2) * CardLooks.SCALE);
        assertTrue(near(card, cx, cy, new Color(200, 30, 30), 2), "the photo is in the middle of the window");
        assertTrue(near(card, (int) (box.x() * CardLooks.SCALE) + 3, (int) (box.y() * CardLooks.SCALE) + 3, new Color(200, 30, 30), 2), "up to the window's corner");
        assertTrue(near(card, (int) (box.x() * CardLooks.SCALE) - 6, cy, ShortLooks.PAPER, 4), "paper right outside the window");
        assertTrue(near(card, 6, 6, ShortLooks.PAPER, 4), "and in the corner of the card");
        assertEquals(box.w(), box.h(), "the window is square");
        // the lip below the window is paper too, with the step's name on it
        assertTrue(near(card, cx, (int) ((box.y() + box.h()) * CardLooks.SCALE) + 6, ShortLooks.PAPER, 4));
    }

    @Test void aPhotoTenTimesTheCardsSizeIsHalvedFirstAndStillRendersFast() {
        var big = solid(6000, 4000, new Color(90, 120, 150));
        long t0 = System.nanoTime();
        for (String k : KEYS) assertNotNull(LOOKS.cover(Look.of(k), big, DISH, 3, 4, "", Facts.NONE, true, null));
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 30_000, "eight covers from a 24 megapixel photo took " + (System.nanoTime() - t0) / 1_000_000 + " ms");
    }

    // ---------- the cover tells how many steps there are, whatever else it shows ----------
    @Test void theStepCountIsOnEveryCoverAlsoWhenThePersonWroteAnIntroLine() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            for (String hook : List.of("", "퇴근 후 십 분이면 돼요")) {
                // same card but one step more: the look has to draw the number (the timeline also draws one more dot)
                int a = hash(LOOKS.cover(look, GRAY, DISH, 3, 10, hook, Facts.NONE, true, null));
                int b = hash(LOOKS.cover(look, GRAY, DISH, 4, 10, hook, Facts.NONE, true, null));
                assertNotEquals(a, b, k + (hook.isEmpty() ? "" : " with an intro line") + ": the step count is shown");
            }
        }
    }

    @Test void aPersonsOwnIntroLineAndClosingLineAreShown() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            assertNotEquals(hash(LOOKS.cover(look, GRAY, DISH, 3, 4, "", Facts.NONE, true, null)), hash(LOOKS.cover(look, GRAY, DISH, 3, 4, "퇴근 후 십 분이면 돼요", Facts.NONE, true, null)), k + ": the intro line");
        }
        for (String k : List.of("retro", "magazine", "neon", "counter", "sticker")) {
            Look look = Look.of(k);
            assertNotEquals(hash(LOOKS.end(look, GRAY, DISH, false, "", 3, 4, Facts.NONE, null)), hash(LOOKS.end(look, GRAY, DISH, false, "댓글로 알려줘요", 3, 4, Facts.NONE, null)), k + ": the closing line");
        }
    }

    @Test void theBrandLineFollowsTheMarkSwitchOnTheEnding() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            assertNotEquals(hash(LOOKS.end(look, GRAY, DISH, true, "", 3, 4, Facts.NONE, null)), hash(LOOKS.end(look, GRAY, DISH, false, "", 3, 4, Facts.NONE, null)), k + ": the brand text is drawn only when asked for");
        }
        // the lines that say the card was made with the app
        var credit = new ArrayList<Rectangle2D>(); var none = new ArrayList<Rectangle2D>();
        LOOKS.end(Look.of("retro"), GRAY, DISH, true, "", 3, 4, Facts.NONE, credit);
        LOOKS.end(Look.of("retro"), GRAY, DISH, false, "", 3, 4, Facts.NONE, none);
        assertEquals(none.size() + 1, credit.size(), "one more line of lettering: " + CardLooks.CREDIT);
        assertTrue(CardLooks.CREDIT.contains("레시피") && !CardLooks.CREDIT.contains("숏폼"), "a card is not a short");
    }

    // ---------- JPEG ----------
    /** the sampling factors of the three colour components, read from the JPEG's SOF0 marker: 0x11 is full resolution */
    static int[] sampling(byte[] jpeg) {
        for (int i = 2; i + 10 < jpeg.length; ) {
            if ((jpeg[i] & 255) != 0xFF) { i++; continue; }
            int marker = jpeg[i + 1] & 255;
            int len = ((jpeg[i + 2] & 255) << 8) | (jpeg[i + 3] & 255);
            if (marker == 0xC0 || marker == 0xC2) {
                int comps = jpeg[i + 9] & 255;
                int[] out = new int[comps];
                for (int c = 0; c < comps; c++) out[c] = jpeg[i + 11 + 3 * c] & 255;
                return out;
            }
            i += 2 + len;
        }
        return new int[0];
    }

    @Test void theJpegKeepsTheColourOfTheLetteringSharpAndStaysSmall() throws Exception {
        for (String k : List.of("retro", "neon")) {
            var card = LOOKS.step(Look.of(k), GRAY, 0, List.of("팬에 기름 두르기"), 4, Facts.NONE, DISH, true, null);
            byte[] jpg = CardLooks.jpeg(card, CardNews.QUALITY);
            assertEquals((byte) 0xFF, jpg[0]);
            assertEquals((byte) 0xD8, jpg[1]);
            assertArrayEquals(new int[] {0x11, 0x11, 0x11}, sampling(jpg), k + ": colours at full resolution (4:4:4), not halved");
            assertTrue(jpg.length < 2 << 20, k + ": " + jpg.length + " bytes");
            var back = ImageIO.read(new ByteArrayInputStream(jpg));
            assertEquals(1080, back.getWidth());
            assertEquals(1350, back.getHeight());
            assertTrue(PublishFiles.photo(jpg).equals("image/jpeg"), "Instagram's API takes JPEG only, and the server's own check says so");
        }
    }

    @Test void theJpegOfAPhotoCardIsCloseToTheDrawnCard() throws Exception {
        var card = LOOKS.step(Look.of("retro"), solid(1500, 1000, new Color(180, 120, 60)), 1, labels(3), 4, facts(3), DISH, true, null);
        var back = ImageIO.read(new ByteArrayInputStream(CardLooks.jpeg(card, CardNews.QUALITY)));
        long diff = 0;
        int n = 0;
        for (int y = 0; y < 1350; y += 7) for (int x = 0; x < 1080; x += 7) {
            int a = card.getRGB(x, y), b = back.getRGB(x, y);
            diff += Math.abs(((a >> 16) & 255) - ((b >> 16) & 255)) + Math.abs(((a >> 8) & 255) - ((b >> 8) & 255)) + Math.abs((a & 255) - (b & 255));
            n += 3;
        }
        assertTrue(diff / (double) n < 2.5, "mean difference per colour value " + diff / (double) n);
    }
}
