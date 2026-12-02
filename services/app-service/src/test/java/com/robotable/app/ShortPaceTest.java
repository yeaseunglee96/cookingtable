package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.web.multipart.MultipartFile;

import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortRender.Look;
import com.robotable.app.ShortRender.Pace;
import com.robotable.app.ShortRender.Plan;

/**
 * S15P31E109-962 (measured on a retro short, 11/20: lines at 1.2x and long ones sped up another 1.25x, the video ended 0.23 s after the last word):
 * every look plays its spoken lines at the pace they were spoken. A line longer than its slot makes the slot longer (at most STRETCH), the closing slot keeps END_REST after the last word, and the
 * footage cut from the original is long enough for the longest slot. S15P31E109-950 had made this true for the sticker only, and not even completely:
 * after its second commit the steps in the middle fell back into the old speed-up (atempo 1.25) and shrank again.
 */
class ShortPaceTest {
    /** the eight designs and the six names old apps still send: every one of them goes through the same rules */
    static final List<String> LOOKS = lookNames();

    static List<String> lookNames() {
        List<String> all = new ArrayList<>(Look.KEYS);
        all.addAll(Look.LEGACY.keySet().stream().sorted().toList());
        return all;
    }

    /** one line per slot (0 = opening, 1..n = steps, n+1 = closing); a length of 0 or less leaves the slot without a line. Only the length matters here, not the sound. */
    static Map<Integer, ShortVoice.Take> said(double... seconds) {
        Map<Integer, ShortVoice.Take> m = new HashMap<>();
        for (int k = 0; k < seconds.length; k++) if (seconds[k] > 0) m.put(k, new ShortVoice.Take(k, new byte[0], seconds[k]));
        return m;
    }

    /** where slot k starts */
    static double startOf(Pace p, int k) {
        double s = 0;
        for (int i = 0; i < k; i++) s += p.slot()[i];
        return s;
    }

    @Test void everyDesignAndEveryOldNameIsTried() {
        assertEquals(14, LOOKS.size(), "eight designs and six old names");
        for (String name : LOOKS) assertTrue(Look.KEYS.contains(Look.of(name).key()), name);
    }

    @Test void aLineThatFitsLeavesItsSlotAloneAndStartsJustAfterTheSlotStarts() {
        for (String name : LOOKS) {
            Look look = Look.of(name);
            Pace p = ShortRender.pace(look, 3, said(1.0, 1.0, 1.0, 1.0, 1.0));
            assertArrayEquals(new double[] {ShortRender.TITLE, look.step(), look.step(), look.step(), ShortRender.END}, p.slot(), 1e-9, name);
            for (int k = 0; k < 5; k++) assertEquals(startOf(p, k) + ShortRender.LEAD, p.lineAt()[k], 1e-9, name + " slot " + k);
            Pace none = ShortRender.pace(look, 3, said());
            assertArrayEquals(p.slot(), none.slot(), 1e-9, name + ": no lines, the same plain lengths");
            for (double at : none.lineAt()) assertEquals(-1, at, 0, name);
        }
    }

    @Test void aLongerLineMakesItsSlotLongerInEveryLookInsteadOfBeingSpedUp() {
        for (String name : LOOKS) {
            Look look = Look.of(name);
            double line = look.step() + 0.5;   // half a second more than the whole slot
            // opening, step 1 and the closing slot each get a line that is too long for them
            Pace p = ShortRender.pace(look, 2, said(ShortRender.TITLE + 0.5, line, -1, ShortRender.END + 0.4));
            assertEquals(ShortRender.TITLE + 0.5 + ShortRender.LEAD + ShortRender.TAIL, p.slot()[0], 1e-9, name + " opening: the line, its lead and its tail");
            assertEquals(line + ShortRender.LEAD + ShortRender.TAIL, p.slot()[1], 1e-9, name + " step 1");
            assertEquals(look.step(), p.slot()[2], 1e-9, name + " step 2 has no line");
            assertEquals(ShortRender.END + 0.4 + ShortRender.LEAD + ShortRender.END_REST, p.slot()[3], 1e-9, name + " closing: the line, its lead and the rest");
            for (int k : new int[] {0, 1, 3}) assertEquals(startOf(p, k) + ShortRender.LEAD, p.lineAt()[k], 1e-9, name + " the line still starts with its slot");
        }
    }

