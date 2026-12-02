package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;

/**
 * S15P31E109-562: the per-person (10GiB) and overall (200GiB) bounds count every declared upload, and a purged one frees its
 * share again. Small bounds are set here so no real bytes are needed; the declared size is what counts.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class DeliveryQuotaIntegrationTest {
    static final String KEY="quota-test-key-0123456789";
    static final long SIZE=1_000_000L;
    ServiceIntegrationTest h=new ServiceIntegrationTest();

    @BeforeAll void start() throws Exception {
        h.extra.add("--service.internal-key="+KEY);h.extra.add("--service.resumable.disk-reserve-bytes=0");
        h.extra.add("--service.resumable.owner-retained-bytes="+(2*SIZE+10));h.extra.add("--service.resumable.global-retained-bytes="+(3*SIZE+10));
        h.start();
    }
    @AfterAll void close() throws Exception {h.stop();}

    ServiceIntegrationTest.Reply declare(String who) throws Exception {return h.http(who,"POST","/api/v1/uploads",Map.of("size_bytes",SIZE,"sha256","a".repeat(64)));}
    void purge(String id) throws Exception {assertEquals(200,h.http(null,"DELETE","/internal/v1/delivery/uploads/"+id,null,"X-Internal-Key",KEY).code());}

    @Test void aPurgedUploadFreesItsShareOfThePersonalAndTheOverallBound() throws Exception {
        var a1=declare("alice");assertEquals(201,a1.code());var a2=declare("alice");assertEquals(201,a2.code());
        var refused=declare("alice");assertEquals(413,refused.code());assertEquals("media_retained_quota",refused.body().get("error").get("code").asText());
        purge(a1.body().get("upload_id").asText());
        assertEquals(201,declare("alice").code(),"one slot is free again");
        assertEquals(413,declare("alice").code(),"and only one");
        // overall bound: alice holds two (2*SIZE) of the three (3*SIZE+10); bob takes the third, then the next one is refused
        assertEquals(201,declare("bob").code());
        var full=declare("bob");assertEquals(413,full.code());
        purge(a2.body().get("upload_id").asText());
        assertEquals(201,declare("bob").code(),"alice's purged upload freed room in the overall bound");
    }
}
