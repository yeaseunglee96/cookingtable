package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

/**
 * S15P31E109-558: a hung ffmpeg must not hold a request thread (and a render slot) forever. The programs run here are real
 * child processes: this JVM's own `java` started on a tiny source file that prints and then sleeps. No ffmpeg is needed.
 */
class ExecTest {
    static String javaBin() {
        String exe = System.getProperty("os.name").toLowerCase().contains("win") ? "java.exe" : "java";
        return Path.of(System.getProperty("java.home"), "bin", exe).toString();
    }

    /** a program that prints "started" and then does nothing for two minutes, like a hung ffmpeg that keeps its output open */
    public static class Hang {
        public static void main(String[] a) throws Exception { System.out.println("started"); System.out.flush(); Thread.sleep(120_000); }
    }

    /** a program that prints a lot and ends */
    public static class Noisy {
        public static void main(String[] a) { for (int i = 0; i < 4000; i++) System.out.println("line " + i + " " + "x".repeat(60)); System.out.println("the end"); }
    }

    /** this JVM's own java, started on one of the classes above (the test classes are on the same class path) */
    static List<String> run(Class<?> main) {
        return List.of(javaBin(), "-cp", System.getProperty("java.class.path"), main.getName());
    }

    static List<String> hang() { return run(Hang.class); }

    static boolean hangStillRunning() {
        return ProcessHandle.current().descendants().anyMatch(h -> h.info().commandLine().orElse("").contains("ExecTest$Hang"));
    }

    @Test void aHungProgramIsStoppedAtTheLimitAndItsOutputIsKept() throws Exception {
        Path dir = Files.createTempDirectory("exec558");
        long t0 = System.nanoTime();
        Exec.Done done = Exec.run(hang(), dir, dir.resolve("out.log"), 4);
        long seconds = (System.nanoTime() - t0) / 1_000_000_000;
        assertTrue(done.timedOut());
        assertEquals(-1, done.exit());
        assertTrue(seconds < 20, "came back after the limit, not after the program's two minutes: " + seconds + " s");
        assertTrue(done.tail().contains("started"), "what it printed before hanging is there: " + done.tail());
        Thread.sleep(500);
        assertFalse(hangStillRunning(), "the program was killed, not left running");
    }

    @Test void aProgramThatEndsGivesItsExitCodeAndOutput() throws Exception {
        Path dir = Files.createTempDirectory("exec558");
        Exec.Done ok = Exec.run(List.of(javaBin(), "-version"), dir, dir.resolve("ok.log"), 60);
        assertFalse(ok.timedOut());
        assertEquals(0, ok.exit());
        assertTrue(ok.tail().contains("version"), ok.tail());   // java -version prints to the error stream: it is in the file too
        Exec.Done bad = Exec.run(List.of(javaBin(), "-Xnot-an-option-558"), dir, dir.resolve("bad.log"), 60);
        assertFalse(bad.timedOut());
        assertNotEquals(0, bad.exit());
        assertFalse(bad.tail().isBlank());
    }

    @Test void onlyTheEndOfALongOutputIsKept() throws Exception {
        Path dir = Files.createTempDirectory("exec558");
        Exec.Done done = Exec.run(run(Noisy.class), dir, dir.resolve("noisy.log"), 60);
        assertEquals(0, done.exit());
        assertTrue(done.tail().length() <= 4096);
        assertTrue(done.tail().trim().endsWith("the end"));
        assertTrue(Files.size(dir.resolve("noisy.log")) > 4096, "the file has all of it");
    }

    // ---------- the two callers ----------
    static byte[] jpeg() throws IOException {
        var out = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(64, 64, BufferedImage.TYPE_INT_RGB), "jpg", out);
        return out.toByteArray();
    }

    /** one valid call of ShortRender.render: a single step with one photo */
    static void renderOnce(ShortRender r) throws Exception {
        List<MultipartFile> images = List.of(new MockMultipartFile("image", "a.jpg", "image/jpeg", jpeg()));
        r.render("owner", "불고기", 4, List.of("양파 볶기"), images, new LinkedMultiValueMap<>(), true, "speed", "", "", "", "", "", null, "");
    }

    static AppApi someone() {
        return new AppApi(null, null, null) { @Override UUID userId(String owner) { return UUID.randomUUID(); } };
    }

    @Test void aHungFfmpegEndsTheShortRequestAtTheLimitAndGivesItsRenderSlotBack() throws Exception {
        var r = new ShortRender(null, someone(), "ffmpeg") {
            @Override Exec.Done run(List<String> cmd, Path dir) throws Exception { return Exec.run(hang(), dir, dir.resolve("ffmpeg.log"), 3); }
        };
        int free = ShortRender.rendersFree();
        var e = assertThrows(IllegalStateException.class, () -> renderOnce(r));
        assertEquals("ffmpeg timed out", e.getMessage());
        assertEquals(free, ShortRender.rendersFree(), "the slot is given back; before, the thread never got here");
        assertFalse(hangStillRunning());
    }

    @Test void aTempFolderThatCannotBeMadeDoesNotKeepARenderSlot() throws Exception {
        var r = new ShortRender(null, someone(), "ffmpeg") {
            @Override Path tempDir() throws IOException { throw new IOException("disk full"); }
        };
        int free = ShortRender.rendersFree();
        assertThrows(IOException.class, () -> renderOnce(r));
        assertEquals(free, ShortRender.rendersFree(), "taken after the slot, so it has to be given back");
    }

    @Test void aHungFfmpegEndsAVoiceUploadAt422() throws Exception {
        var v = new MyVoice(null, null, "ffmpeg", "", 150) {
            @Override Exec.Done run(List<String> cmd, Path dir) throws Exception { return Exec.run(hang(), dir, dir.resolve("ffmpeg.log"), 3); }
        };
        var e = assertThrows(ResponseStatusException.class, () -> v.toWav("not looked at".getBytes()));
        assertEquals(422, e.getStatusCode().value());
        assertEquals("could not read the audio", e.getReason());
        assertFalse(hangStillRunning());
    }
}
