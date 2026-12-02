package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.multipart.MultipartFile;

/**
 * 숏폼 합치기 속도 비교 (S15P31E109-555). Runs only with -DshortBench=&lt;folder of s{step}_{nn}.jpg&gt; and ffmpeg on PATH.
 * The same frames go through the real render with each x264 preset; prints wall time, size and how close each picture is
 * to the medium one (SSIM and PSNR over every frame, ffmpeg's own filters). Writes short-&lt;preset&gt;.mp4 into the folder.
 */
class ShortSpeedBenchTest {
    static final List<String> LABELS = List.of("감자 볶기", "냉장고 열기", "양파 꺼내기", "양파 다듬기", "양파 썰기", "양파 껍질 벗기기", "양파 자르기");

    @Test void presetsSideBySide() throws Exception {
        String src = System.getProperty("shortBench");
        Assumptions.assumeTrue(src != null, "set -DshortBench to compare");
        Path in = Path.of(src);
        Map<Integer, List<MultipartFile>> byStep = new TreeMap<>();
        try (var s = Files.list(in)) {
            for (Path p : s.filter(p -> p.getFileName().toString().matches("s\\d+_\\d+\\.jpg")).sorted().toList()) {
                int step = Integer.parseInt(p.getFileName().toString().replaceAll("^s(\\d+)_.*", "$1"));
                byStep.computeIfAbsent(step, k -> new ArrayList<>()).add(new MockMultipartFile("frame_" + step, p.getFileName().toString(), "image/jpeg", Files.readAllBytes(p)));
            }
        }
        List<List<MultipartFile>> clips = new ArrayList<>(byStep.values());
        String[] presets = System.getProperty("shortPresets", "medium,faster,veryfast,superfast").split(",");
        String crf = System.getProperty("shortCrf", "18");
        String look = System.getProperty("shortLook", "speed");
        StringBuilder report = new StringBuilder("preset,crf,ms,kb,ssim_vs_medium,psnr_vs_medium\n");
        for (String preset : presets) {
            ShortRender r = new ShortRender(null, null, "ffmpeg");
            r.encoder(preset, preset.equals("medium") ? "18" : crf);
            var plan = new ShortRender.Plan("감자양파볶음", 4, LABELS.subList(0, clips.size()), clips, true, ShortRender.Look.of(look), "감자양파볶음 4분 컷", "저장해두고 해보세요", ShortCaptions.Facts.NONE);
            Path work = Files.createTempDirectory("bench555");
            long t0 = System.nanoTime();
            byte[] mp4 = r.make(work, plan);
            long ms = (System.nanoTime() - t0) / 1_000_000;
            assertTrue(mp4.length > 10_000);
            Path out = in.resolve("short-" + preset + ".mp4");
            Files.write(out, mp4);
            String[] q = preset.equals("medium") ? new String[]{"1", "inf"} : compare(in.resolve("short-medium.mp4"), out);
            report.append(preset).append(',').append(preset.equals("medium") ? "18" : crf).append(',').append(ms).append(',').append(mp4.length / 1024)
                  .append(',').append(q[0]).append(',').append(q[1]).append('\n');
        }
        Files.writeString(in.resolve("bench555.csv"), report.toString());
        System.out.println(report);
    }

    /** SSIM All and PSNR average of b against a, frame by frame */
    static String[] compare(Path a, Path b) throws Exception {
        Process p = new ProcessBuilder("ffmpeg", "-v", "info", "-i", b.toString(), "-i", a.toString(),
            "-lavfi", "[0:v][1:v]ssim;[0:v][1:v]psnr", "-f", "null", "-").redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes());
        p.waitFor();
        Matcher s = Pattern.compile("SSIM .*All:([0-9.]+)").matcher(out), n = Pattern.compile("PSNR .*average:([0-9.inf]+)").matcher(out);
        return new String[]{s.find() ? s.group(1) : "?", n.find() ? n.group(1) : "?"};
    }
}