    @Test void aLineTooLongForTheStretchFillsTheStretchAndNoMore() {
        for (String name : LOOKS) {
            Look look = Look.of(name);
            Pace p = ShortRender.pace(look, 2, said(30, 30, 30, 30));
            assertEquals(ShortRender.TITLE + ShortRender.STRETCH, p.slot()[0], 1e-9, name + " opening");
            assertEquals(look.step() + ShortRender.STRETCH, p.slot()[1], 1e-9, name + " step 1");
            assertEquals(look.step() + ShortRender.STRETCH, p.slot()[2], 1e-9, name + " step 2");
            assertEquals(ShortRender.END + ShortRender.STRETCH + ShortRender.END_REST, p.slot()[3], 1e-9, name + " closing");
            for (double s : p.slot()) assertTrue(s <= ShortRender.longestSlot(look.step()) + 1e-9, name + ": no slot is longer than the footage cut for it");
        }
    }

    @Test void theClosingSlotKeepsARestAfterTheLastWordInEveryLook() {
        for (String name : LOOKS) {
            Look look = Look.of(name);
            for (double line : new double[] {0.4, 1.2, 1.8, 2.0, 2.4, 3.0, 3.4}) {
                Pace p = ShortRender.pace(look, 2, said(-1, -1, -1, line));
                double slotEnd = startOf(p, 3) + p.slot()[3], lastWordEnd = p.lineAt()[3] + line;
                assertTrue(slotEnd - lastWordEnd >= ShortRender.END_REST - 1e-9, name + ": a " + line + " s closing line leaves " + (slotEnd - lastWordEnd) + " s");
                assertTrue(p.slot()[3] >= ShortRender.END - 1e-9, name + ": never shorter than the plain ending");
            }
            // the retro short of QA 11/20: its last word came 0.23 s before the end
            Pace tight = ShortRender.pace(look, 2, said(-1, -1, -1, 2.3));
            assertTrue(startOf(tight, 3) + tight.slot()[3] - (tight.lineAt()[3] + 2.3) > 0.4, name);
            // a line without a last word to rest after (nothing said at the end) keeps the plain ending
            assertEquals(ShortRender.END, ShortRender.pace(look, 2, said(0.8, 0.8, 0.8)).slot()[3], 1e-9, name);
        }
    }

    @Test void aLineNeverStartsBeforeTheLineBeforeItEnded() {
        for (String name : LOOKS) {
            Look look = Look.of(name);
            // every line is far longer than its slot can grow: they would talk over each other if each started with its own slot
            Pace p = ShortRender.pace(look, 3, said(9, 9, 9, 9, 9));
            for (int k = 0; k < 5; k++) {
                assertTrue(p.lineAt()[k] >= startOf(p, k) + ShortRender.LEAD - 1e-9, name + " slot " + k + ": not before its own slot");
                if (k > 0) assertTrue(p.lineAt()[k] >= p.lineAt()[k - 1] + 9 - 1e-9, name + " slot " + k + ": not over the line before it");
            }
            // lines that fit are never moved
            Pace fine = ShortRender.pace(look, 3, said(1.5, 1.5, 1.5, 1.5, 1.5));
            for (int k = 0; k < 5; k++) assertEquals(startOf(fine, k) + ShortRender.LEAD, fine.lineAt()[k], 1e-9, name);
        }
    }

