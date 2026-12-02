package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigDecimal;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;

class ReviewFrameProbeTest {
    @TempDir Path dir;
    @Test void decodedFramesUseVerifiedBytesAndPtsUnion() throws Exception {
        String ffmpeg=System.getenv("REVIEW_TEST_FFMPEG");
        Assumptions.assumeTrue(ffmpeg!=null && Files.isRegularFile(Path.of(ffmpeg)),"explicit fixture ffmpeg required");
        Path video=dir.resolve("fixture.mp4");
        Process p=new ProcessBuilder(ffmpeg,"-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc=size=64x64:rate=5:duration=2","-c:v","libx264","-pix_fmt","yuv420p","-y",video.toString()).redirectErrorStream(true).start();
        assertTrue(p.waitFor(30,java.util.concurrent.TimeUnit.SECONDS)); assertEquals(0,p.exitValue());
        String sha=ReviewFrameProbe.shaFile(video); long size=Files.size(video);
        var e=ReviewFrameProbe.inspect(ffmpeg,video,sha,size,Duration.ofSeconds(30));
        assertEquals(10,e.originalPts().size()); assertEquals(sha,e.videoSha256()); assertEquals(64,e.ptsSha256().length());
        var ranges=List.of(new ReviewFrameProbe.Range(new BigDecimal("0.2"),new BigDecimal("1.2")),new ReviewFrameProbe.Range(new BigDecimal("0.8"),new BigDecimal("1.6")));
        assertEquals(7,ReviewFrameProbe.count(e,ranges));
        assertThrows(Exception.class,()->ReviewFrameProbe.inspect(ffmpeg,video,"0".repeat(64),size,Duration.ofSeconds(30)));
    }
    @Test void preservesOffsetVariableAndDuplicatePresentationTimestamps() throws Exception {
        String ffmpeg=System.getenv("REVIEW_TEST_FFMPEG");
        Assumptions.assumeTrue(ffmpeg!=null && Files.isRegularFile(Path.of(ffmpeg)));
        Path duplicate=dir.resolve("duplicate.mkv"), variable=dir.resolve("variable.mkv");
        make(ffmpeg,duplicate,"setpts=floor(N/2)*0.4/TB+5/TB");
        make(ffmpeg,variable,"setpts=(N*N)*0.04/TB+5/TB");
        var d=ReviewFrameProbe.inspect(ffmpeg,duplicate,ReviewFrameProbe.shaFile(duplicate),Files.size(duplicate),Duration.ofSeconds(30));
        assertEquals(10,d.originalPts().size()); assertTrue(d.originalPts().get(0)>0);
        assertEquals(d.originalPts().get(0),d.originalPts().get(1));
        assertEquals(4,ReviewFrameProbe.count(d,List.of(new ReviewFrameProbe.Range(BigDecimal.ZERO,new BigDecimal("0.8")))));
        var v=ReviewFrameProbe.inspect(ffmpeg,variable,ReviewFrameProbe.shaFile(variable),Files.size(variable),Duration.ofSeconds(30));
        assertEquals(10,v.originalPts().size()); assertTrue(v.originalPts().get(0)>0);
        assertNotEquals(v.originalPts().get(1)-v.originalPts().get(0),v.originalPts().get(3)-v.originalPts().get(2));
    }
    static void make(String ffmpeg,Path file,String expression) throws Exception {
        Process p=new ProcessBuilder(ffmpeg,"-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc=size=64x64:rate=5:duration=2","-vf",expression,"-fps_mode","passthrough","-c:v","ffv1","-y",file.toString()).redirectErrorStream(true).start();
        assertTrue(p.waitFor(30,java.util.concurrent.TimeUnit.SECONDS)); assertEquals(0,p.exitValue());
    }
}
