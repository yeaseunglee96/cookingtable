package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import tools.jackson.databind.JsonNode;

/**
 * S15P31E109-562: the app service takes a consented video out of this service (status, exact bytes) and has it deleted (purge),
 * over real loopback HTTP, PostgreSQL, filesystem and ffprobe. The shared key is the only way in; a login does not open the route.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class DeliveryIntegrationTest {
    static final int CHUNK=262144;
    static final String KEY="delivery-test-key-0123456789";
    ServiceIntegrationTest h=new ServiceIntegrationTest();
    byte[] video;

    @BeforeAll void start() throws Exception {
        Path file=Files.createTempFile("delivery-source-",".mp4");
        var p=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=640x360:rate=30","-t","4","-c:v","libx264","-b:v","4M","-threads","1","-pix_fmt","yuv420p","-y",file.toString())
            .redirectError(ProcessBuilder.Redirect.DISCARD).start();
        assertTrue(p.waitFor(30,TimeUnit.SECONDS));assertEquals(0,p.exitValue());
        video=Files.readAllBytes(file);Files.delete(file);
        assertTrue(video.length>3*CHUNK,"test video must span several parts: "+video.length);
        // no 20GiB free-disk reserve here: these tests are about deletion, not about the disk guard
        h.extra.add("--service.resumable.chunk-bytes="+CHUNK);h.extra.add("--service.internal-key="+KEY);h.extra.add("--service.resumable.disk-reserve-bytes=0");h.start();
    }
    @AfterAll void close() throws Exception {h.stop();}

    int parts() {return (video.length+CHUNK-1)/CHUNK;}
    byte[] slice(int index) {return Arrays.copyOfRange(video,index*CHUNK,Math.min(video.length,(index+1)*CHUNK));}
    /** An upload by a login user; with finalize=false only the even parts arrive, like a connection that broke. */
    String upload(String who,boolean finalizeIt) throws Exception {
        var create=h.http(who,"POST","/api/v1/uploads",Map.of("size_bytes",video.length,"sha256",ArtifactStore.sha(video)));
        assertEquals(201,create.code(),String.valueOf(create.body()));
        String id=create.body().get("upload_id").asText();
        for(int i=0;i<parts();i++)if(finalizeIt||i%2==0) {
            byte[] b=slice(i);assertEquals(201,h.http(who,"PUT","/api/v1/uploads/"+id+"/parts/"+i,b,"X-Part-Sha256",ArtifactStore.sha(b)).code());
        }
        if(finalizeIt)assertEquals(200,h.http(who,"POST","/api/v1/uploads/"+id+"/finalize",null).code());
        return id;
    }
    ServiceIntegrationTest.Reply internal(String method,String path) throws Exception {return h.http(null,method,"/internal/v1/delivery"+path,null,"X-Internal-Key",KEY);}
    Path folder(String id) {return h.root.resolve("uploads").resolve(id);}

    @Test void onlyTheSharedKeyOpensTheRouteAndALoginDoesNot() throws Exception {
        String id=upload("alice",true);
        for(String call:List.of("GET /uploads/"+id,"GET /uploads/"+id+"/content","DELETE /uploads/"+id)) {
            String[] mp=call.split(" ");String path="/internal/v1/delivery"+mp[1];
            assertEquals(401,h.http(null,mp[0],path,null).code(),"no key: "+call);
            assertEquals(401,h.http(null,mp[0],path,null,"X-Internal-Key","wrong-key").code(),"wrong key: "+call);
            assertEquals(401,h.http(null,mp[0],path,null,"X-Internal-Key",KEY+"x").code(),"almost the key: "+call);
            // the owner's own login (Basic here, the login token in production) is not the key
            assertEquals(401,h.http("alice",mp[0],path,null).code(),"owner login: "+call);
        }
        assertTrue(Files.isDirectory(folder(id)),"nothing was deleted by the refused calls");
        assertEquals(404,internal("GET","/uploads/"+UUID.randomUUID()).code());
        assertEquals(404,internal("DELETE","/uploads/"+UUID.randomUUID()).code());
        assertEquals(400,internal("GET","/uploads/not-a-uuid").code());
        // The worker routes keep their own role; the delivery key does not open them.
        assertEquals(403,h.http("alice","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID()),"X-Internal-Key",KEY).code());
    }

    @Test void withoutAConfiguredKeyTheRouteDoesNotExist() {
        var off=new DeliveryApi(null,"");
        for(Runnable call:List.<Runnable>of(()->off.status(KEY,UUID.randomUUID()),()->off.content(KEY,UUID.randomUUID()),()->off.purge(KEY,UUID.randomUUID()))) {
            var e=assertThrows(Problem.class,call::run);assertEquals(404,e.status);
        }
        assertEquals(404,assertThrows(Problem.class,()->new DeliveryApi(null,"  ").status(null,UUID.randomUUID())).status);
    }

    @Test void statusNamesTheOwnerAndStateAndContentIsTheExactVideoEvenAfterTheInputWindow() throws Exception {
        String id=upload("alice",false);
        var s=internal("GET","/uploads/"+id);assertEquals(200,s.code(),String.valueOf(s.body()));
        assertEquals("alice",s.body().get("owner_id").asText());assertEquals("receiving",s.body().get("state").asText());
        assertEquals(video.length,s.body().get("size_bytes").asLong());assertEquals(ArtifactStore.sha(video),s.body().get("sha256").asText());
        assertEquals(parts(),s.body().get("part_count").asInt());assertTrue(s.body().get("received_parts").asInt()<parts());
        assertEquals(Set.of("upload_id","owner_id","state","size_bytes","sha256","part_count","received_parts","expires_at"),fields(s.body()),"no path or file name leaves this service");
        assertEquals(409,internal("GET","/uploads/"+id+"/content").code(),"an unfinished upload is not a video yet");
        for(int i=1;i<parts();i+=2){byte[] b=slice(i);assertEquals(201,h.http("alice","PUT","/api/v1/uploads/"+id+"/parts/"+i,b,"X-Part-Sha256",ArtifactStore.sha(b)).code());}
        assertEquals(200,h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        assertEquals("finalized",internal("GET","/uploads/"+id).body().get("state").asText());
        var c=internal("GET","/uploads/"+id+"/content");assertEquals(200,c.code());
        assertArrayEquals(video,c.bytes(),"the parts come back as the original bytes, in order");
        // The 30 minute window only limits new requests; the retained bytes stay readable for delivery.
        h.db.update("UPDATE robotable_service.media_input SET expires_at=created_at+interval '1 millisecond' WHERE id=?::uuid",id);
        assertEquals("expired",h.http("alice","GET","/api/v1/uploads/"+id,null).body().get("input").get("state").asText());
        assertArrayEquals(video,internal("GET","/uploads/"+id+"/content").bytes());
        // a damaged part file is noticed by the receiver's hash; here the missing file is refused outright
        Files.delete(folder(id).resolve("0.part"));
        assertEquals(409,internal("GET","/uploads/"+id+"/content").code());
    }

    @Test void purgeDeletesTheFilesKeepsTheRowsAndTheUploadCanNeverBeUsedAgain() throws Exception {
        String id=upload("alice",true),other=upload("alice",true);
        assertTrue(Files.isDirectory(folder(id)));
        var p=internal("DELETE","/uploads/"+id);assertEquals(200,p.code(),String.valueOf(p.body()));
        assertTrue(p.body().get("purged").asBoolean());assertFalse(p.body().get("already").asBoolean());assertEquals(video.length,p.body().get("bytes_removed").asLong());
        assertFalse(Files.exists(folder(id)),"the parts are gone from disk");
        assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.upload_session WHERE id=?::uuid AND purged_at IS NOT NULL AND owner_id='alice'",Integer.class,id),"the row stays as the record");
        assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.media_input WHERE id=?::uuid AND purged_at IS NOT NULL",Integer.class,id));
        assertEquals(parts(),h.db.queryForObject("SELECT count(*) FROM robotable_service.upload_part WHERE upload_id=?::uuid",Integer.class,id),"part hashes stay as evidence");
        // repeating is harmless
        var again=internal("DELETE","/uploads/"+id);assertEquals(200,again.code());assertTrue(again.body().get("already").asBoolean());
        // nobody can use it any more
        assertEquals("purged",internal("GET","/uploads/"+id).body().get("state").asText());
        assertEquals(410,internal("GET","/uploads/"+id+"/content").code());
        var mine=h.http("alice","GET","/api/v1/uploads/"+id,null);assertEquals("purged",mine.body().get("state").asText());assertTrue(mine.body().get("input_ref").isNull());
        assertEquals(410,h.http("alice","PUT","/api/v1/uploads/"+id+"/parts/0",slice(0),"X-Part-Sha256",ArtifactStore.sha(slice(0))).code());
        assertEquals(410,h.http("alice","POST","/api/v1/uploads/"+id+"/finalize",null).code());
        var request=h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","purged-"+id);
        assertEquals(410,request.code(),"a purged input cannot start an analysis");
        assertEquals(410,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","media:"+id),"Idempotency-Key","purged-"+id).code());
        // another upload is untouched
        assertTrue(Files.isDirectory(folder(other)));assertArrayEquals(video,internal("GET","/uploads/"+other+"/content").bytes());
    }

    @Test void anUnfinishedUploadCanBePurgedToo() throws Exception {
        String id=upload("bob",false);
        assertTrue(Files.isDirectory(folder(id)));
        var p=internal("DELETE","/uploads/"+id);assertEquals(200,p.code(),String.valueOf(p.body()));assertTrue(p.body().get("bytes_removed").asLong()>0);
        assertFalse(Files.exists(folder(id)));
        assertEquals(410,h.http("bob","PUT","/api/v1/uploads/"+id+"/parts/1",slice(1),"X-Part-Sha256",ArtifactStore.sha(slice(1))).code());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.media_input WHERE id=?::uuid",Integer.class,id),"it was never a media input");
    }

    static Set<String> fields(JsonNode n) {var out=new TreeSet<String>();n.propertyNames().forEach(out::add);return out;}
}
