package com.robotable.app;

import java.io.*;
import java.math.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.*;

/** Original decoded-frame PTS and time base; nominal fps is never treated as an exact count. */
final class ReviewFrameProbe {
    private static final Pattern FRAME=Pattern.compile("\\bn:\\s*(\\d+)\\s+pts:\\s*(-?\\d+)\\s+pts_time:");
    private static final Pattern BASE=Pattern.compile("config in time_base:\\s*(\\d+)/(\\d+)");
    private static final int MAX_FRAMES=2_000_000;
    record Evidence(String videoSha256,long sizeBytes,String ptsSha256,long timeBaseNumerator,long timeBaseDenominator,List<Long> originalPts) {}
    record Range(BigDecimal start,BigDecimal end) {}
    private record Decoded(long numerator,long denominator,List<Long> pts) {}
    static Evidence inspect(String ffmpeg,Path file,String expectedSha,long expectedBytes,Duration timeout) throws Exception {
        if(!Files.isRegularFile(file) || Files.size(file)!=expectedBytes || !shaFile(file).equals(expectedSha)) throw new IOException("source identity mismatch");
        Process process=new ProcessBuilder(ffmpeg,"-hide_banner","-nostdin","-v","info","-copyts","-i",file.toString(),"-map","0:v:0","-vf","showinfo","-fps_mode","passthrough","-f","null","-").redirectErrorStream(true).start();
        ExecutorService reader=Executors.newSingleThreadExecutor();
        Future<Decoded> data=reader.submit(()->{
            var pts=new ArrayList<Long>(); long numerator=0,denominator=0;
            try(var lines=new BufferedReader(new InputStreamReader(process.getInputStream(),StandardCharsets.UTF_8))) {
                for(String line;(line=lines.readLine())!=null;) {
                    if(!line.contains("showinfo")) continue;
                    var base=BASE.matcher(line);
                    if(base.find()) {
                        long n=Long.parseLong(base.group(1)),d=Long.parseLong(base.group(2));
                        if(n<=0 || d<=0 || (numerator!=0 && (numerator!=n || denominator!=d))) throw new IOException("changing or invalid time base");
                        numerator=n;denominator=d;continue;
                    }
                    var m=FRAME.matcher(line); if(!m.find()) {if(line.matches(".*\\bn:\\s*\\d+.*")) throw new IOException("missing frame PTS");continue;}
                    if(pts.size()>=MAX_FRAMES || Long.parseLong(m.group(1))!=pts.size()) throw new IOException("frame sequence unsupported");
                    long t=Long.parseLong(m.group(2));
                    if(!pts.isEmpty() && t<pts.get(pts.size()-1)) throw new IOException("nonmonotonic presentation timestamps");
                    pts.add(t);
                }
            }
            if(numerator==0 || pts.isEmpty()) throw new IOException("missing decoded PTS or time base");
            return new Decoded(numerator,denominator,pts);
        });
        try {
            if(!process.waitFor(timeout.toMillis(),TimeUnit.MILLISECONDS)) {process.destroyForcibly();throw new IOException("frame probe timed out");}
            if(process.exitValue()!=0) throw new IOException("video decoding failed");
            Decoded decoded=data.get(5,TimeUnit.SECONDS);
            var digest=MessageDigest.getInstance("SHA-256");
            digest.update((decoded.numerator()+"/"+decoded.denominator()+"\n").getBytes(StandardCharsets.UTF_8));
            for(long t:decoded.pts()) digest.update((Long.toString(t)+"\n").getBytes(StandardCharsets.UTF_8));
            if(Files.size(file)!=expectedBytes || !shaFile(file).equals(expectedSha)) throw new IOException("source changed during decoding");
            return new Evidence(expectedSha,expectedBytes,HexFormat.of().formatHex(digest.digest()),decoded.numerator(),decoded.denominator(),List.copyOf(decoded.pts()));
        } finally {if(process.isAlive()) process.destroyForcibly();reader.shutdownNow();}
    }
    /** Frame belongs to a half-open interval if its PTS, relative to first decoded PTS, lies in the interval. */
    static long count(Evidence evidence,List<Range> ranges) {
        var sorted=new ArrayList<>(ranges);
        for(var r:sorted) if(r.start().signum()<0 || r.start().compareTo(r.end())>=0) throw new IllegalArgumentException("invalid range");
        sorted.sort(Comparator.comparing(Range::start));
        long count=0; int i=0; long first=evidence.originalPts().get(0);
        BigDecimal numerator=BigDecimal.valueOf(evidence.timeBaseNumerator()),denominator=BigDecimal.valueOf(evidence.timeBaseDenominator());
        for(long pts:evidence.originalPts()) {
            BigDecimal ticks=new BigDecimal(BigInteger.valueOf(pts).subtract(BigInteger.valueOf(first))).multiply(numerator);
            while(i<sorted.size() && sorted.get(i).end().multiply(denominator).compareTo(ticks)<=0) i++;
            for(int j=i;j<sorted.size() && sorted.get(j).start().multiply(denominator).compareTo(ticks)<=0;j++)
                if(ticks.compareTo(sorted.get(j).end().multiply(denominator))<0) {count++;break;}
        }
        return count;
    }
    static String shaFile(Path path) throws Exception {
        var digest=MessageDigest.getInstance("SHA-256");
        try(var in=Files.newInputStream(path)) {byte[] bytes=new byte[65536];for(int n;(n=in.read(bytes))!=-1;) digest.update(bytes,0,n);}
        return HexFormat.of().formatHex(digest.digest());
    }
}
