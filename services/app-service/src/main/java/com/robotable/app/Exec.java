package com.robotable.app;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * Runs a program with a time limit that really holds (S15P31E109-558).
 * <p>
 * The program's output goes to a file, never to a pipe this thread reads. Reading a pipe to its end waits for the program to
 * exit, so a hung ffmpeg used to block {@code readAllBytes()} forever: the {@code waitFor(timeout)} after it was never reached,
 * the request thread never came back and the render slot ({@link ShortRender}'s two-at-a-time semaphore) was never given back.
 * Here the only wait is {@code waitFor(timeout)}; a program still running after it is killed, with anything it started,
 * before this method returns or throws.
 */
final class Exec {
    private Exec() {}

    /** timedOut: the limit passed and the program was killed (exit is then -1); tail: the last part of what it printed */
    record Done(boolean timedOut, int exit, String tail) {}

    /**
     * @param cmd     the program and its arguments
     * @param dir     working folder, or null for this process's own
     * @param log     the file that gets standard output and standard error (created or overwritten)
     * @param seconds how long the program may run
     */
    static Done run(List<String> cmd, Path dir, Path log, long seconds) throws IOException, InterruptedException {
        ProcessBuilder pb = new ProcessBuilder(cmd).redirectErrorStream(true).redirectOutput(log.toFile());
        if (dir != null) pb.directory(dir.toFile());
        Process p = pb.start();
        try {
            boolean exited = p.waitFor(seconds, TimeUnit.SECONDS);
            return new Done(!exited, exited ? p.exitValue() : -1, tail(log));
        } finally {
            if (p.isAlive()) {   // timed out, or this thread was interrupted: never leave it running
                p.descendants().forEach(ProcessHandle::destroyForcibly);
                p.destroyForcibly();
                try { p.waitFor(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            }
        }
    }

    /** the last 4 KB of the file as text ("" when it cannot be read); a program that prints without end cannot fill the memory */
    static String tail(Path file) {
        try (var ch = Files.newByteChannel(file)) {
            long size = ch.size(), from = Math.max(0, size - 4096);
            ch.position(from);
            ByteBuffer buf = ByteBuffer.allocate((int) (size - from));
            while (buf.hasRemaining() && ch.read(buf) > 0) { /* fill */ }
            return new String(buf.array(), 0, buf.position(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            return "";
        }
    }
}
