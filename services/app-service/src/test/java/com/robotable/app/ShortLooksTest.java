package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;

import com.robotable.app.ShortCanvas.Dots;
import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortFonts.Face;
import com.robotable.app.ShortRender.Look;

/**
 * S15P31E109-747: 승인된 시안 8가지(retro·magazine·neon·counter·sticker·polaroid·timeline·wide)를 서버가 그린다.
 * 모든 디자인이 첫 장면·단계·마무리 카드를 오류 없이 그리는지, 진행 점의 개수와 채움, 글자가 화면 안에 들어가는지, 옛 이름 처리를 확인한다.
 */
class ShortLooksTest {
    static final List<String> KEYS = List.of("retro", "magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide");
    static final ShortLooks LOOKS = new ShortLooks(ShortFonts.shared());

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

    static boolean at(BufferedImage im, int x, int y, Color want, int tol) {
        int p = im.getRGB(x, y);
        return (p >>> 24) == 255 && Math.abs(((p >> 16) & 255) - want.getRed()) <= tol && Math.abs(((p >> 8) & 255) - want.getGreen()) <= tol && Math.abs((p & 255) - want.getBlue()) <= tol;
    }
    static int alphaAt(BufferedImage im, int x, int y) { return im.getRGB(x, y) >>> 24; }
    static int lit(BufferedImage im, int x0, int y0, int x1, int y1, Color want, int tol) {
        int n = 0;
        for (int y = y0; y < y1; y += 2) for (int x = x0; x < x1; x += 2) if (at(im, x, y, want, tol)) n++;
        return n;
    }

    // ---------- 이름과 옛 이름 ----------
    @Test void theEightLooksAreTheOnlyOnesAndEveryOldNameStillWorks() {
        assertEquals(KEYS, Look.KEYS);
        for (String k : KEYS) {
            Look look = Look.of(k);
            assertEquals(k, look.key());
            assertEquals(Look.PERSONA.get(k), look.persona(), "a new look takes its voice family from the table");
            assertNull(look.bar(), k + ": the card draws its own progress, no bar over the footage");
            assertEquals(0, look.barH());
        }
        // an older app sends its old name: the design is the new look, the words and the voice stay the old ones
        assertEquals(Map.of("speed", "retro", "vlog", "polaroid", "diet", "counter", "meme", "sticker", "info", "timeline", "story", "magazine"), Look.LEGACY);
        for (var e : Look.LEGACY.entrySet()) {
            Look look = Look.of(e.getKey());
            assertEquals(e.getValue(), look.key(), e.getKey());
            assertEquals(e.getKey(), look.persona(), "old narration unchanged: " + e.getKey());
        }
        assertEquals("retro", Look.of(null).key());
        assertEquals("retro", Look.of("").key());
        assertEquals("retro", Look.of("nonsense").key());
        assertEquals("speed", Look.of("nonsense").persona());
        assertEquals(1.8, Look.of("speed").step(), 1e-9, "an old app keeps its old pace");
        assertEquals(3.2, Look.of("vlog").step(), 1e-9);
        assertEquals(2.6, Look.of("info").step(), 1e-9);
        assertEquals(new ShortRender.Box(60, 260, 600, 600), Look.of("polaroid").box(), "the polaroid shows the footage only in its photo window");
        assertEquals(new ShortRender.Box(60, 260, 600, 600), Look.of("vlog").box(), "vlog became polaroid");
        for (String k : List.of("retro", "magazine", "neon", "counter", "sticker", "timeline", "wide")) assertNull(Look.of(k).box(), k + " uses the whole screen");
    }

    @Test void theAppsStyleListAgreesWithTheServer() throws Exception {
        // the app's pure style table (names, voice families, old names): apps/cooking_app/src/lib/stylecore.ts
        Path ts = Path.of("..", "..", "apps", "cooking_app", "src", "lib", "stylecore.ts");
        Assumptions.assumeTrue(Files.exists(ts), "the app is not in this checkout");
        String src = Files.readString(ts);
        var tones = Pattern.compile("export type Tone = ([^;]+);").matcher(src);
        assertTrue(tones.find(), "stylecore.ts declares the Tone type");
        List<String> appKeys = new ArrayList<>();
        var key = Pattern.compile("\"(\\w+)\"").matcher(tones.group(1));
        while (key.find()) appKeys.add(key.group(1));
        assertEquals(KEYS, appKeys, "the app offers exactly the server's looks, in the same order");
        assertEquals(Look.PERSONA, objectOf(src, "export const PERSONA"), "the voice family of every look is the same in the app and on the server");
        var legacy = objectOf(src, "export const LEGACY_TONE");
        for (var e : Look.LEGACY.entrySet()) assertEquals(e.getValue(), legacy.get(e.getKey()), "old name " + e.getKey() + " becomes the same new look");
    }

