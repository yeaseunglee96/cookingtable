package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import tools.jackson.databind.JsonNode;

/**
 * S15P31E109-280 numbered-part upload over real loopback HTTP, PostgreSQL, filesystem and ffprobe.
 * Parts are 256KiB here (service.resumable.chunk-bytes) so a small generated video spans several parts;
 * the 16MiB production size is exercised by RealVideoResumableUploadTest with an actual 720p video.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ResumableUploadIntegrationTest {
    static final int CHUNK=262144;
    ServiceIntegrationTest h=new ServiceIntegrationTest();
    byte[] video;
    @BeforeAll void start() throws Exception {
        // The 20GiB free-disk reserve is a guard of the host, not part of what these tests check; without this they fail (507) on a machine with a fuller disk.
        h.extra.add("--service.resumable.disk-reserve-bytes=0");
        h.extra.add("--service.resumable.chunk-bytes="+CHUNK);h.start();Path file=h.root.resolve("parts-source.mp4");
        // No +faststart: moov is written at the end, so probing must seek across part boundaries through the manifest.
        var p=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=640x360:rate=30","-t","4","-c:v","libx264","-b:v","4M","-threads","1","-pix_fmt","yuv420p","-y",file.toString())
            .redirectError(ProcessBuilder.Redirect.DISCARD).start();
        assertTrue(p.waitFor(30,TimeUnit.SECONDS));assertEquals(0,p.exitValue());video=Files.readAllBytes(file);
        assertTrue(video.length>3*CHUNK,"test video must span several parts: "+video.length);
    }
    @AfterAll void close() throws Exception {h.stop();}

    int parts() {return (video.length+CHUNK-1)/CHUNK;}
    byte[] slice(int index) {return Arrays.copyOfRange(video,index*CHUNK,Math.min(video.length,(index+1)*CHUNK));}
    ServiceIntegrationTest.Reply put(String who,String id,int index,byte[] bytes,String sha) throws Exception {
        return h.http(who,"PUT","/api/v1/uploads/"+id+"/parts/"+index,bytes,"X-Part-Sha256",sha);
    }
    String created(byte[] bytes) throws Exception {
        var r=h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",bytes.length,"sha256",ArtifactStore.sha(bytes)));
        assertEquals(201,r.code(),String.valueOf(r.body()));return r.body().get("upload_id").asText();
    }

    @Test void interruptedUploadResumesFromServerManifestAndBecomesRequestInput() throws Exception {
        var create=h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",video.length,"sha256",ArtifactStore.sha(video)));
        assertEquals(201,create.code(),String.valueOf(create.body()));
        String id=create.body().get("upload_id").asText();
        assertEquals(CHUNK,create.body().get("chunk_bytes").asInt());assertEquals(parts(),create.body().get("part_count").asInt());
        assertEquals(0,create.body().get("parts").size());assertTrue(create.body().get("input_ref").isNull());
        // First connection sends only the even parts, out of order, then "drops".
        List<Integer> sent=new ArrayList<>();
        for(int i=parts()-1;i>=0;i--)if(i%2==0){byte[] b=slice(i);assertEquals(201,put("alice",id,i,b,ArtifactStore.sha(b)).code());sent.add(i);}
        assertEquals(409,h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        // A new client learns what arrived from the server, not from local memory.
        var status=h.http("alice","GET","/api/v1/uploads/"+id,null);assertEquals(200,status.code());
        Set<Integer> have=new TreeSet<>();
        for(JsonNode p:status.body().get("parts")) {
            int i=p.get("index").asInt();have.add(i);
            assertEquals((long)i*CHUNK,p.get("offset").asLong());assertEquals(slice(i).length,p.get("size_bytes").asInt());assertEquals(ArtifactStore.sha(slice(i)),p.get("sha256").asText());
        }
        assertEquals(new TreeSet<>(sent),have);
        for(int i=0;i<parts();i++)if(!have.contains(i)){byte[] b=slice(i);assertEquals(201,put("alice",id,i,b,ArtifactStore.sha(b)).code());}
        // Replaying an accepted part with the same bytes is harmless.
        assertEquals(200,put("alice",id,0,slice(0),ArtifactStore.sha(slice(0))).code());

        var done=h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null);assertEquals(200,done.code(),String.valueOf(done.body()));
        assertEquals("finalized",done.body().get("state").asText());assertEquals("media:"+id,done.body().get("input_ref").asText());
        var media=done.body().get("input").get("media");
        assertEquals(640,media.get("width_px").asInt());assertEquals(360,media.get("height_px").asInt());assertEquals("h264",media.get("video_codec").asText());
        assertEquals(4.0,media.get("duration_s").asDouble(),0.2);
        assertEquals(done.body().get("input_ref"),h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).body().get("input_ref"));
        assertEquals(409,put("alice",id,0,slice(0),ArtifactStore.sha(slice(0))).code());
        // No merged copy is created; the parts stay as numbered files.
        try(var listed=Files.list(h.root.resolve("uploads").resolve(id))) {assertEquals(parts(),listed.filter(f->f.getFileName().toString().endsWith(".part")).count());}
        assertFalse(Files.exists(h.root.resolve("inputs").resolve(id+".mp4")));

        var request=h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","parts-"+id);
        assertEquals(201,request.code(),String.valueOf(request.body()));
        assertEquals(404,h.http("bob","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","bob-parts").code());
        // The worker receives the exact original bytes, streamed from the parts in manifest order.
        var polled=h.http("worker","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID()));
        assertEquals(200,polled.code());var claim=polled.body().get("claim");assertFalse(claim.isNull());
        assertEquals(request.body().get("request_id").asText(),claim.get("request_id").asText());
        var input=h.http("worker","GET",claim.get("input").get("download_path").asText(),null);
        assertEquals(200,input.code());assertEquals(video.length,input.bytes().length);assertEquals(ArtifactStore.sha(video),ArtifactStore.sha(input.bytes()));
        h.http("worker","POST","/internal/v1/attempts/"+claim.get("attempt_id").asText()+"/fail?lease_epoch="+claim.get("lease_epoch").asText(),null);
    }

    @Test void partIntegrityOwnerRoleAndStateBoundaries() throws Exception {
        String id=created(video);byte[] first=slice(0),last=slice(parts()-1);
        assertEquals(400,put("alice",id,0,first,"not-a-hash").code());
        assertEquals(422,put("alice",id,0,first,"0".repeat(64)).code());
        assertEquals(422,put("alice",id,0,Arrays.copyOf(first,first.length-1),ArtifactStore.sha(Arrays.copyOf(first,first.length-1))).code());
        byte[] longer=Arrays.copyOf(first,first.length+1);assertEquals(413,put("alice",id,0,longer,ArtifactStore.sha(longer)).code());
        assertEquals(413,put("alice",id,parts()-1,first,ArtifactStore.sha(first)).code());
        assertEquals(400,put("alice",id,parts(),last,ArtifactStore.sha(last)).code());
        assertEquals(400,put("alice",id,-1,first,ArtifactStore.sha(first)).code());
        var plain=HttpRequest.newBuilder(URI.create(h.base+"/api/v1/uploads/"+id+"/parts/0")).header("Content-Type","text/plain").header("X-Part-Sha256",ArtifactStore.sha(first))
            .header("Authorization","Basic "+Base64.getEncoder().encodeToString("alice:fixture-alice".getBytes(StandardCharsets.UTF_8)))
            .PUT(HttpRequest.BodyPublishers.ofByteArray(first)).build();
        assertEquals(415,h.client.send(plain,HttpResponse.BodyHandlers.ofByteArray()).statusCode());
        assertEquals(201,put("alice",id,0,first,ArtifactStore.sha(first)).code());
        byte[] other=first.clone();other[0]^=1;assertEquals(409,put("alice",id,0,other,ArtifactStore.sha(other)).code());
        assertEquals(404,h.http("bob","GET","/api/v1/uploads/"+id,null).code());
        assertEquals(404,put("bob",id,1,slice(1),ArtifactStore.sha(slice(1))).code());
        assertEquals(404,h.http("bob","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        assertEquals(403,h.http("worker","GET","/api/v1/uploads/"+id,null).code());
        assertEquals(401,h.http(null,"GET","/api/v1/uploads/"+id,null).code());
        assertEquals(413,h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",4294967297L,"sha256","a".repeat(64))).code());
        assertEquals(400,h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",10,"sha256","xyz")).code());
        assertEquals(400,h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",0,"sha256","a".repeat(64))).code());
        assertEquals(400,h.http("alice","POST","/api/v1/uploads",Map.of("size_bytes",10,"sha256","a".repeat(64),"path","C:/x")).code());
        // Expired sessions keep their record but refuse new parts and finalize.
        h.db.update("UPDATE robotable_service.upload_session SET expires_at=created_at+interval '1 millisecond' WHERE id=?",UUID.fromString(id));
        assertEquals(410,put("alice",id,1,slice(1),ArtifactStore.sha(slice(1))).code());
        assertEquals(410,h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        assertEquals("expired",h.http("alice","GET","/api/v1/uploads/"+id,null).body().get("state").asText());
    }

    @Test void nonVideoPartsAreRefusedAtFinalizeAndNeverBecomeInputs() throws Exception {
        byte[] junk=new byte[CHUNK+100];new Random(280).nextBytes(junk);String id=created(junk);
        assertEquals(201,put("alice",id,0,Arrays.copyOf(junk,CHUNK),ArtifactStore.sha(Arrays.copyOf(junk,CHUNK))).code());
        byte[] tail=Arrays.copyOfRange(junk,CHUNK,junk.length);assertEquals(201,put("alice",id,1,tail,ArtifactStore.sha(tail)).code());
        assertEquals(422,h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        assertEquals("receiving",h.http("alice","GET","/api/v1/uploads/"+id,null).body().get("state").asText());
        assertEquals(404,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","junk-"+id).code());
    }

    // S15P31E109-869: the app's 그만두기 empties an unfinished upload of its owner; another account, a finalized upload and a repeat are handled
    @Test void theOwnerEmptiesAnUnfinishedUploadButNotAFinishedOne() throws Exception {
        String id=created(video);byte[] first=slice(0);
        assertEquals(201,put("alice",id,0,first,ArtifactStore.sha(first)).code());
        Path dir=h.root.resolve("uploads").resolve(id);assertTrue(Files.isDirectory(dir));
        assertEquals(404,h.http("bob","DELETE","/api/v1/uploads/"+id,null).code());
        assertEquals(401,h.http(null,"DELETE","/api/v1/uploads/"+id,null).code());
        var gone=h.http("alice","DELETE","/api/v1/uploads/"+id,null);
        assertEquals(200,gone.code(),String.valueOf(gone.body()));
        assertTrue(gone.body().get("purged").asBoolean());assertFalse(gone.body().get("already").asBoolean());
        assertEquals(first.length,gone.body().get("bytes_removed").asLong());
        assertFalse(Files.exists(dir));
        assertEquals("purged",h.http("alice","GET","/api/v1/uploads/"+id,null).body().get("state").asText());
        assertEquals(410,put("alice",id,1,slice(1),ArtifactStore.sha(slice(1))).code());   // the app then starts a new session
        assertTrue(h.http("alice","DELETE","/api/v1/uploads/"+id,null).body().get("already").asBoolean());
        assertNotNull(h.db.queryForObject("SELECT purged_at FROM robotable_service.upload_session WHERE id=?",Object.class,UUID.fromString(id)));
        // a finished upload may already be a request's input: it stays
        var done=uploadAndFinalize(video);assertEquals(200,done.code(),String.valueOf(done.body()));
        String doneId=done.body().get("upload_id").asText();
        assertEquals(409,h.http("alice","DELETE","/api/v1/uploads/"+doneId,null).code());
        assertEquals("finalized",h.http("alice","GET","/api/v1/uploads/"+doneId,null).body().get("state").asText());
    }

    // A tiny 1 fps video of the given length: only its duration matters here (ffprobe reads it from the container).
    byte[] longVideo(int seconds) throws Exception {
        Path file=h.root.resolve("long-"+seconds+".mp4");
        var p=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=1","-t",String.valueOf(seconds),"-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-y",file.toString())
            .redirectError(ProcessBuilder.Redirect.DISCARD).start();
        assertTrue(p.waitFor(120,TimeUnit.SECONDS));assertEquals(0,p.exitValue());
        return Files.readAllBytes(file);
    }
    ServiceIntegrationTest.Reply uploadAndFinalize(byte[] bytes) throws Exception {
        String id=created(bytes);
        for(int i=0;i*CHUNK<bytes.length;i++){byte[] b=Arrays.copyOfRange(bytes,i*CHUNK,Math.min(bytes.length,(i+1)*CHUNK));assertEquals(201,put("alice",id,i,b,ArtifactStore.sha(b)).code());}
        return h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null);
    }

    // S15P31E109-779: people film 20 to 60 minutes. 25 minutes was over the old 1290 s limit; 61 minutes is over the new 3600 s one.
    @Test void aVideoPastTheOldLimitIsTakenAndOnePastTheNewLimitIsRefused() throws Exception {
        var ok=uploadAndFinalize(longVideo(1500));
        assertEquals(200,ok.code(),String.valueOf(ok.body()));
        assertEquals(1500.0,ok.body().get("input").get("media").get("duration_s").asDouble(),1.5);
        var tooLong=uploadAndFinalize(longVideo(3700));
        assertEquals(422,tooLong.code(),String.valueOf(tooLong.body()));
        assertTrue(String.valueOf(tooLong.body()).contains("media_limit_exceeded"),String.valueOf(tooLong.body()));
    }

    @Test void capabilitiesAdvertiseResumableUploadAndSingleFileInputsStillWork() throws Exception {
        var c=h.http("alice","GET","/api/v1/capabilities",null).body().get("resumable_upload");
        assertEquals(16777216,c.get("chunk_max_bytes").asInt());assertEquals(4294967296L,c.get("max_total_bytes").asLong());
        // S15P31E109-779: the packaged default is 60 minutes (it was 1290 s); the app reads this value to say what it takes
        assertEquals(3600,c.get("max_duration_s").asInt());
        assertEquals(CHUNK,c.get("chunk_bytes").asInt());assertFalse(c.get("merged_copy").asBoolean());
        // Large part uploads are counted separately and do not consume the 64MiB single-file owner quota.
        String boundary="robotable-"+UUID.randomUUID();var out=new ByteArrayOutputStream();
        out.write(("--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.mp4\"\r\nContent-Type: video/mp4\r\n\r\n").getBytes(StandardCharsets.UTF_8));
        out.write(video);out.write(("\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8));
        var request=HttpRequest.newBuilder(URI.create(h.base+"/api/v1/inputs")).header("Content-Type","multipart/form-data; boundary="+boundary)
            .header("Authorization","Basic "+Base64.getEncoder().encodeToString("alice:fixture-alice".getBytes(StandardCharsets.UTF_8)))
            .POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray())).build();
        assertEquals(201,h.client.send(request,HttpResponse.BodyHandlers.ofByteArray()).statusCode());
    }
}
