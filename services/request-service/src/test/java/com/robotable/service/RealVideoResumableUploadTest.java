package com.robotable.service;

import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static org.junit.jupiter.api.Assertions.*;
import java.io.*;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.time.*;
import java.util.*;
import tools.jackson.databind.JsonNode;

/**
 * S15P31E109-280 acceptance scenario with an actual 720p video and the production 16MiB part size:
 * upload half the parts, drop the connection in the middle of the next part, resume from the server's part list
 * with a new client, finalize, create a request, and stream the exact bytes back to the worker.
 * Opt-in: -Dresumable.video=<mp4> [-Dresumable.report=<json>]. Times are this test JVM's System.nanoTime (monotonic).
 */
@EnabledIfSystemProperty(named="resumable.video",matches=".+")
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class RealVideoResumableUploadTest {
    static final int CHUNK=16777216;
    ServiceIntegrationTest h=new ServiceIntegrationTest();
    Path video;long size;String sha;
    final Map<String,Object> report=new LinkedHashMap<>();
    @BeforeAll void start() throws Exception {
        video=Path.of(System.getProperty("resumable.video"));size=Files.size(video);sha=hash(video,0,size);h.start();
    }
    @AfterAll void close() throws Exception {
        h.stop();String out=System.getProperty("resumable.report");
        if(out!=null)Files.writeString(Path.of(out),h.json.writerWithDefaultPrettyPrinter().writeValueAsString(report),StandardCharsets.UTF_8);
    }
    static String hash(Path f,long offset,long length) throws Exception {
        var d=MessageDigest.getInstance("SHA-256");
        try(var ch=Files.newByteChannel(f)){ch.position(offset);var b=java.nio.ByteBuffer.allocate(1<<20);long left=length;
            while(left>0){b.clear();if(left<b.capacity())b.limit((int)left);int n=ch.read(b);if(n<0)break;d.update(b.array(),0,n);left-=n;}}
        return HexFormat.of().formatHex(d.digest());
    }
    byte[] part(int i) throws Exception {
        long off=(long)i*CHUNK;int len=(int)Math.min(CHUNK,size-off);byte[] b=new byte[len];
        try(var ch=Files.newByteChannel(video)){ch.position(off);var buf=java.nio.ByteBuffer.wrap(b);while(buf.hasRemaining()&&ch.read(buf)>=0){}}
        return b;
    }
    HttpRequest.Builder put(String id,int i,String partSha) {
        return HttpRequest.newBuilder(URI.create(h.base+"/api/v1/uploads/"+id+"/parts/"+i)).timeout(Duration.ofSeconds(120))
            .header("Authorization","Basic "+Base64.getEncoder().encodeToString("alice:fixture-alice".getBytes(StandardCharsets.UTF_8)))
            .header("Content-Type","application/octet-stream").header("X-Part-Sha256",partSha);
    }
    static double s(long nanos) {return Math.round((System.nanoTime()-nanos)/1e6)/1e3;}

    @Test void uploadDropResumeFinalizeRequestAndWorkerStream() throws Exception {
        int parts=(int)((size+CHUNK-1)/CHUNK);
        report.put("video",Map.of("path_name",video.getFileName().toString(),"size_bytes",size,"sha256",sha,"parts",parts,"chunk_bytes",CHUNK));
        report.put("clock","test JVM System.nanoTime (monotonic), loopback 127.0.0.1, same PC as server; seconds");
        var stages=new LinkedHashMap<String,Object>();report.put("stages_s",stages);
        long t=System.nanoTime();
        var created=h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",size,"sha256",sha));
        assertEquals(201,created.code(),String.valueOf(created.body()));stages.put("create",s(t));
        String id=created.body().get("upload_id").asText();assertEquals(parts,created.body().get("part_count").asInt());
        assertEquals(CHUNK,created.body().get("chunk_bytes").asInt());

        // Connection A: first half of the parts.
        int half=parts/2;var first=HttpClient.newHttpClient();t=System.nanoTime();long sent=0;
        for(int i=0;i<half;i++){byte[] b=part(i);var r=first.send(put(id,i,ArtifactStore.sha(b)).PUT(HttpRequest.BodyPublishers.ofByteArray(b)).build(),HttpResponse.BodyHandlers.ofString());assertEquals(201,r.statusCode(),r.body());sent+=b.length;}
        double firstWall=s(t);stages.put("connection_a_parts_0_to_"+(half-1),firstWall);report.put("connection_a_mib_per_s",Math.round(sent/1048576.0/firstWall*10)/10.0);

        // The next part is cut off after 5MiB: the client stream fails mid-body like a dropped network.
        byte[] cut=part(half);int keep=5*1048576;
        var broken=HttpRequest.BodyPublishers.ofInputStream(()->new InputStream(){int pos=0;
            @Override public int read() throws IOException {if(pos>=keep)throw new IOException("simulated connection drop");return cut[pos++]&0xff;}
            @Override public int read(byte[] b,int o,int n) throws IOException {if(pos>=keep)throw new IOException("simulated connection drop");int m=Math.min(n,keep-pos);System.arraycopy(cut,pos,b,o,m);pos+=m;return m;}});
        t=System.nanoTime();
        assertThrows(IOException.class,()->first.send(put(id,half,ArtifactStore.sha(cut)).PUT(broken).build(),HttpResponse.BodyHandlers.ofString()));
        stages.put("dropped_part_"+half+"_after_5MiB",s(t));

        // Connection B: a fresh client asks the server what arrived and sends only the missing parts.
        var second=HttpClient.newHttpClient();t=System.nanoTime();
        JsonNode status=null;
        for(int attempt=0;attempt<20;attempt++){ // the server may still be finishing the aborted request
            status=h.http("alice","GET","/api/v1/uploads/"+id,null).body();
            try(var listed=Files.list(h.root.resolve("uploads").resolve(id))){if(listed.noneMatch(f->f.toString().endsWith(".tmp")))break;}
            Thread.sleep(250);
        }
        stages.put("status_after_drop",s(t));
        Set<Integer> have=new TreeSet<>();for(JsonNode p:status.get("parts"))have.add(p.get("index").asInt());
        report.put("parts_on_server_after_drop",have);
        assertEquals(half,have.size(),"the cut part must not be recorded");assertFalse(have.contains(half));
        try(var listed=Files.list(h.root.resolve("uploads").resolve(id))){report.put("files_after_drop",listed.map(f->f.getFileName().toString()).sorted().toList());}
        t=System.nanoTime();sent=0;
        for(int i=0;i<parts;i++)if(!have.contains(i)){byte[] b=part(i);var r=second.send(put(id,i,ArtifactStore.sha(b)).PUT(HttpRequest.BodyPublishers.ofByteArray(b)).build(),HttpResponse.BodyHandlers.ofString());assertEquals(201,r.statusCode(),r.body());sent+=b.length;}
        double secondWall=s(t);stages.put("connection_b_missing_parts",secondWall);report.put("connection_b_mib_per_s",Math.round(sent/1048576.0/secondWall*10)/10.0);

        t=System.nanoTime();
        var done=h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null);
        stages.put("finalize_http",s(t));assertEquals(200,done.code(),String.valueOf(done.body()));
        assertEquals("media:"+id,done.body().get("input_ref").asText());
        var media=done.body().get("input").get("media");report.put("finalized_media",media);
        report.put("server_probe_wall_s",done.body().get("input").get("probe_wall_s"));report.put("server_finalize_wall_s",done.body().get("input").get("finalize_wall_s"));
        assertEquals(1280,media.get("width_px").asInt());assertEquals(720,media.get("height_px").asInt());
        try(var listed=Files.list(h.root.resolve("uploads").resolve(id))){var names=listed.map(f->f.getFileName().toString()).sorted().toList();report.put("files_after_finalize",names);assertEquals(parts,names.size());}

        t=System.nanoTime();
        var request=h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","real-"+id);
        stages.put("create_request",s(t));assertEquals(201,request.code(),String.valueOf(request.body()));
        report.put("request",Map.of("request_id",request.body().get("request_id").asText(),"state",request.body().get("state").asText()));

        var claim=h.http("worker","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID())).body().get("claim");
        t=System.nanoTime();
        var download=h.client.send(HttpRequest.newBuilder(URI.create(h.base+claim.get("input").get("download_path").asText())).timeout(Duration.ofSeconds(120))
            .header("Authorization","Basic "+Base64.getEncoder().encodeToString("worker:fixture-worker".getBytes(StandardCharsets.UTF_8))).GET().build(),HttpResponse.BodyHandlers.ofInputStream());
        var digest=MessageDigest.getInstance("SHA-256");long got=0;
        try(var in=download.body()){byte[] b=new byte[1<<20];int n;while((n=in.read(b))!=-1){digest.update(b,0,n);got+=n;}}
        stages.put("worker_stream_download",s(t));
        assertEquals(200,download.statusCode());assertEquals(size,got);assertEquals(sha,HexFormat.of().formatHex(digest.digest()));
        report.put("worker_download",Map.of("bytes",got,"sha256_matches",true,"content_length_header",download.headers().firstValueAsLong("content-length").orElse(-1)));
        h.http("worker","POST","/internal/v1/attempts/"+claim.get("attempt_id").asText()+"/fail?lease_epoch="+claim.get("lease_epoch").asText(),null);
        report.put("result","passed");
    }
}