    /** `export const NAME ... = { a: "x", b: "y" }` → {a=x, b=y} */
    static Map<String, String> objectOf(String src, String declaration) {
        int at = src.indexOf(declaration);
        assertTrue(at >= 0, declaration + " is missing");
        String body = src.substring(src.indexOf('{', src.indexOf('=', at)), src.indexOf('}', at));
        var pair = Pattern.compile("(\\w+):\\s*\"(\\w+)\"").matcher(body);
        var out = new java.util.LinkedHashMap<String, String>();
        while (pair.find()) out.put(pair.group(1), pair.group(2));
        return out;
    }

    // ---------- 모든 디자인이 모든 카드를 그린다 ----------
    @Test void everyLookDrawsAnIntroEveryStepAndAnEndingFor1To20Steps() {
        Set<Integer> hashes = new HashSet<>();
        int cards = 0;
        for (String k : KEYS) {
            Look look = Look.of(k);
            for (int n : new int[] {1, 2, 3, 10, 20}) {
                var labels = labels(n);
                var f = facts(n);
                var all = new ArrayList<BufferedImage>();
                all.add(LOOKS.title(look, "크림 리조또", n, 10, "", labels, f, true));
                for (int i = 0; i < n; i++) all.add(LOOKS.step(look, i, labels, 10, f, "크림 리조또", true));
                all.add(LOOKS.end(look, "크림 리조또", true, "", n, 10, f));
                assertEquals(n + 2, all.size());
                for (var card : all) {
                    assertEquals(720, card.getWidth(), k);
                    assertEquals(1280, card.getHeight(), k);
                    cards++;
                    if (n == 3) hashes.add(java.util.Arrays.hashCode(card.getRGB(0, 0, 720, 1280, null, 0, 720)));
                }
            }
        }
        assertTrue(cards > 8 * (1 + 2 + 3 + 10 + 20));
        assertEquals(8 * 5, hashes.size(), "with three steps every look has five different cards");
    }

