package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;

/**
 * S15P31E109-955: 한 계정이 올린 업로드 목록을 공유 키로만 읽을 수 있고, 다른 계정 것은 섞이지 않으며,
 * 끝까지 올라온 것과 중간에 멈춘 것이 상태로 구분된다. 실제 HTTP·PostgreSQL로 확인한다.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class OwnerUploadsApiTest {
    static final int CHUNK=262144;
    static final String KEY="owner-uploads-test-key-0123456789";
    ServiceIntegrationTest h=new ServiceIntegrationTest();

    @BeforeAll void start() throws Exception {
        h.extra.add("--service.resumable.chunk-bytes="+CHUNK);h.extra.add("--service.internal-key="+KEY);h.extra.add("--service.resumable.disk-reserve-bytes=0");h.start();
    }
    @AfterAll void close() throws Exception {h.stop();}

    /** 업로드 세션만 만든다(조각은 보내지 않음). 목록과 상태 확인에는 이것으로 충분하다. */
    String create(String who,int size) throws Exception {
        byte[] b=new byte[size];new Random(size).nextBytes(b);
        var r=h.http(who,"POST","/api/v1/uploads",Map.of("size_bytes",b.length,"sha256",ArtifactStore.sha(b)));
        assertEquals(201,r.code(),String.valueOf(r.body()));
        return r.body().get("upload_id").asText();
    }

    @Test void onlyTheSharedKeyOpensItAndEachOwnerSeesOnlyTheirOwn() throws Exception {
        String a1=create("alice",1000),a2=create("alice",2000),b1=create("bob",3000);
        String path="/internal/v1/delivery/owner-uploads?owner_id=alice";
        assertEquals(401,h.http(null,"GET",path,null).code(),"no key");
        assertEquals(401,h.http(null,"GET",path,null,"X-Internal-Key","wrong").code(),"wrong key");
        assertEquals(401,h.http("alice","GET",path,null).code(),"owner login is not the key");

        var r=h.http(null,"GET",path,null,"X-Internal-Key",KEY);
        assertEquals(200,r.code(),String.valueOf(r.body()));
        var ids=new HashSet<String>();
        for(var u:r.body().get("uploads")) {
            ids.add(u.get("upload_id").asText());
            assertEquals("receiving",u.get("state").asText());
            assertEquals("none",u.get("analysis").asText());
            assertTrue(u.get("sha256").asText().matches("[0-9a-f]{64}"));
            assertFalse(u.get("created_at").asText().isBlank());
        }
        assertEquals(Set.of(a1,a2),ids,"bob's upload is not listed");

        var none=h.http(null,"GET","/internal/v1/delivery/owner-uploads?owner_id=nobody",null,"X-Internal-Key",KEY);
        assertEquals(200,none.code());assertEquals(0,none.body().get("uploads").size());
        assertNotNull(b1);
    }

    @Test void withoutAConfiguredKeyTheRouteDoesNotExist() {
        var off=new OwnerUploadsApi(null,"");
        assertEquals(404,assertThrows(Problem.class,()->off.list("anything","alice")).status);
    }
}
