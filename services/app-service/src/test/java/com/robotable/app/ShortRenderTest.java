package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.multipart.MultipartFile;

import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortRender.Look;
import com.robotable.app.ShortRender.Plan;

/**
 * S15P31E109-531: words stay whole when wrapped, and a landscape photo fills the 9:16 short.
 * S15P31E109-534: every step is a moving clip made from a burst of frames. S15P31E109-747: the eight designs themselves are tested in ShortLooksTest.
 */
class ShortRenderTest {
    static final List<String> BULGOGI = List.of("팬에 기름 두르기", "양파·고추·마늘 볶기", "양념 소고기 투하", "팽이버섯 넣고 마무리");
    static final Facts FACTS = new Facts("쉬움", "2", "2026-11-09", List.of(20, 75, 140, 200));

    // -531: the short goes out at full HD (1080x1920) with a high-profile encode; positions above are read back at 720x1280
    @Test void theShortGoesOutAtFullHd() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        Path work = Files.createTempDirectory("short531hd");
        Path dir = Files.createTempDirectory("short531in");
        BufferedImage ph = new BufferedImage(1920, 1080, BufferedImage.TYPE_INT_RGB);
        ImageIO.write(ph, "jpg", dir.resolve("a.jpg").toFile());
        List<MultipartFile> images = List.of(new MockMultipartFile("image", "a.jpg", "image/jpeg", Files.readAllBytes(dir.resolve("a.jpg"))));
        byte[] mp4 = new ShortRender(null, null, "ffmpeg").make(work, "불고기", 4, List.of("양파 볶기"), images, true, Look.of("speed"), "", "");
        Path f = dir.resolve("hd.mp4"); Files.write(f, mp4);
        var p = new ProcessBuilder("ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height,profile", "-of", "csv=p=0", f.toString()).redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes()).trim();
        assertTrue(p.waitFor(30, TimeUnit.SECONDS));
        assertEquals("High,1080,1920", out);
    }

    @Test void aOneLetterWordStaysWithTheWordBefore() {
        assertEquals(List.of("불고기", "이렇게", "하면", "4분 컷"), ShortRender.words("불고기 이렇게 하면 4분 컷"));
        assertEquals(List.of("양파", "볶기"), ShortRender.words("  양파   볶기 "));
        assertEquals(List.of("컷"), ShortRender.words("컷"));
    }

    // renders a real short when -DshortPhotos=<folder with landscape .jpg> is given (ffmpeg on PATH); writes short-531.mp4 there
    @Test void aLandscapePhotoFillsTheScreen() throws Exception {
        String dir = System.getProperty("shortPhotos");
        Assumptions.assumeTrue(dir != null, "set -DshortPhotos to render");
        Path in = Path.of(dir);
        List<MultipartFile> images = new ArrayList<>();
        List<Path> jpgs;
        try (var s = Files.list(in)) { jpgs = s.filter(p -> p.toString().endsWith(".jpg")).sorted().toList(); }
        for (Path p : jpgs) images.add(new MockMultipartFile("image", p.getFileName().toString(), "image/jpeg", Files.readAllBytes(p)));
        List<String> labels = List.of("팬 달구고 기름 두르기", "양파 고추 마늘 볶기", "양념 소고기 넣고 볶기", "팽이버섯 넣고 익히기").subList(0, images.size());
        ShortRender r = new ShortRender(null, null, "ffmpeg");
        Path work = Files.createTempDirectory("short531");
        byte[] mp4 = r.make(work, "불고기", 4, labels, images, true, Look.of("speed"), "불고기 이렇게 하면 4분 컷", "저장해두고 오늘 바로 해보세요");
        assertTrue(mp4.length > 10_000);
        Files.write(in.resolve("short-531.mp4"), mp4);
    }

    // ---------- 스타일 시안 (S15P31E109-534) ----------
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

    @Test void everyLookDrawsItsOwnCardsThroughTheRenderer() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        var out = Path.of("target", "style-cards");
        Files.createDirectories(out);
        var all = new ArrayList<Integer>();
        for (String k : Look.KEYS) {
            Look look = Look.of(k);
            assertEquals(k, look.key());
            var cards = r.cards("불고기", 4, BULGOGI, true, look, "", "저장해두고 오늘 바로 해보세요", FACTS);
            assertEquals(BULGOGI.size() + 2, cards.size());
            for (int i = 0; i < cards.size(); i++) {
                assertEquals(720, cards.get(i).getWidth());
                assertEquals(1280, cards.get(i).getHeight());
                ImageIO.write(cards.get(i), "png", out.resolve(k + "_" + (i == 0 ? "title" : i == cards.size() - 1 ? "end" : "step" + i) + ".png").toFile());
                all.add(java.util.Arrays.hashCode(cards.get(i).getRGB(0, 0, 720, 1280, null, 0, 720)));
            }
            // the old signatures (no mark flag, no facts) that the Instagram story card still uses keep working
            assertNotNull(r.titleCard("불고기", 4, 4, look, "", BULGOGI));
            assertNotNull(r.stepCard(1, BULGOGI, look, 4));
            assertNotNull(r.endCard("불고기", true, look, ""));
        }
        assertEquals(8 * (BULGOGI.size() + 2), new java.util.HashSet<>(all).size(), "every card is different");
    }

    /** the footage must stay visible: the designs dim or cover only part of it (the polaroid shows it in its 600x600 window) */
    @Test void everyStepCardLeavesTheFootageVisible() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        for (String k : Look.KEYS) {
            var card = r.stepCard(1, List.of("기름 두르기", "양파 넣고 투명해질 때까지 볶기", "밥 넣기"), Look.of(k), 5);
            int clear = 0, all = 0;
            for (int y = 0; y < 1280; y += 4) for (int x = 0; x < 720; x += 4) { all++; if ((card.getRGB(x, y) >>> 24) < 255) clear++; }
            // magazine and neon dim the whole picture (alpha 38 and 115): it still shows through
            assertTrue(clear > all * (k.equals("polaroid") ? 0.35 : 0.55), k + " hides the footage: " + clear + " of " + all + " samples see-through");
        }
    }

    // ---------- 움직이는 클립 (S15P31E109-534) ----------
    static boolean ffmpegOk() {
        try {
            var p = new ProcessBuilder("ffmpeg", "-version").redirectErrorStream(true).start();
            p.getInputStream().readAllBytes();
            return p.waitFor(20, TimeUnit.SECONDS) && p.exitValue() == 0;
        } catch (Exception e) { return false; }
    }

    static byte[] jpeg(BufferedImage im) throws Exception {
        var bo = new ByteArrayOutputStream(); ImageIO.write(im, "jpg", bo); return bo.toByteArray();
    }

    /** a dark frame with a white square at (x, y) */
    static MultipartFile frame(int w, int h, int x, int y, String name) throws Exception {
        var im = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics(); g.setColor(new Color(40, 40, 40)); g.fillRect(0, 0, w, h);
        g.setColor(Color.WHITE); g.fillRect(x, y, 80, 80); g.dispose();
        return new MockMultipartFile(name, name + ".jpg", "image/jpeg", jpeg(im));
    }

    /** the centre of the bright pixels in a band of the picture, or -1 when there are none */
    static double brightX(BufferedImage im, int y0, int y1) {
        double sum = 0; int n = 0;
        for (int y = y0; y < y1; y += 2) for (int x = 0; x < im.getWidth(); x += 2) {
            int p = im.getRGB(x, y);
            if (((p >> 16) & 255) > 200 && ((p >> 8) & 255) > 200 && (p & 255) > 200) { sum += x; n++; }
        }
        return n == 0 ? -1 : sum / n;
    }

    static BufferedImage grab(Path mp4, double t, Path png) throws Exception {
        var p = new ProcessBuilder("ffmpeg", "-v", "error", "-y", "-ss", String.valueOf(t), "-i", mp4.toString(), "-frames:v", "1", "-vf", "scale=" + ShortRender.W + ":" + ShortRender.H, png.toString()).redirectErrorStream(true).start();
        p.getInputStream().readAllBytes();
        assertTrue(p.waitFor(30, TimeUnit.SECONDS) && p.exitValue() == 0, "ffmpeg could not read frame at " + t);
        return ImageIO.read(png.toFile());
    }

    @Test void aBurstOfFramesBecomesAMovingClipAndAPhotoStaysAStill() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        // step 1: 10 frames, the square slides right (a moving clip). step 2: one photo (the old way): a still that only zooms.
        List<MultipartFile> slide = new ArrayList<>();
        for (int i = 0; i < 10; i++) slide.add(frame(360, 640, 20 + i * 26, 200, "f" + i));
        List<List<MultipartFile>> clips = List.of(slide, List.of(frame(360, 640, 140, 200, "still")));
        var r = new ShortRender(null, null, "ffmpeg");
        Path work = Files.createTempDirectory("short534");
        Look look = Look.of("retro");   // its step cards draw nothing over the middle of the picture (only a shade and the caption low down)
        var plan = new Plan("테스트 요리", 2, List.of("옮겨 가기", "가만히 있기"), clips, false, look, "", "", Facts.NONE);
        byte[] mp4 = r.make(work, plan);
        assertEquals("ftyp", new String(mp4, 4, 4, java.nio.charset.StandardCharsets.US_ASCII));
        Path file = work.resolve("check.mp4"); Files.write(file, mp4);
        // segments: title 2.0 s (the last clip = the still), step 1 = 2.0..3.8 s, step 2 = 3.8..5.6 s, ending
        double early = brightX(grab(file, 2.2, work.resolve("a.png")), 380, 600), late = brightX(grab(file, 3.6, work.resolve("b.png")), 380, 600);
        assertTrue(early > 0 && late > 0, "the square is on screen");
        assertTrue(late - early > 250, "the square moved right: " + early + " -> " + late);
        double still1 = brightX(grab(file, 4.0, work.resolve("c.png")), 380, 600), still2 = brightX(grab(file, 5.4, work.resolve("d.png")), 380, 600);
        assertTrue(Math.abs(still1 - still2) < 30, "a single photo does not slide: " + still1 + " vs " + still2);
    }

    /** every one of the eight looks goes through the real ffmpeg graph: the card lands on the footage, the polaroid keeps the footage in its window */
    @Test void everyLookIsMadeIntoARealShortWithItsCardOnTheFootage() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        var r = new ShortRender(null, null, "ffmpeg");
        for (String k : Look.KEYS) {
            List<List<MultipartFile>> clips = new ArrayList<>();
            for (int s = 0; s < 2; s++) { List<MultipartFile> f = new ArrayList<>(); for (int i = 0; i < 4; i++) f.add(frame(360, 640, 20 + i * 40, 200 + s * 60, "k" + s + "_" + i)); clips.add(f); }
            Look look = Look.of(k);
            var plan = new Plan("불고기", 2, List.of("양파 볶기", "고기 넣기"), clips, true, look, "", "", FACTS);
            Path work = Files.createTempDirectory("short747" + k);
            var made = r.compose(work, plan, ShortVoice.Narration.none("off"));
            assertEquals(ShortRender.total(2, look), made.seconds(), 1e-9, k);
            assertEquals("ftyp", new String(made.mp4(), 4, 4, java.nio.charset.StandardCharsets.US_ASCII), k);
            Path file = work.resolve("look.mp4"); Files.write(file, made.mp4());
            // the middle of step 1's slot
            var im = grab(file, 2.0 + look.step() / 2, work.resolve("step1.png"));
            assertEquals(720, im.getWidth());
            assertEquals(1280, im.getHeight());
            switch (k) {
                case "polaroid" -> {
                    assertTrue(at(im, 30, 30, ShortLooks.PAPER, 14), "cream paper around the photo window");
                    assertFalse(at(im, 360, 560, ShortLooks.PAPER, 40), "and the footage inside the window, not paper");
                    assertTrue(at(im, 360, 920, ShortLooks.PAPER, 14), "paper below the window");
                }
                case "retro" -> assertTrue(at(im, 100, 5, ShortLooks.YELLOW, 30) && !at(im, 600, 5, ShortLooks.YELLOW, 30), "the bar is filled to half at step 1 of 2");
                case "timeline" -> {
                    var d = ShortLooks.timelineDots(2);
                    assertTrue(at(im, Math.round(d.x()[0]), 1200, ShortLooks.ORANGE, 40), "first dot filled");
                    assertFalse(at(im, Math.round(d.x()[1]), 1200, ShortLooks.ORANGE, 60), "second dot still empty");
                }
                case "magazine" -> assertTrue(at(im, 25, 600, Color.WHITE, 30), "the white frame");
                case "wide" -> assertTrue(at(im, 100, 70, ShortLooks.YELLOW, 40), "a yellow rule");
                default -> { /* neon, counter, sticker: drawn text and shapes, checked by ShortLooksTest */ }
            }
        }
    }

    @Test void framesOfOneStepMustMatch() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        Path work = Files.createTempDirectory("short534b");
        var odd = List.<MultipartFile>of(frame(360, 640, 10, 10, "a"), frame(320, 640, 10, 10, "b"));
        var ex = assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> r.store(work, 0, odd));
        assertEquals(422, ex.getStatusCode().value());
        var png = new MockMultipartFile("x", "x.txt", "text/plain", "<html>not a picture</html>".getBytes());
        assertEquals(415, assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> r.store(work, 1, List.of(png))).getStatusCode().value());
    }

    @Test void theFrameRateIsAnExactFraction() {
        assertEquals("1600/260", ShortRender.rate(16, 2.6));
        assertEquals("1600/180", ShortRender.rate(16, 1.8));
        assertEquals("1000/320", ShortRender.rate(10, 3.2));
    }

    /** the number of picture frames ffprobe counts in the clip */
    static long framesOf(Path mp4) throws Exception {
        var p = new ProcessBuilder("ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", mp4.toString()).redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes()).strip();
        p.waitFor(30, TimeUnit.SECONDS);
        return Long.parseLong(out);
    }

    @Test void tenStepsStayOnThePlanFrameForFrame() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        // the caption overlay drops the last frame of every slot; each slot is held and cut to its exact frames, so twelve slots
        // (the opening, ten steps and the ending) still come out on the planned length, and with the voice too
        List<List<MultipartFile>> clips = new ArrayList<>();
        for (int s = 0; s < 10; s++) { List<MultipartFile> f = new ArrayList<>(); for (int i = 0; i < 4; i++) f.add(frame(180, 320, 10 + i * 30, 100 + s * 8, "t" + s + "_" + i)); clips.add(f); }
        var labels = new ArrayList<String>(); for (int s = 0; s < 10; s++) labels.add("단계 " + (s + 1));
        var r = new ShortRender(null, null, "ffmpeg");
        var plan = new Plan("열 단계", 3, labels, clips, true, Look.of("speed"), "", "", Facts.NONE);
        Path work = Files.createTempDirectory("short534t");
        var silent = r.compose(work, plan, ShortVoice.Narration.none("off"));
        assertEquals(2.0 + 1.8 * 10 + 2.0, silent.seconds(), 1e-9);
        Path a = work.resolve("ten.mp4"); Files.write(a, silent.mp4());
        assertEquals(Math.round(silent.seconds() * 30), framesOf(a), "every slot has exactly its frames");
        // every slot has a line, two of them too long for their slot
        var takes = new ArrayList<ShortVoice.Take>();
        for (int slot = 0; slot < 12; slot++) takes.add(ShortVoice.trim(slot, ShortVoice.tone(slot == 4 || slot == 9 ? 2.4 : 0.9, 250, 100)));
        var voiced = r.compose(Files.createTempDirectory("short534u"), plan, new ShortVoice.Narration(takes, "ok", "Zephyr"));
        assertTrue(voiced.seconds() > silent.seconds() + 0.2, "the two long lines stretched their slots");
        Path b = work.resolve("ten_voice.mp4"); Files.write(b, voiced.mp4());
        assertEquals(Math.round(voiced.seconds() * 30), framesOf(b), 1, "frame for frame again");
        assertEquals(voiced.seconds(), lengthOf(b), 0.06);
        // the pictures change exactly at the slot starts: just before a slot starts the clip still shows the step before, just after it
        // the new step (each step's footage has its white square at its own height, 32 px lower per step in the 720x1280 picture)
        List<Double> slots = voiced.slots();
        double[] startAt = new double[slots.size()];
        for (int k = 1; k < startAt.length; k++) startAt[k] = startAt[k - 1] + slots.get(k - 1);
        for (int step : new int[] {3, 5, 8, 10}) {
            double before = squareTop(grab(b, startAt[step] - 0.12, work.resolve("before" + step + ".png"))), after = squareTop(grab(b, startAt[step] + 0.12, work.resolve("after" + step + ".png")));
            assertEquals(400 + 32 * (step - 2), before, 14, "just before step " + step + " the picture still shows step " + (step - 1));
            assertEquals(400 + 32 * (step - 1), after, 14, "just after it shows step " + step);
        }
    }

    /** the top edge of the white square in the middle band of the picture (-1: none) */
    static int squareTop(BufferedImage im) {
        for (int y = 250; y < 900; y += 2) for (int x = 0; x < im.getWidth(); x += 4) {
            int p = im.getRGB(x, y);
            if (((p >> 16) & 255) > 215 && ((p >> 8) & 255) > 215 && (p & 255) > 215) return y;
        }
        return -1;
    }

    @Test void aVoiceThatCannotBeMixedFallsBackToASilentShortAndABadPhotoIsStillAnError() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        List<MultipartFile> a = new ArrayList<>(), b = new ArrayList<>();
        for (int i = 0; i < 6; i++) { a.add(frame(360, 640, 20 + i * 40, 200, "a" + i)); b.add(frame(360, 640, 220 - i * 40, 200, "b" + i)); }
        var r = new ShortRender(null, null, "ffmpeg");
        var plan = new Plan("대체 시험", 2, List.of("하나", "둘"), List.of(a, b), false, Look.of("magazine"), "", "", Facts.NONE);
        // one good line and one that ffmpeg cannot read (stands for a sound graph an older ffmpeg refuses): the short still comes out, silent
        var broken = new ShortVoice.Narration(List.of(ShortVoice.trim(0, ShortVoice.tone(0.8, 440, 100)), new ShortVoice.Take(1, "this is not a wav file".getBytes(), 1.0)), "ok", "Aoede");
        Path work = Files.createTempDirectory("short534f");
        var out = r.composeSafely(work, plan, broken);
        assertFalse(out.narration().spoken(), "the voice is dropped");
        assertEquals("error", out.narration().status(), "and the app can say so");
        assertEquals("", out.narration().voice());
        assertEquals("ftyp", new String(out.made().mp4(), 4, 4, java.nio.charset.StandardCharsets.US_ASCII));
        assertEquals(2.0 + 3.0 + 3.0 + 2.0, out.made().seconds(), 0.001, "the plain length: no slot was stretched for the lost lines");
        Path file = work.resolve("fallback.mp4"); Files.write(file, out.made().mp4());
        assertTrue(loud(file, 0, 9.5) < 0.001, "silent");
        // a good narration is kept as it is
        var good = new ShortVoice.Narration(List.of(ShortVoice.trim(0, ShortVoice.tone(0.8, 440, 100))), "ok", "Aoede");
        var kept = r.composeSafely(Files.createTempDirectory("short534g"), plan, good);
        assertSame(good, kept.narration());
        // frames that do not match are the person's problem, not the sound's: no silent second try, the same error
        var odd = new Plan("대체 시험", 1, List.of("하나"), List.of(List.of(frame(360, 640, 1, 1, "x"), frame(320, 640, 1, 1, "y"))), false, Look.of("magazine"), "", "", Facts.NONE);
        var ex = assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> r.composeSafely(Files.createTempDirectory("short534h"), odd, good));
        assertEquals(422, ex.getStatusCode().value());
        assertFalse(ex instanceof ShortRender.FfmpegFailed);
    }

    // ---------- 눈으로 보기 (켜려면 -D 로 폴더를 준다) ----------
    // -DshortSheets=<out> -DshortBackdrop=<a .jpg frame>: every look's opening, steps and ending over that frame as PNGs
    @Test void renderCardSheets() throws Exception {
        String out = System.getProperty("shortSheets"), back = System.getProperty("shortBackdrop");
        Assumptions.assumeTrue(out != null && back != null, "set -DshortSheets and -DshortBackdrop to render");
        Files.createDirectories(Path.of(out));
        BufferedImage frame = ImageIO.read(Path.of(back).toFile());
        var r = new ShortRender(null, null, "ffmpeg");
        for (String k : Look.KEYS) {
            Look look = Look.of(k);
            var cards = r.cards("불고기", 4, BULGOGI, true, look, "", "저장해두고 오늘 바로 해보세요", FACTS);
            for (int i = 0; i < cards.size(); i++) {
                var im = new BufferedImage(720, 1280, BufferedImage.TYPE_INT_RGB);
                var g = im.createGraphics();
                g.setRenderingHint(java.awt.RenderingHints.KEY_INTERPOLATION, java.awt.RenderingHints.VALUE_INTERPOLATION_BICUBIC);
                var box = look.area();
                double s = Math.max((double) box.w() / frame.getWidth(), (double) box.h() / frame.getHeight());
                int dw = (int) Math.round(frame.getWidth() * s), dh = (int) Math.round(frame.getHeight() * s);
                g.setClip(box.x(), box.y(), box.w(), box.h());
                g.drawImage(frame, box.x() + (box.w() - dw) / 2, box.y() + (box.h() - dh) / 2, dw, dh, null);
                g.setClip(null);
                g.drawImage(cards.get(i), 0, 0, null);
                g.dispose();
                ImageIO.write(im, "png", Path.of(out, k + "_" + i + ".png").toFile());
            }
        }
    }

    // -DshortBursts=<folder with 0/, 1/, ... holding .jpg frames in play order> -DshortOut=<out> [-DshortLooks=retro,neon]: the looks as real MP4s
    // add -DttsKeyFile=<file holding a Google TTS key> to put the spoken lines in too (about 100 characters per look; the key is never printed),
    // and -DshortVoices=speed:Puck,vlog:Achird to pick the voices by voice family (Look.persona(); the look's own voice otherwise)
    @Test void renderSampleShorts() throws Exception {
        String dir = System.getProperty("shortBursts"), out = System.getProperty("shortOut");
        Assumptions.assumeTrue(dir != null && out != null && ffmpegOk(), "set -DshortBursts and -DshortOut to render");
        Files.createDirectories(Path.of(out));
        List<List<MultipartFile>> clips = new ArrayList<>();
        for (int i = 0; Files.isDirectory(Path.of(dir, String.valueOf(i))); i++) {
            List<Path> jpgs;
            try (var s = Files.list(Path.of(dir, String.valueOf(i)))) { jpgs = s.filter(p -> p.toString().endsWith(".jpg")).sorted().toList(); }
            List<MultipartFile> frames = new ArrayList<>();
            for (Path p : jpgs) frames.add(new MockMultipartFile("frame_" + i, p.getFileName().toString(), "image/jpeg", Files.readAllBytes(p)));
            clips.add(frames);
        }
        var r = new ShortRender(null, null, "ffmpeg");
        String keyFile = System.getProperty("ttsKeyFile");
        ShortVoice voice = keyFile == null ? null : new ShortVoice(null, Files.readString(Path.of(keyFile)).strip(), 20000, 4000, "https://texttospeech.googleapis.com");
        java.util.Map<String, String> picks = new java.util.HashMap<>();
        for (String kv : System.getProperty("shortVoices", "").split(",")) if (kv.contains(":")) picks.put(kv.split(":")[0], kv.split(":")[1]);
        List<String> labels = BULGOGI.subList(0, clips.size());
        for (String k : System.getProperty("shortLooks", String.join(",", Look.KEYS)).split(",")) {
            Path work = Files.createTempDirectory("sample");
            long t0 = System.nanoTime();
            var facts = new Facts("쉬움", "2", "2026-11-09", List.of(20, 75, 140, 200).subList(0, clips.size()));
            ShortVoice.Narration nar = ShortVoice.Narration.none("off");
            if (voice != null) nar = voice.narrate(null, Look.of(k).persona(), picks.getOrDefault(Look.of(k).persona(), ""), ShortCaptions.spoken(Look.of(k).persona(), "불고기", 4, labels, "", "", facts));
            var made = r.compose(work, new Plan("불고기", 4, labels, clips, true, Look.of(k), "", "", facts), nar);
            System.out.printf("%s: %d KB, %.1f s, voice %s %s, %d ms%n", k, made.mp4().length / 1024, made.seconds(), nar.status(), nar.voice(), (System.nanoTime() - t0) / 1_000_000);
            String name = "short_" + k + (nar.spoken() ? "_" + nar.voice() : "");
            Files.write(Path.of(out, name + ".mp4"), made.mp4());
            Files.writeString(Path.of(out, name + ".slots"), made.slots().stream().map(String::valueOf).collect(java.util.stream.Collectors.joining(",")));   // slot lengths: where each step starts
        }
    }

    // ---------- 음성 (S15P31E109-534) ----------
    /** the clip's length in seconds as ffmpeg reports it ("Duration: 00:00:10.45"), or -1 */
    static double lengthOf(Path mp4) throws Exception {
        var p = new ProcessBuilder("ffmpeg", "-hide_banner", "-i", mp4.toString()).redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes());
        p.waitFor(20, TimeUnit.SECONDS);
        var m = java.util.regex.Pattern.compile("Duration: (\\d+):(\\d+):(\\d+\\.\\d+)").matcher(out);
        return m.find() ? Integer.parseInt(m.group(1)) * 3600 + Integer.parseInt(m.group(2)) * 60 + Double.parseDouble(m.group(3)) : -1;
    }

    /** loudness (RMS, 0..1) of the sound track between two times */
    static double loud(Path mp4, double from, double to) throws Exception {
        var p = new ProcessBuilder("ffmpeg", "-v", "error", "-i", mp4.toString(), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-").start();
        byte[] raw = p.getInputStream().readAllBytes();
        p.waitFor(30, TimeUnit.SECONDS);
        int a = (int) (from * 8000) * 2, b = Math.min(raw.length, (int) (to * 8000) * 2);
        double sum = 0; int n = 0;
        for (int i = a; i + 1 < b; i += 2) { double v = (short) ((raw[i] & 255) | (raw[i + 1] << 8)) / 32768.0; sum += v * v; n++; }
        return n == 0 ? 0 : Math.sqrt(sum / n);
    }

    @Test void aSpokenLineIsMixedInAtItsSlotAndALongOneStretchesTheSlot() throws Exception {
        Assumptions.assumeTrue(ffmpegOk(), "ffmpeg is needed");
        List<MultipartFile> a = new ArrayList<>(), b = new ArrayList<>();
        for (int i = 0; i < 8; i++) { a.add(frame(360, 640, 20 + i * 30, 200, "a" + i)); b.add(frame(360, 640, 250 - i * 30, 200, "b" + i)); }
        var r = new ShortRender(null, null, "ffmpeg");
        Look look = Look.of("magazine");   // opening 2.0 s, steps 3.0 s, ending 2.0 s
        var plan = new Plan("말하기 시험", 2, List.of("하나", "둘"), List.of(a, b), false, look, "", "", Facts.NONE);
        // lines: the opening (0.8 s), step 1 (0.8 s), step 2 (4.0 s, longer than its slot), nothing for the ending
        var nar = new ShortVoice.Narration(List.of(
            ShortVoice.trim(0, ShortVoice.tone(0.8, 440, 100)), ShortVoice.trim(1, ShortVoice.tone(0.8, 330, 100)), ShortVoice.trim(2, ShortVoice.tone(4.0, 220, 100))), "ok", "Aoede");
        Path work = Files.createTempDirectory("short534v");
        var made = r.compose(work, plan, nar);
        Path file = work.resolve("voiced.mp4"); Files.write(file, made.mp4());
        // step 2: 4.04 s of speech at the pace it was spoken (S15P31E109-962: never sped up), which needs 4.04 + 0.25 s: the slot grows from 3.0 to 4.29 s
        assertEquals(2.0 + 3.0 + 4.29 + 2.0, made.seconds(), 0.05);
        assertEquals(made.seconds(), lengthOf(file), 0.06, "the picture and the sound end together, on the planned length");
        assertTrue(loud(file, 0.2, 0.8) > 0.05, "the opening line is heard at the start");
        assertTrue(loud(file, 1.3, 1.9) < 0.01, "and is over before the first step");
        assertTrue(loud(file, 2.2, 2.8) > 0.05, "step 1 speaks at its slot start (2.0 s)");
        assertTrue(loud(file, 3.2, 4.8) < 0.01, "then it is quiet");
        assertTrue(loud(file, 5.3, 8.0) > 0.05, "step 2 speaks for its whole stretched slot (from 5.0 s)");
        assertTrue(loud(file, 8.5, 9.0) > 0.05, "and is still speaking at 8.5 s: sped up 1.25x it would have been over by 8.4 s");
        assertTrue(loud(file, 9.5, 11.0) < 0.01, "the ending has no line");
        // the same short without narration stays silent and keeps its plain length
        var silent = r.compose(Files.createTempDirectory("short534s"), plan, ShortVoice.Narration.none("off"));
        assertEquals(2.0 + 3.0 + 3.0 + 2.0, silent.seconds(), 0.001);
        Path q = work.resolve("silent.mp4"); Files.write(q, silent.mp4());
        assertTrue(loud(q, 0, 9.5) < 0.001);
    }

    // -DshortBursts=<folder with 0/, 1/ ...> -DshortPrepOut=<out>: writes, for every look, the files ffmpeg needs and the exact command
    // (run.sh) with sound lines of every kind, WITHOUT running ffmpeg, so the command can be run by another ffmpeg: the server's own
    // version (6.1.1) in a container, to see that the picture and sound graph is accepted there (S15P31E109-534)
    @Test void prepareForExternalFfmpeg() throws Exception {
        String dir = System.getProperty("shortBursts"), out = System.getProperty("shortPrepOut");
        Assumptions.assumeTrue(dir != null && out != null, "set -DshortBursts and -DshortPrepOut to prepare");
        List<List<MultipartFile>> clips = new ArrayList<>();
        for (int i = 0; Files.isDirectory(Path.of(dir, String.valueOf(i))); i++) {
            List<Path> jpgs;
            try (var s = Files.list(Path.of(dir, String.valueOf(i)))) { jpgs = s.filter(p -> p.toString().endsWith(".jpg")).sorted().toList(); }
            List<MultipartFile> frames = new ArrayList<>();
            for (Path p : jpgs) frames.add(new MockMultipartFile("frame_" + i, p.getFileName().toString(), "image/jpeg", Files.readAllBytes(p)));
            clips.add(frames);
        }
        var r = new ShortRender(null, null, "ffmpeg");
        List<String> labels = BULGOGI.subList(0, clips.size());
        for (String k : Look.KEYS) {
            Path work = Files.createDirectories(Path.of(out, k));
            // a line in every slot; the third step's is long: it needs a longer slot (a line is never sped up, S15P31E109-962)
            var takes = new ArrayList<ShortVoice.Take>();
            for (int slot = 0; slot < labels.size() + 2; slot++) takes.add(ShortVoice.trim(slot, ShortVoice.tone(slot == 3 ? 4.2 : 0.9, 200 + 40 * slot, 120)));
            var nar = new ShortVoice.Narration(takes, "ok", "Aoede");
            var plan = new Plan("불고기", 4, labels, clips, true, Look.of(k), "", "", FACTS);
            var pr = r.prepare(work, plan, nar);
            var sh = new StringBuilder("set -e\n");
            for (String a : pr.cmd()) sh.append("'").append(a.replace("'", "'\\''")).append("' ");
            Files.writeString(work.resolve("run.sh"), sh.append("\n").toString());
            Files.writeString(work.resolve("seconds.txt"), String.valueOf(pr.seconds()));
        }
    }
}
