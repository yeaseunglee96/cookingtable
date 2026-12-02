package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import tools.jackson.databind.JsonNode;

/** New isolated media tests; real multipart, FFmpeg bytes/probe/decode and PostgreSQL, no models. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class MediaIntegrationTest {
    ServiceIntegrationTest h=new ServiceIntegrationTest();
    byte[] video;
    @BeforeAll void start() throws Exception {
        h.start();Path file=h.root.resolve("source.mp4");
        var p=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=10","-t","1","-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart","-y",file.toString()).redirectError(ProcessBuilder.Redirect.DISCARD).start();
        assertTrue(p.waitFor(15,TimeUnit.SECONDS));assertEquals(0,p.exitValue());video=Files.readAllBytes(file);
    }
    @AfterAll void close() throws Exception {h.stop();}
    ServiceIntegrationTest.Reply upload(String who,byte[] bytes,String mime) throws Exception {
        String boundary="robotable-"+UUID.randomUUID();var out=new ByteArrayOutputStream();
        out.write(("--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"../../untrusted-name.mp4\"\r\nContent-Type: "+mime+"\r\n\r\n").getBytes(StandardCharsets.UTF_8));out.write(bytes);out.write(("\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8));
        var b=HttpRequest.newBuilder(URI.create(h.base+"/api/v1/inputs")).header("Content-Type","multipart/form-data; boundary="+boundary);
        if(who!=null)b.header("Authorization","Basic "+Base64.getEncoder().encodeToString((who+":fixture-"+who).getBytes(StandardCharsets.UTF_8)));
        var response=h.client.send(b.POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray())).build(),HttpResponse.BodyHandlers.ofByteArray());
        return new ServiceIntegrationTest.Reply(response.statusCode(),h.json.readTree(response.body()),response.body());
    }
    JsonNode finalized() throws Exception {
        var r=upload("alice",video,"video/mp4");assertEquals(201,r.code(),r.body().toString());
        var f=h.http("alice","POST","/api/v1/inputs/"+r.body().get("upload_id").asText()+"/finalize",Map.of("expected_sha256",r.body().get("sha256").asText(),"expected_size_bytes",video.length));
        assertEquals(200,f.code(),f.body().toString());return f.body();
    }
    UUID request(JsonNode input,String key) throws Exception {
        var r=h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input.get("input_ref").asText()),"Idempotency-Key",key);
        assertEquals(201,r.code(),r.body().toString());return UUID.fromString(r.body().get("request_id").asText());
    }
    @Test void ownerHashFinalizeExpiryAndReplayPreserveIdentity() throws Exception {
        var u=upload("alice",video,"video/mp4");assertEquals(201,u.code());String id=u.body().get("upload_id").asText();
        assertEquals(ArtifactStore.sha(video),u.body().get("sha256").asText());assertTrue(u.body().get("input_ref").isNull());
        var expected=Map.of("expected_sha256",ArtifactStore.sha(video),"expected_size_bytes",video.length);
        assertEquals(404,h.http("bob","GET","/api/v1/inputs/"+id,null).code());
        assertEquals(404,h.http("bob","POST","/api/v1/inputs/"+id+"/finalize",expected).code());
        assertEquals(409,h.http("alice","POST","/api/v1/inputs/"+id+"/finalize",Map.of("expected_sha256","0".repeat(64),"expected_size_bytes",video.length)).code());
        var f=h.http("alice","POST","/api/v1/inputs/"+id+"/finalize",expected);assertEquals(200,f.code(),f.body().toString());
        assertEquals("media:"+id,f.body().get("input_ref").asText());
        assertEquals(f.body().get("input_ref"),h.http("alice","POST","/api/v1/inputs/"+id+"/finalize",expected).body().get("input_ref"));
        UUID request=request(f.body(),"expires-"+id);
        assertEquals(404,h.http("bob","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","cross-owner").code());
        h.db.update("UPDATE robotable_service.media_input SET expires_at=created_at+interval '1 millisecond' WHERE id=?",UUID.fromString(id));
        assertEquals(410,h.http("alice","POST","/api/v1/inputs/"+id+"/finalize",expected).code());
        assertEquals(410,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","new-expired").code());
        assertEquals(request.toString(),h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","expires-"+id).body().get("request_id").asText());
        var polled=h.http("worker","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID()));assertEquals(200,polled.code());
        assertEquals("failed",h.http("alice","GET","/api/v1/requests/"+request,null).body().get("state").asText());
    }
    @Test void multipartContentSizeRoleAndUnfinalizedBoundaries() throws Exception {
        assertEquals(401,upload(null,video,"video/mp4").code());assertEquals(403,upload("worker",video,"video/mp4").code());
        assertEquals(415,upload("alice",video,"text/plain").code());
        assertEquals(413,upload("alice",new byte[33554433],"video/mp4").code());
        var fake=upload("alice","not a video".getBytes(StandardCharsets.UTF_8),"video/mp4");assertEquals(201,fake.code());
        String id=fake.body().get("upload_id").asText();
        assertEquals(422,h.http("alice","POST","/api/v1/inputs/"+id+"/finalize",Map.of("expected_sha256",fake.body().get("sha256").asText(),"expected_size_bytes",11)).code());
        assertEquals(409,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","unfinalized").code());
        assertEquals(400,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","https://127.0.0.1/private"),"Idempotency-Key","url").code());
    }
    @Test void actualDecodeManifestProgressPublicationAndRuntimeMatchSource() throws Exception {
        JsonNode in=finalized();UUID id=request(in,UUID.randomUUID().toString());
        var next=h.http("worker","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID()));assertEquals(200,next.code());JsonNode a=next.body().get("claim");
        assertNotNull(a);assertEquals(id.toString(),a.get("request_id").asText());assertEquals("local-media",a.get("adapter_mode").asText());
        String source=a.get("input").get("download_path").asText();assertArrayEquals(video,h.http("worker","GET",source,null).bytes());assertEquals(403,h.http("alice","GET",source,null).code());
        Map<String,Object> progress=new LinkedHashMap<>();progress.put("stage","decode");progress.put("completed_units",null);progress.put("total_units",null);progress.put("unit","frames");progress.put("process_wall_s",null);
        assertEquals(200,h.http("worker","POST",h.path(a,"progress"),progress).code());
        JsonNode status=h.http("alice","GET","/api/v1/requests/"+id,null).body();assertTrue(status.get("progress").get("total_units").isNull());assertTrue(status.get("progress").get("eta_s").isNull());assertFalse(status.get("stale").asBoolean());
        long started=System.nanoTime();Path local=h.root.resolve("worker-source.mp4");Files.write(local,video);
        long probeStarted=System.nanoTime();var probe=new ProcessBuilder("ffprobe","-v","error","-show_entries","format=duration","-of","json",local.toString()).redirectError(ProcessBuilder.Redirect.DISCARD).start();
        byte[] probeBytes=probe.getInputStream().readNBytes(65537);assertTrue(probe.waitFor(10,TimeUnit.SECONDS));assertEquals(0,probe.exitValue());assertTrue(probeBytes.length>0);double probeWall=(System.nanoTime()-probeStarted)/1e9;
        long decodeStarted=System.nanoTime();
        var process=new ProcessBuilder("ffmpeg","-v","error","-threads","1","-protocol_whitelist","file,pipe","-i",local.toString(),"-t","5","-map","0:v:0","-an","-vf","scale=64:64","-frames:v","120","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1").redirectError(ProcessBuilder.Redirect.DISCARD).start();
        byte[] decoded=process.getInputStream().readNBytes(2097153);assertTrue(process.waitFor(10,TimeUnit.SECONDS));assertEquals(0,process.exitValue());double decodeWall=(System.nanoTime()-decodeStarted)/1e9;
        var decode=new LinkedHashMap<String,Object>();decode.put("frames_decoded",decoded.length/(64*64*3));decode.put("output_bytes",decoded.length);decode.put("output_sha256",ArtifactStore.sha(decoded));decode.put("first_pts_s",null);decode.put("last_pts_s",null);
        var manifest=Map.of("schema_version","robotable.media-analysis.v1","kind","media-analysis-only","source",Map.of("input_ref",in.get("input_ref").asText(),"sha256",ArtifactStore.sha(video),"size_bytes",video.length),
            "media",Map.of("duration_s",in.get("media").get("duration_s").asDouble(),"frame_rate",10.0,"width_px",160,"height_px",90,"video_codec","h264"),"decode",decode,
            "metrics",Map.of("probe_wall_s",probeWall,"decode_wall_s",decodeWall,"process_wall_s",(System.nanoTime()-started)/1e9),"limits",Map.of("max_wall_s",30,"max_decode_frames",120,"max_decode_span_s",5,"threads",1),"model_calls",0);
        byte[] payload=h.json.writeValueAsBytes(manifest);
        long stagedBefore;try(var fs=Files.list(h.root.resolve("staged"))){stagedBefore=fs.count();}
        for(String target:List.of("top","source","media","decode","metrics","limits")) {
            var poisoned=(tools.jackson.databind.node.ObjectNode)h.json.readTree(payload);
            var object=target.equals("top")?poisoned:(tools.jackson.databind.node.ObjectNode)poisoned.get(target);
            object.put("local_path","C:/private/worker/raw_receipt-secret.json");
            byte[] privateBytes=h.json.writeValueAsBytes(poisoned);
            assertEquals(422,h.http("worker","POST",h.path(a,"artifacts"),privateBytes,"X-Content-SHA256",ArtifactStore.sha(privateBytes)).code(),target);
        }
        var wrongType=(tools.jackson.databind.node.ObjectNode)h.json.readTree(payload);
        ((tools.jackson.databind.node.ObjectNode)wrongType.get("decode")).set("first_pts_s",h.json.createObjectNode().put("raw_receipt","private-worker-text"));
        byte[] privatePts=h.json.writeValueAsBytes(wrongType);
        assertEquals(422,h.http("worker","POST",h.path(a,"artifacts"),privatePts,"X-Content-SHA256",ArtifactStore.sha(privatePts)).code());
        String duplicate="{\"source\":{\"local_path\":\"private-shadowed-field\"},"+new String(payload,StandardCharsets.UTF_8).substring(1);
        byte[] trailing=(new String(payload,StandardCharsets.UTF_8)+"\n{\"raw_receipt\":\"private-trailing-data\"}").getBytes(StandardCharsets.UTF_8);
        for(byte[] poisoned:List.of(duplicate.getBytes(StandardCharsets.UTF_8),trailing))
            assertEquals(422,h.http("worker","POST",h.path(a,"artifacts"),poisoned,"X-Content-SHA256",ArtifactStore.sha(poisoned)).code());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.artifact WHERE attempt_id=?",Integer.class,UUID.fromString(a.get("attempt_id").asText())));
        try(var fs=Files.list(h.root.resolve("staged"))){assertEquals(stagedBefore,fs.count());}
        assertEquals(409,h.http("alice","GET","/api/v1/requests/"+id+"/result",null).code());
        UUID artifact=h.stage(a,payload);assertEquals(200,h.complete(a,artifact).code());
        var result=h.http("alice","GET","/api/v1/requests/"+id+"/result",null);assertEquals(200,result.code());assertEquals("media-analysis-only",result.body().get("analysis").get("kind").asText());assertFalse(result.body().get("analysis").has("recipe"));
        assertEquals(decoded.length,result.body().get("analysis").get("decode").get("output_bytes").asLong());
        byte[] publicBytes=h.http("alice","GET","/api/v1/requests/"+id+"/artifacts/"+artifact,null).bytes();
        assertArrayEquals(payload,publicBytes);assertFalse(new String(publicBytes,StandardCharsets.UTF_8).contains("private"));
        assertEquals(404,h.http("bob","GET","/api/v1/requests/"+id+"/result",null).code());
        var runtime=h.http("ops","GET","/ops/v1/runtime?limit=1",null);assertEquals(200,runtime.code());assertEquals(300,runtime.body().get("throughput").get("window_s").asInt());assertTrue(runtime.body().get("throughput").get("completed_request_count").asLong()>=1);assertTrue(runtime.body().get("stage_observations").size()>=1);
        assertTrue(runtime.body().get("instance_id").asText().startsWith("local-service:"));
        var observed=runtime.body().get("requests").get(0);assertEquals(1,observed.get("attempt_count").asLong());assertTrue(observed.get("queue_wait_s").asDouble()>=0);
        assertTrue(observed.get("measurements").get("decode_wall_s").asDouble()>0);assertEquals("validated-published-artifact",observed.get("measurements").get("source").asText());
        assertEquals(ArtifactStore.sha(payload),observed.get("measurements").get("artifact").get("sha256").asText());
        assertEquals(payload.length,observed.get("measurements").get("artifact").get("size_bytes").asLong());
        assertEquals(403,h.http("alice","GET","/ops/v1/runtime",null).code());assertEquals(403,h.http("worker","GET","/ops/v1/runtime",null).code());assertEquals(401,h.http(null,"GET","/ops/v1/runtime",null).code());
        Files.write(h.root.resolve("published").resolve(artifact.toString()),"private-corrupt-source-must-not-be-forwarded".getBytes(StandardCharsets.UTF_8));
        var invalid=h.http("ops","GET","/ops/v1/runtime?limit=1",null);assertEquals(200,invalid.code());
        assertTrue(invalid.body().get("requests").get(0).get("measurements").isNull());assertEquals("artifact_integrity_error",invalid.body().get("requests").get(0).get("measurement_error").asText());
        assertFalse(invalid.body().toString().contains("private-corrupt-source"));
    }
    @Test void invalidMediaResultAndCancelledSourceCannotPublish() throws Exception {
        JsonNode in=finalized();UUID id=request(in,UUID.randomUUID().toString());JsonNode a=h.claim(id);
        byte[] bad="{\"recipe\":\"fake\"}".getBytes(StandardCharsets.UTF_8);
        assertEquals(422,h.http("worker","POST",h.path(a,"artifacts"),bad,"X-Content-SHA256",ArtifactStore.sha(bad)).code());
        assertEquals(200,h.http("alice","POST","/api/v1/requests/"+id+"/cancel",null,"Idempotency-Key","cancel").code());
        assertEquals(409,h.http("worker","GET",a.get("input").get("download_path").asText(),null).code());
    }
    @Test void additiveMigrationPreservesV1RowsAndCannotClean() throws Exception {
        var health=h.http(null,"GET","/api/healthz",null);assertFalse(health.body().get("worker_orchestration").get("configured").asBoolean());
        UUID fixture=h.create();assertEquals("queued",h.http("alice","GET","/api/v1/requests/"+fixture,null).body().get("state").asText());
        var flyway=h.app.getBean(org.flywaydb.core.Flyway.class);assertTrue(flyway.validateWithResult().validationSuccessful);assertEquals(0,flyway.migrate().migrationsExecuted);
        assertThrows(Exception.class,flyway::clean);assertEquals(0,h.db.queryForObject("SELECT count(*) FROM pg_namespace WHERE nspname='recipe_pilot'",Integer.class));
        new org.springframework.jdbc.core.JdbcTemplate(h.pg.getPostgresDatabase()).execute("CREATE DATABASE task209_v1_upgrade");
        var ds=new org.springframework.jdbc.datasource.DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+h.pg.getPort()+"/task209_v1_upgrade","postgres","");
        org.flywaydb.core.Flyway.configure().dataSource(ds).locations("classpath:db/migration").target("1").cleanDisabled(true).load().migrate();
        var prior=new org.springframework.jdbc.core.JdbcTemplate(ds);UUID old=UUID.randomUUID();
        prior.update("INSERT INTO robotable_service.request(id,owner_id,idempotency_key,input_ref,state) VALUES (?,'alice','prior-v1','fixture:sample-v1','queued')",old);
        var accepted=prior.queryForObject("SELECT accepted_at FROM robotable_service.request WHERE id=?",java.sql.Timestamp.class,old);
        var upgrade=org.flywaydb.core.Flyway.configure().dataSource(ds).locations("classpath:db/migration").cleanDisabled(true).load();
        // The integrated service applies V2..V8 after the preserved V1 database (V7: S15P31E109-280 part uploads, V8: S15P31E109-562 purge flag).
        assertEquals(8,upgrade.migrate().migrationsExecuted);assertEquals("queued",prior.queryForObject("SELECT state FROM robotable_service.request WHERE id=?",String.class,old));
        assertEquals(accepted,prior.queryForObject("SELECT accepted_at FROM robotable_service.request WHERE id=?",java.sql.Timestamp.class,old));
        assertEquals("fixture:sample-v1",prior.queryForObject("SELECT input_ref FROM robotable_service.request WHERE id=?",String.class,old));
    }
}
