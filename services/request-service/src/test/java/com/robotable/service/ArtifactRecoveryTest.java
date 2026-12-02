package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Real filesystem recovery/conflict/alias checks plus fenced HTTP; no mocks or worker/model calls. */
class ArtifactRecoveryTest {
    @TempDir Path base;
    @Test void missingStagingRecoversOnWriteButHealthDoesNotMutate() throws Exception {
        Path root=base.resolve("storage");var store=new ArtifactStore(root.toString());
        byte[] original="existing published evidence".getBytes(StandardCharsets.UTF_8);UUID old=UUID.randomUUID();
        store.stage(old,original);store.publish(old,ArtifactStore.sha(original),original.length);
        Files.delete(root.resolve("staged"));assertEquals("degraded",store.status().get("status"));assertFalse(Files.exists(root.resolve("staged")));
        UUID fresh=UUID.randomUUID();byte[] bytes="new exact bytes".getBytes(StandardCharsets.UTF_8);store.stage(fresh,bytes);store.publish(fresh,ArtifactStore.sha(bytes),bytes.length);
        assertArrayEquals(bytes,store.read(fresh,ArtifactStore.sha(bytes),bytes.length));assertArrayEquals(original,store.read(old,ArtifactStore.sha(original),original.length));assertEquals("ready",store.status().get("status"));
    }
    @Test void obstructedDirectoryFailsWithoutOverwritingAndSafeHealthRetainsFailure() throws Exception {
        Path root=base.resolve("storage");var store=new ArtifactStore(root.toString());Files.delete(root.resolve("staged"));byte[] sentinel="private sentinel".getBytes();Files.write(root.resolve("staged"),sentinel);
        Problem p=assertThrows(Problem.class,()->store.stage(UUID.randomUUID(),new byte[]{1}));assertEquals(503,p.status);assertArrayEquals(sentinel,Files.readAllBytes(root.resolve("staged")));assertEquals("degraded",store.status().get("status"));
        String health=ResearchDto.json(store.status());assertFalse(health.contains(root.toString()));assertFalse(health.contains("private sentinel"));assertTrue(health.contains("filesystem_io"));
    }
    @Test void existingArtifactIdNeverOverwritesOriginalBytes() throws Exception {
        var store=new ArtifactStore(base.resolve("storage").toString());UUID id=UUID.randomUUID();byte[] original={1,2,3};store.stage(id,original);
        Problem p=assertThrows(Problem.class,()->store.stage(id,new byte[]{9}));assertEquals(409,p.status);assertArrayEquals(original,Files.readAllBytes(base.resolve("storage/staged").resolve(id.toString())));
    }
    @Test void junctionOrSymbolicDirectoryCannotEscapeConfiguredRoot() throws Exception {
        Path root=base.resolve("storage"),outside=Files.createDirectory(base.resolve("outside"));var store=new ArtifactStore(root.toString());Path link=root.resolve("staged");Files.delete(link);
        if(System.getProperty("os.name").toLowerCase().contains("win")){
            var process=new ProcessBuilder("powershell","-NoProfile","-NonInteractive","-Command","New-Item -ItemType Junction -Path '"+link+"' -Target '"+outside+"' | Out-Null").redirectError(ProcessBuilder.Redirect.DISCARD).redirectOutput(ProcessBuilder.Redirect.DISCARD).start();assertTrue(process.waitFor(10,TimeUnit.SECONDS));assertEquals(0,process.exitValue(),"Actual junction creation must succeed to claim this test");
        }else Files.createSymbolicLink(link,outside);
        try{
            assertEquals(503,assertThrows(Problem.class,()->store.stage(UUID.randomUUID(),new byte[]{1})).status);assertEquals("degraded",store.status().get("status"));try(var entries=Files.list(outside)){assertEquals(0,entries.count());}
        }finally{Files.delete(link);}
    }
    @Test void actualHttpServiceFailureCodesAreFencedAndSeparateFromDecode() throws Exception {
        var h=new ServiceIntegrationTest();try{h.start();
            for(String code:List.of("service_operation_failed","worker_service_rejected")){
                UUID request=h.create();var attempt=h.claim(request);assertEquals(403,h.http("alice","POST",h.path(attempt,"fail")+"&code="+code,null).code());
                assertEquals(200,h.http("worker","POST",h.path(attempt,"fail")+"&code="+code,null).code());var status=h.http("alice","GET","/api/v1/requests/"+request,null);assertEquals(code,status.body().get("error").get("code").asText());assertEquals(code.equals("service_operation_failed"),status.body().get("error").get("retryable").asBoolean());assertEquals(409,h.http("worker","POST",h.path(attempt,"artifacts"),new byte[]{1},"X-Content-SHA256",ArtifactStore.sha(new byte[]{1})).code());
            }
            Files.delete(h.root.resolve("staged"));var health=h.http(null,"GET","/api/healthz",null);assertEquals(200,health.code());assertEquals("degraded",health.body().get("status").asText());assertFalse(Files.exists(h.root.resolve("staged")));assertFalse(new String(health.bytes(),StandardCharsets.UTF_8).contains(h.root.toString()));
            var attempt=h.claim(h.create());UUID artifact=h.stage(attempt,"recovered".getBytes());assertEquals(200,h.complete(attempt,artifact).code());assertEquals("ok",h.http(null,"GET","/api/healthz",null).body().get("status").asText());
        }finally{h.stop();}
    }
}