    @Test void blankAndOddInputDoesNotBreakAnyCard() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            var labels = List.of("", "  ", "😋🔥", "─※é★→", "가".repeat(300), "A".repeat(200), "마늘과 양파를 넣고 아주 천천히 오래오래 볶아서 향을 내기 (뒤)");
            for (int i = 0; i < labels.size(); i++) assertNotNull(LOOKS.step(look, i, labels, 1, Facts.NONE, "", false));
            assertNotNull(LOOKS.title(look, "가".repeat(40), labels.size(), 1, "한".repeat(40), labels, Facts.NONE, false));
            assertNotNull(LOOKS.title(look, "😋", 1, 1, "", List.of("x"), new Facts("", "", "not a date", List.of(-5)), true));
            assertNotNull(LOOKS.end(look, "가".repeat(40), false, "나".repeat(40), 7, 1, Facts.NONE));
        }
    }

    @Test void aHugeStepNameIsCutBeforeLayoutAndStaysFast() {
        // the API limits the dish name, the intro and the closing line to 40 characters but not a step name: a 200 000-letter name must neither
        // take long to lay out nor run off the screen
        String huge = "가나다라 ".repeat(40_000);
        long t0 = System.nanoTime();
        for (String k : KEYS) {
            var ink = new ArrayList<Rectangle2D>();
            LOOKS.step(Look.of(k), 0, List.of(huge, "밥 넣기"), 5, Facts.NONE, "불고기", true, ink);
            assertFalse(ink.isEmpty(), k);
            for (var b : ink) assertTrue(b.getMinX() >= 24 && b.getMaxX() <= 696, k + ": " + b);
        }
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 5_000, "eight huge cards took " + (System.nanoTime() - t0) / 1_000_000 + " ms");
    }

    // ---------- 진행 점 (시안 7) ----------
    /** 한 줄(y)을 가로로 훑어 색이 이어지는 구간의 수 */
    static int runs(BufferedImage im, int y, Color want, int tol) {
        int runs = 0;
        boolean in = false;
        for (int x = 0; x < im.getWidth(); x++) {
            boolean hit = at(im, x, y, want, tol);
            if (hit && !in) runs++;
            in = hit;
        }
        return runs;
    }

    @Test void theDotsAreAsManyAsTheStepsAndFillUpStepByStep() {
        Look look = Look.of("timeline");
        for (int n = 1; n <= 20; n++) {
            Dots d = ShortLooks.timelineDots(n);
            assertEquals(n, d.count(), "one dot per step");
            var labels = labels(n);
            var f = facts(n);
            // intro: nothing reached yet; step i: i + 1 dots; ending: all of them
            var cards = new ArrayList<BufferedImage>();
            cards.add(LOOKS.title(look, "크림 리조또", n, 10, "", labels, f, true));
            for (int i = 0; i < n; i++) cards.add(LOOKS.step(look, i, labels, 10, f, "크림 리조또", true));
            cards.add(LOOKS.end(look, "크림 리조또", true, "", n, 10, f));
            for (int c = 0; c < cards.size(); c++) {
                int filled = c == 0 ? 0 : Math.min(c, n);
                var im = cards.get(c);
                int y = Math.round(d.y());
                for (int k = 0; k < n; k++) {
                    int x = Math.round(d.x()[k]);
                    assertTrue(at(im, x, y, k < filled ? ShortLooks.ORANGE : ShortLooks.OFF_DOT, 3), "n=" + n + " card " + c + " dot " + k + (k < filled ? " should be filled" : " should be empty"));
                }
                // read back from the picture alone: the filled dots are the orange stretches on the dots' row, the empty ones the grey stretches
                assertEquals(filled, runs(im, y, ShortLooks.ORANGE, 3), "n=" + n + " card " + c + ": orange dots");
                assertEquals(n - filled, runs(im, y, ShortLooks.OFF_DOT, 3), "n=" + n + " card " + c + ": empty dots");
            }
        }
    }

    @Test void dotsShrinkToStayInsideTheSafeMarginAndNeverTouch() {
        for (int n : new int[] {1, 2, 5, 10, 15, 20, 25, 30, 40}) {
            Dots d = ShortLooks.timelineDots(n);
            assertEquals(n, d.x().length);
            assertTrue(d.x()[0] - d.r() >= 60 - 0.01 && d.x()[n - 1] + d.r() <= 660 + 0.01, "n=" + n + ": the outer edge of the dots is inside 60..660");
            if (n == 1) { assertEquals(360, d.x()[0], 0.01); continue; }
            double gap = d.x()[1] - d.x()[0] - 2 * d.r();
            assertTrue(gap >= 0.35 * 2 * d.r() - 0.01, "n=" + n + ": dots are apart by at least a third of their width, gap " + gap + " r " + d.r());
            for (int i = 1; i < n; i++) assertEquals(d.x()[1] - d.x()[0], d.x()[i] - d.x()[i - 1], 0.01, "evenly spaced");
        }
        assertEquals(11, ShortLooks.timelineDots(10).r(), 0.01, "the mockup's size up to 20 dots");
        assertEquals(11, ShortLooks.timelineDots(20).r(), 0.01);
        assertTrue(ShortLooks.timelineDots(40).r() < 11, "more dots than fit shrink");
    }

    // ---------- 레트로의 위쪽 막대: 단계마다 한 칸 ----------
    @Test void retroBarGrowsOneStepAtATime() {
        Look look = Look.of("retro");
        int n = 10;
        var labels = labels(n);
        assertEquals(0, lit(LOOKS.title(look, "크림 리조또", n, 10, "", labels, facts(n), true), 0, 0, 720, 10, ShortLooks.YELLOW, 2), "nothing yet at the opening");
        for (int i = 0; i < n; i++) {
            var card = LOOKS.step(look, i, labels, 10, facts(n), "크림 리조또", true);
            int edge = 720 * (i + 1) / n;
            assertTrue(at(card, edge - 4, 5, ShortLooks.YELLOW, 2), "step " + (i + 1) + " is filled up to " + edge);
            if (i + 1 < n) assertFalse(at(card, edge + 4, 5, ShortLooks.YELLOW, 2), "and not beyond it");
        }
        var end = LOOKS.end(look, "크림 리조또", true, "", n, 10, facts(n));
        assertTrue(at(end, 4, 5, ShortLooks.YELLOW, 2) && at(end, 715, 5, ShortLooks.YELLOW, 2), "full at the ending");
    }

    // ---------- 글자는 화면 안에 들어간다 ----------
    static final String LONG_DISH = "매콤달콤 간장 닭봉 조림과 감자 샐러드 곁들임 정식 세트";   // 28 characters
    static final String LONGEST_DISH = "가나다라마바사아자차카타파하".repeat(3).substring(0, 40);   // 40 characters, no spaces
    static final String LONG_STEP = "마늘과 양파를 넣고 아주 천천히 오래오래 볶아서 향을 내기";
    static final String LONG_HOOK = "퇴근하고 십 분 만에 끝낸 아주 든든한 한 끼 요리 이야기를 해요";

    /** 첫 장면·단계·마무리 카드마다 그린 글자 자리 전부 */
    static List<Rectangle2D> ink(Look look, String dish, List<String> labels, boolean mark, String hook, String cta) {
        var ink = new ArrayList<Rectangle2D>();
        int n = labels.size();
        var f = facts(n);
        LOOKS.title(look, dish, n, 12, hook, labels, f, mark, ink);
        for (int i = 0; i < n; i++) LOOKS.step(look, i, labels, 12, f, dish, mark, ink);
        LOOKS.end(look, dish, mark, cta, n, 12, f, ink);
        return ink;
    }

    @Test void longNamesShrinkOrWrapInsteadOfRunningOffTheScreen() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            for (String dish : List.of("김치볶음밥", LONG_DISH, LONGEST_DISH)) {
                var labels = new ArrayList<>(List.of("기름 두르기", LONG_STEP, "가".repeat(60), "밥 넣기"));
                var ink = ink(look, dish, labels, true, LONG_HOOK, LONG_HOOK);
                assertFalse(ink.isEmpty());
                for (Rectangle2D b : ink) {
                    assertTrue(b.getMinX() >= 24, k + " / " + dish.length() + " chars: text starts at " + b.getMinX());
                    assertTrue(b.getMaxX() <= 696, k + " / " + dish.length() + " chars: text ends at " + b.getMaxX());
                    assertTrue(b.getMinY() >= 0 && b.getMaxY() <= 1280, k + ": text stays on the screen vertically " + b);
                }
            }
        }
    }

    @Test void aFortyCharacterDishNameIsKeptWholeInTheBigTitles() {
        ShortCanvas c = new ShortCanvas(ShortFonts.shared(), null);
        // the widest title boxes of the designs: REATIC, from the mockup size down to 40 px, up to three lines
        var fit = c.fit(Face.REATIC, LONGEST_DISH, 104, 40, 612, 3);
        StringBuilder all = new StringBuilder();
        for (var line : fit.lines()) { all.append(line.string()); assertTrue(line.width() <= 612, "line fits: " + line.width()); }
        assertEquals(LONGEST_DISH, all.toString(), "nothing cut, no ellipsis");
        // a normal name keeps the mockup size
        assertEquals(104, c.fit(Face.REATIC, "크림 리조또", 104, 40, 612, 3).px(), 0.01);
        // the mockup's two words on two lines (magazine)
        var mag = c.fit(Face.REATIC, "크림 리조또", 150, 44, 624, 3);
        assertEquals(150, mag.px(), 0.01);
        assertEquals(List.of("크림", "리조또"), mag.lines().stream().map(ShortFonts.Text::string).toList());
        // beyond what any size can hold the last line ends with an ellipsis instead of overflowing
        var cut = c.fit(Face.BOLD, "가".repeat(300), 50, 30, 580, 2);
        assertEquals(2, cut.lines().size());
        assertTrue(cut.lines().get(1).string().endsWith("…"));
        for (var line : cut.lines()) assertTrue(line.width() <= 580);
    }

    @Test void theBrandTextFollowsTheMarkSwitch() {
        for (String k : List.of("magazine", "polaroid", "wide")) {
            Look look = Look.of(k);
            var labels = labels(3);
            for (int card = 0; card < 3; card++) {
                var on = new ArrayList<Rectangle2D>(); var off = new ArrayList<Rectangle2D>();
                var f = Facts.NONE;
                if (card == 0) { LOOKS.title(look, "불고기", 3, 4, "", labels, f, true, on); LOOKS.title(look, "불고기", 3, 4, "", labels, f, false, off); }
                else if (card == 1) { LOOKS.step(look, 1, labels, 4, f, "불고기", true, on); LOOKS.step(look, 1, labels, 4, f, "불고기", false, off); }
                else { LOOKS.end(look, "불고기", true, "", 3, 4, f, on); LOOKS.end(look, "불고기", false, "", 3, 4, f, off); }
                if (k.equals("wide") && card != 2) assertEquals(on.size(), off.size(), "wide only has its brand line on the ending");
                else assertTrue(on.size() != off.size() || !on.equals(off), k + " card " + card + ": the brand text is drawn only when asked for");
            }
        }
        // the cards without a brand slot in the design show a small credit at the bottom of the ending when asked for
        for (String k : List.of("retro", "neon", "counter", "sticker")) {
            var on = new ArrayList<Rectangle2D>(); var off = new ArrayList<Rectangle2D>();
            LOOKS.end(Look.of(k), "불고기", true, "", 3, 4, Facts.NONE, on);
            LOOKS.end(Look.of(k), "불고기", false, "", 3, 4, Facts.NONE, off);
            assertEquals(off.size() + 1, on.size(), k + ": one more line of text with the credit");
        }
    }

    @Test void aPersonsOneLineIntroTakesTheKickersPlaceAndTheCtaTheClosingLine() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            var labels = labels(3);
            var plain = LOOKS.title(look, "불고기", 3, 4, "", labels, Facts.NONE, true);
            var hooked = LOOKS.title(look, "불고기", 3, 4, "퇴근 후 십 분이면 돼요", labels, Facts.NONE, true);
            assertNotEquals(java.util.Arrays.hashCode(plain.getRGB(0, 0, 720, 1280, null, 0, 720)), java.util.Arrays.hashCode(hooked.getRGB(0, 0, 720, 1280, null, 0, 720)), k + ": the person's own line is shown");
        }
        for (String k : List.of("retro", "magazine", "neon", "counter", "sticker")) {
            Look look = Look.of(k);
            var plain = LOOKS.end(look, "불고기", false, "", 3, 4, Facts.NONE);
            var cta = LOOKS.end(look, "불고기", false, "댓글로 알려줘요", 3, 4, Facts.NONE);
            assertNotEquals(java.util.Arrays.hashCode(plain.getRGB(0, 0, 720, 1280, null, 0, 720)), java.util.Arrays.hashCode(cta.getRGB(0, 0, 720, 1280, null, 0, 720)), k + ": the closing line");
        }
    }

    // ---------- 디자인마다 시안의 특징 ----------
    @Test void retroHasYellowOutlinedTitlesAndASoftShadeInsteadOfABlackBar() {
        Look look = Look.of("retro");
        var labels = labels(10);
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertEquals(0, alphaAt(step, 360, 700), "the footage shows above the shade");
        int a1 = alphaAt(step, 360, 900), a2 = alphaAt(step, 360, 1270);
        assertTrue(a1 > 0 && a1 < a2 && a2 >= 140 && a2 <= 160, "a soft ramp (alpha " + a1 + " -> " + a2 + "), not a solid band");
        assertTrue(lit(step, 100, 1030, 620, 1070, ShortLooks.YELLOW, 4) > 200, "yellow marker strip under the caption");
        assertTrue(lit(step, 200, 925, 520, 985, ShortLooks.YELLOW, 4) > 150, "yellow STEP 03");
        var title = LOOKS.title(look, "크림 리조또", 10, 10, "", labels, facts(10), true);
        assertTrue(lit(title, 60, 240, 660, 350, ShortLooks.YELLOW, 4) > 800, "yellow title");
        assertTrue(lit(title, 60, 240, 660, 350, Color.BLACK, 0) > 800, "with a thick black outline");
    }

    @Test void magazineHasAThinWhiteFrameAndLeftAlignedBigTextOnADimmedPicture() {
        Look look = Look.of("magazine");
        var labels = labels(10);
        for (var card : List.of(LOOKS.title(look, "크림 리조또", 10, 10, "", labels, facts(10), true), LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true), LOOKS.end(look, "크림 리조또", true, "", 10, 10, facts(10)))) {
            assertTrue(at(card, 25, 600, Color.WHITE, 0) && at(card, 695, 600, Color.WHITE, 0) && at(card, 360, 25, Color.WHITE, 0) && at(card, 360, 1255, Color.WHITE, 0), "the frame");
            assertEquals(38, alphaAt(card, 360, 640), 2, "the picture is 15 % darker");
        }
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertTrue(lit(step, 48, 990, 300, 1100, Color.WHITE, 0) > 300, "03 in white, at the left");
        assertTrue(at(step, 150, 1120, Color.WHITE, 0), "the short rule under the number");
        var ink = new ArrayList<Rectangle2D>();
        LOOKS.title(look, "크림 리조또", 10, 10, "", labels, facts(10), true, ink);
        assertTrue(ink.stream().anyMatch(b -> b.getMinX() >= 47 && b.getMinX() <= 56 && b.getMinY() >= 100 && b.getMinY() <= 140), "the big title starts at the left margin");
    }

    @Test void neonDimsThePictureAndGlows() {
        Look look = Look.of("neon");
        var labels = labels(10);
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertEquals(115, alphaAt(step, 5, 5), 2, "45 % darker");
        // around the big 03 (pink) the card has a soft see-through pink halo; far from any text it has only the dimming
        int near = 0;
        for (int y = 880; y < 1060; y += 4) for (int x = 200; x < 520; x += 4) {
            int p = step.getRGB(x, y);
            int a = p >>> 24, r = (p >> 16) & 255, g = (p >> 8) & 255;
            if (a > 120 && a < 255 && r > g + 40) near++;
        }
        assertTrue(near > 100, "pink glow pixels " + near);
        assertTrue(lit(step, 250, 880, 480, 1040, Color.WHITE, 0) > 300, "white-hot letters");
    }

    @Test void counterHasTheBigOrangeNumberAndTheTotal() {
        Look look = Look.of("counter");
        var labels = labels(10);
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertTrue(lit(step, 30, 780, 280, 1040, ShortLooks.ORANGE, 0) > 3000, "the big 3");
        assertTrue(lit(step, 250, 975, 420, 1045, Color.WHITE, 0) > 80, "/ 10");
        assertEquals(0, alphaAt(step, 360, 500), "the shade starts at 600");
        assertTrue(alphaAt(step, 360, 1275) >= 220, "and is dark at the bottom");
        // two digits stay inside the right margin together with the total
        var ink = new ArrayList<Rectangle2D>();
        var twenty = labels(20);
        for (int i = 0; i < 20; i++) LOOKS.step(look, i, twenty, 10, facts(20), "크림 리조또", true, ink);
        for (var b : ink) assertTrue(b.getMaxX() <= 676, "20 steps still fit: " + b.getMaxX());
    }

    @Test void stickersAreTiltedRoundedLabelsInTheMockupsColours() {
        Look look = Look.of("sticker");
        var labels = labels(10);
        var title = LOOKS.title(look, "크림 리조또", 10, 10, "", labels, facts(10), true);
        assertTrue(lit(title, 40, 220, 680, 380, ShortLooks.STICKER_YELLOW, 4) > 2500, "yellow dish sticker");
        assertTrue(lit(title, 300, 380, 700, 500, ShortLooks.STICKER_PINK, 4) > 800, "pink sticker");
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertTrue(lit(step, 20, 880, 380, 980, ShortLooks.STICKER_GREEN, 4) > 1000, "green STEP sticker");
        assertTrue(lit(step, 80, 1010, 640, 1110, Color.WHITE, 0) > 2000, "white caption sticker");
        assertEquals(0, alphaAt(step, 360, 300), "nothing else on the footage");
    }

    @Test void polaroidHasAPaperFrameAndAWindowForTheFootage() {
        Look look = Look.of("polaroid");
        var labels = labels(10);
        for (var card : List.of(LOOKS.title(look, "크림 리조또", 10, 10, "", labels, facts(10), true), LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true), LOOKS.end(look, "크림 리조또", true, "", 10, 10, facts(10)))) {
            assertTrue(at(card, 10, 10, ShortLooks.PAPER, 0), "cream paper");
            assertEquals(0, alphaAt(card, 360, 560), "the footage shows through the window");
            assertEquals(0, alphaAt(card, 60, 260), "from the window's corner");
            assertEquals(0, alphaAt(card, 659, 859), "to the opposite corner");
            assertEquals(255, alphaAt(card, 50, 560), "the paper around it");
            assertEquals(255, alphaAt(card, 360, 900), "and below it");
            assertTrue(at(card, 100, 240, ShortLooks.PAPER_EDGE, 2), "the thin photo-paper edge");
        }
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertTrue(lit(step, 100, 1010, 620, 1070, ShortLooks.RUST, 6) > 100, "STEP 03 / 10 in rust");
    }

    @Test void timelineLeavesTheFootageAndPutsTheStepAndItsTimeAboveTheDots() {
        Look look = Look.of("timeline");
        var labels = labels(10);
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        assertEquals(0, alphaAt(step, 360, 700));
        assertTrue(lit(step, 60, 985, 330, 1040, ShortLooks.ORANGE, 4) > 150, "3단계 · 1:33 in orange");
        assertTrue(lit(step, 60, 1060, 660, 1120, Color.WHITE, 0) > 300, "the step name in white");
        assertTrue(at(step, 380, 1200, Color.WHITE, 0) || at(step, 380, 1199, Color.WHITE, 0), "the white line the dots sit on");
        // without a time stamp from the app there is no time text, only the step
        var bare = LOOKS.step(look, 2, labels, 10, Facts.NONE, "크림 리조또", true);
        assertTrue(lit(bare, 60, 985, 330, 1040, ShortLooks.ORANGE, 4) > 100);
        assertTrue(lit(bare, 200, 985, 330, 1040, ShortLooks.ORANGE, 4) < lit(step, 200, 985, 330, 1040, ShortLooks.ORANGE, 4), "no 1:33");
    }

    @Test void wideHasSoftShadesAndTwoThinYellowRulesAroundItsTitle() {
        Look look = Look.of("wide");
        var labels = labels(10);
        var step = LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true);
        int top = alphaAt(step, 360, 2), mid = alphaAt(step, 360, 640), bottom = alphaAt(step, 360, 1275);
        assertTrue(top >= 160 && top <= 175 && mid == 0 && bottom >= 160 && bottom <= 175, "dark fades at both ends, nothing between: " + top + " " + mid + " " + bottom);
        assertTrue(alphaAt(step, 360, 300) < 15 && alphaAt(step, 360, 330) == 0, "the top shade fades out by y=320");
        assertTrue(alphaAt(step, 360, 100) > alphaAt(step, 360, 200), "softly, not as a band");
        assertTrue(at(step, 100, 70, ShortLooks.YELLOW, 2) && at(step, 100, 168, ShortLooks.YELLOW, 2), "the two rules");
        assertFalse(at(step, 30, 70, ShortLooks.YELLOW, 2), "with 60 px side margins");
        var end = LOOKS.end(look, "크림 리조또", true, "", 10, 10, facts(10));
        assertTrue(at(end, 100, 60, ShortLooks.YELLOW, 2) && at(end, 100, 186, ShortLooks.YELLOW, 2), "the ending's rules sit further apart");
        // titles stay between the rules
        var ink = new ArrayList<Rectangle2D>();
        LOOKS.title(look, LONG_DISH, 10, 10, "", labels, facts(10), true, ink);
        LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true, ink);
        for (var b : ink) if (b.getMaxY() < 200) assertTrue(b.getMinX() >= 60 && b.getMaxX() <= 660 && b.getMinY() >= 72 && b.getMaxY() <= 166, "the wide title is inside the rules: " + b);
        // a 28-character name needs more than one line and still stays between the rules (70..168)
        var tall = new ArrayList<Rectangle2D>();
        LOOKS.title(look, LONG_DISH, 10, 10, "", labels, facts(10), true, tall);
        assertTrue(tall.stream().filter(b -> b.getMaxY() < 175).count() >= 2, "the name is wrapped");
    }

    /** 위아래 글자 자리의 합친 상자(테두리 포함). 첫 장면 제목은 아래 노란 줄 밑에 그려지는 소개 글(y 186 이후)과 따로 보려고 y 175 위쪽 것만 모은다. */
    static Rectangle2D titleBox(List<Rectangle2D> ink) {
        Rectangle2D all = null;
        for (var b : ink) if (b.getMaxY() < 175) { if (all == null) all = new Rectangle2D.Double(b.getX(), b.getY(), b.getWidth(), b.getHeight()); else all.add(b); }
        return all;
    }

    // S15P31E109-801: 첫 장면의 요리 이름은 시안의 영문 제목 자리(위쪽 기준 84)에 그대로 놓여 한 줄이면 두 노란 줄(70·168)의 가운데보다 11 px 위쪽에 있었다
    // (이름이 길어 글자가 38 px 로 줄면 16 px). 지금은 그려지는 글자의 위아래를 재서 줄 사이 세로 한가운데(119)에 놓는다.
    @Test void theWideOpeningsNameIsFullyVisibleAndCentredBetweenTheRulesWhateverItsLength() {
        Look look = Look.of("wide");
        var labels = labels(10);
        var names = List.of("소불고기", "크림 리조또", "불고기", "가", "A", "Pasta", "소불고기 정식", "토마토 달걀 볶음", "김치 볶음밥 만들기", "알리오 올리오 파스타",
            "Spaghetti alla Carbonara (gyoza)", "닭볶음탕 (2인분)", LONG_DISH, LONGEST_DISH, "가".repeat(40), "A".repeat(40), "가".repeat(300));
        for (String dish : names) for (String hook : List.of("", LONG_HOOK)) {
            var ink = new ArrayList<Rectangle2D>();
            LOOKS.title(look, dish, 10, 10, hook, labels, facts(10), true, ink);
            Rectangle2D t = titleBox(ink);
            assertNotNull(t, dish);
            String where = dish + ": the name is drawn at x " + t.getMinX() + ".." + t.getMaxX() + ", y " + t.getMinY() + ".." + t.getMaxY();
            // fully visible: on the screen, inside the 60 px side margins of the rules, and between the two rules (3 px thick at y 70 and 168)
            assertTrue(t.getMinX() >= 60 && t.getMaxX() <= 660, where);
            assertTrue(t.getMinY() >= 72 && t.getMaxY() <= 166, where);
            // centred: the middle of what is drawn is the middle of the rules
            assertEquals(119.0, t.getCenterY(), 1.0, where);
        }
        // a short one-line name keeps well clear of both rules (it used to be 10 px under the upper rule and 32 px above the lower)
        for (String dish : List.of("소불고기", "크림 리조또", "불고기", "가", "A", "Pasta")) {
            var ink = new ArrayList<Rectangle2D>();
            LOOKS.title(look, dish, 10, 10, "", labels, facts(10), true, ink);
            Rectangle2D t = titleBox(ink);
            assertTrue(t.getMinY() - 71 >= 18 && 167 - t.getMaxY() >= 18, dish + ": " + (t.getMinY() - 71) + " above, " + (167 - t.getMaxY()) + " below");
        }
        // no name, nothing drawn for it (it used to record an empty box at the top corner)
        var none = new ArrayList<Rectangle2D>();
        LOOKS.title(look, "", 10, 10, "", labels, facts(10), true, none);
        assertNull(titleBox(none));
        // the step and ending titles are not part of this: they stay at the mockup's own spots
        var step = new ArrayList<Rectangle2D>();
        LOOKS.step(look, 2, labels, 10, facts(10), "크림 리조또", true, step);
        assertEquals(81, titleBox(step).getMinY(), 1.5);
        assertEquals(133, titleBox(step).getMaxY(), 1.5);
        var end = new ArrayList<Rectangle2D>();
        LOOKS.end(look, "크림 리조또", true, "", 10, 10, facts(10), end);
        assertEquals(73, titleBox(end).getMinY(), 1.5);
        assertEquals(159, titleBox(end).getMaxY(), 1.5);
    }

    @Test void cardsAreDeterministic() {
        for (String k : KEYS) {
            Look look = Look.of(k);
            var a = LOOKS.step(look, 2, labels(10), 10, facts(10), "크림 리조또", true);
            var b = LOOKS.step(look, 2, labels(10), 10, facts(10), "크림 리조또", true);
            assertArrayEquals(a.getRGB(0, 0, 720, 1280, null, 0, 720), b.getRGB(0, 0, 720, 1280, null, 0, 720), k);
        }
    }
}