    // ---------- the ffmpeg command ----------
    static Plan plan(Look look, int steps) throws Exception {
        List<List<MultipartFile>> clips = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        for (int s = 0; s < steps; s++) {
            List<MultipartFile> f = new ArrayList<>();
            for (int i = 0; i < 2; i++) f.add(ShortRenderTest.frame(90, 160, 10 + i * 20, 40, "p" + s + "_" + i));
            clips.add(f);
            labels.add("단계 " + (s + 1));
        }
        return new Plan("불고기", 4, labels, clips, true, look, "", "", Facts.NONE);
    }

    /** nothing in the command may change the speed of a line (atempo), and every line is delayed to the start pace() gave it; no ffmpeg run needed */
    @Test void theCommandNeverSpeedsALineUpAndStartsEachLineWherePaceSaysForEveryLook() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        // opening, three steps and the closing: a short line, one that just fits, one that is longer than the slot, one far too long, and one with a rest to keep
        double[][] cases = {{0.6, 0.6, 0.6, 0.6, 0.6}, {1.5, 1.5, 1.5, 1.5, 1.5}, {3.0, 3.4, 3.8, 3.4, 3.0}, {12, 12, 12, 12, 12}};
        for (String name : LOOKS) {
            Look look = Look.of(name);
            for (double[] lengths : cases) {
                Map<Integer, ShortVoice.Take> said = said(lengths);
                var nar = new ShortVoice.Narration(new ArrayList<>(said.values()), "ok", "Zephyr");
                Path dir = Files.createTempDirectory("short962cmd");
                var pr = r.prepare(dir, plan(look, 3), nar);
                Pace p = ShortRender.pace(look, 3, said);
                String graph = pr.cmd().get(pr.cmd().indexOf("-filter_complex") + 1);
                assertFalse(graph.contains("atempo"), name + ": a line is played at the pace it was spoken");
                List<Long> delays = new ArrayList<>();
                var m = Pattern.compile("adelay=(\\d+):all=1").matcher(graph);
                while (m.find()) delays.add(Long.parseLong(m.group(1)));
                List<Long> want = new ArrayList<>();
                for (double at : p.lineAt()) if (at >= 0) want.add(Math.round(at * 1000));
                assertEquals(want, delays, name + ": every line starts where pace() put it");
                assertEquals(List.copyOf(java.util.Arrays.stream(p.slot()).boxed().toList()), pr.slots(), name);
                assertEquals(java.util.Arrays.stream(p.slot()).sum(), pr.seconds(), 1e-9, name);
            }
        }
    }

    // ---------- the footage cut from the original ----------
    /** the server's own cut (fromOriginal) from a test picture: every step gets at least as many 30 fps frames as the longest slot of its look has */
    @Test void theFootageCutFromTheOriginalCoversTheLongestSlotOfEveryLook() throws Exception {
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed");
        Path work = Files.createTempDirectory("short962cut");
        Path original = work.resolve("source.mp4");
        // 16 s of one flat colour at 30 fps (small frames: only how many of them are cut matters here)
        var gen = new ProcessBuilder("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x336699:size=160x284:rate=30", "-t", "16", "-pix_fmt", "yuv420p", original.toString()).redirectErrorStream(true).start();
        gen.getInputStream().readAllBytes();
        assertTrue(gen.waitFor(60, TimeUnit.SECONDS) && gen.exitValue() == 0, "ffmpeg could not make the test picture");
        UUID upload = UUID.randomUUID();
        var store = new VideoStore("", "") {
            @Override Upload describe(UUID id) { return new Upload(id, "owner", "finalized", 1, "sha"); }
            @Override InputStream open(UUID id) throws java.io.IOException { return Files.newInputStream(original); }
        };
        var originals = new RecordOriginalApi(null, null, store, null) {
            @Override List<UUID> uploads(UUID user, String clientId) { return List.of(upload); }
        };
        var r = new ShortRender(null, null, "ffmpeg");
        r.originals(originals, store);
        for (String name : List.of("retro", "sticker", "magazine", "polaroid")) {   // steps of 1.8, 2.0, 3.0 and 3.2 s: the longest slot is 4.0 s, 4.0 s, 4.5 s and 4.7 s
            Look look = Look.of(name);
            Path dir = Files.createTempDirectory("short962frames");
            var cut = r.fromOriginal(UUID.randomUUID(), "rec1", List.of(3.0, 9.0), look.step(), dir);
            assertEquals(2, cut.size(), name);
            long longest = Math.round(ShortRender.longestSlot(look.step()) * 30);
            for (var frames : cut) {
                assertTrue(frames.size() >= longest, name + ": " + frames.size() + " frames cut, the longest slot needs " + longest);
                assertTrue(frames.size() <= longest + 8, name + ": " + frames.size() + " frames cut is more than the longest slot (" + longest + ") plus a little");
            }
        }
    }

    // ---------- the finished short ----------
    /** real ffmpeg, a tone as the line: the picture and sound end together, half a second after the last word, and a long line is not sped up */
    @Test void theShortEndsHalfASecondAfterItsLastWordAndNoLineIsSpedUp() throws Exception {
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed");
        var r = new ShortRender(null, null, "ffmpeg");
        for (String name : List.of("retro", "sticker", "magazine", "neon", "counter")) {   // the five voices: speed, meme, story, vlog and info
            Look look = Look.of(name);
            // opening 0.8 s, one step of 2.6 s (longer than the step slot of most looks), closing 2.4 s
            var takes = new ArrayList<ShortVoice.Take>(List.of(
                ShortVoice.trim(0, ShortVoice.tone(0.8, 440, 100)), ShortVoice.trim(1, ShortVoice.tone(2.6, 330, 100)), ShortVoice.trim(2, ShortVoice.tone(2.4, 220, 100))));
            double stepLine = takes.get(1).seconds(), closingLine = takes.get(2).seconds();
            var nar = new ShortVoice.Narration(takes, "ok", "Zephyr");
            Path work = Files.createTempDirectory("short962end");
            var made = r.compose(work, plan(look, 1), nar);
            Path file = work.resolve("end.mp4"); Files.write(file, made.mp4());
            Map<Integer, ShortVoice.Take> said = new HashMap<>();
            for (var t : takes) said.put(t.slot(), t);
            Pace p = ShortRender.pace(look, 1, said);
            double end = ShortRenderTest.lengthOf(file);
            assertEquals(java.util.Arrays.stream(p.slot()).sum(), made.seconds(), 1e-9, name);
            assertEquals(made.seconds(), end, 0.06, name + ": the picture and the sound end together");
            assertEquals(Math.max(look.step(), stepLine + ShortRender.LEAD + ShortRender.TAIL), p.slot()[1], 1e-9, name + ": the step grew to hold its line (or already could)");
            // the step's line is over where it was spoken to end (a line sped up 1.25x would have been over ~0.5 s earlier)
            double stepEnd = p.lineAt()[1] + stepLine;
            assertTrue(ShortRenderTest.loud(file, stepEnd - 0.3, stepEnd - 0.05) > 0.05, name + ": the step's line is still going at the end of its natural length");
            assertTrue(ShortRenderTest.loud(file, stepEnd + 0.05, stepEnd + 0.12) < 0.01, name + ": and then it stops");
            // the last word is followed by half a second of quiet before the short ends
            double lastWordEnd = p.lineAt()[2] + closingLine;
            assertEquals(ShortRender.END_REST, made.seconds() - lastWordEnd, 1e-9, name + ": the plan leaves END_REST after the last word");
            assertTrue(ShortRenderTest.loud(file, end - 0.85, end - 0.6) > 0.05, name + ": the closing line is still going until half a second before the end");
            assertTrue(ShortRenderTest.loud(file, end - 0.4, end - 0.05) < 0.01, name + ": and the last half second is quiet");
        }
    }
}
