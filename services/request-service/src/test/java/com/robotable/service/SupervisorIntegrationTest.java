package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import javax.sql.DataSource;
import org.springframework.core.env.*;
import org.springframework.transaction.PlatformTransactionManager;

/** Real subprocess failures against isolated PostgreSQL; no live queue or model calls. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class SupervisorIntegrationTest {
    final MediaIntegrationTest media=new MediaIntegrationTest();
    LocalMediaSupervisor supervisor;
    @BeforeAll void start() throws Exception {media.start();}
    @AfterAll void close() throws Exception {media.close();}
    @AfterEach void cleanup(){if(supervisor!=null)supervisor.stop();media.h.db.update("UPDATE robotable_service.request SET state='cancelled' WHERE state='queued'");}
    LocalMediaSupervisor supervisor(String code) throws Exception {
        var h=media.h;Path dir=Files.createDirectory(h.root.resolve("test-worker-"+UUID.randomUUID()));
        Path script=dir.resolve("service_worker.py"),dependency=dir.resolve("media_worker.py");Files.writeString(script,code);Files.writeString(dependency,"# inert test dependency\n");
        var env=new StandardEnvironment();env.setActiveProfiles("local-fixture");env.getPropertySources().addFirst(new MapPropertySource("test",Map.of("server.address","127.0.0.1","server.port","8000")));
        supervisor=new LocalMediaSupervisor(h.app.getBean(DataSource.class),h.app.getBean(PlatformTransactionManager.class),env,dir.resolve("artifacts").toString(),script.toString(),ArtifactStore.sha(Files.readAllBytes(script)),ArtifactStore.sha(Files.readAllBytes(dependency)),"python","synthetic-test-only");supervisor.ready();return supervisor;
    }
    void finishChild(LocalMediaSupervisor s) throws Exception {for(int i=0;i<100&&Boolean.TRUE.equals(s.status().get("active"));i++)Thread.sleep(20);assertFalse((Boolean)s.status().get("active"));s.tick();}
    @Test void nonzeroBeforeClaimHasBackoffAndThreeStartCircuit() throws Exception {
        UUID id=media.request(media.finalized(),UUID.randomUUID().toString());var s=supervisor("import sys\nsys.exit(17)\n");Instant now=Instant.now();
        for(int i=1;i<=3;i++){
            s.useClock(Clock.fixed(now,ZoneOffset.UTC));s.tick();assertEquals((long)i,s.status().get("launch_count"));finishChild(s);
            assertEquals(i,s.status().get("startup_failure_count"));s.tick();assertEquals((long)i,s.status().get("launch_count"));now=now.plusSeconds(10);
        }
        assertTrue((Boolean)s.status().get("circuit_open"));assertEquals("blocked",s.status().get("health"));
        for(int i=0;i<20;i++){s.useClock(Clock.fixed(now.plusSeconds(i*60),ZoneOffset.UTC));s.tick();}
        assertEquals(3L,s.status().get("launch_count"));assertEquals("queued",media.h.db.queryForObject("SELECT state FROM robotable_service.request WHERE id=?",String.class,id));
        assertEquals(0,media.h.db.queryForObject("SELECT count(*) FROM robotable_service.attempt WHERE request_id=?",Integer.class,id));
        try(var dirs=Files.list(Path.of(safeRoot(s)))){assertEquals(3,dirs.count());}
    }
    String safeRoot(LocalMediaSupervisor s) throws Exception { // Test-only inspect declared temporary private root, never an HTTP field.
        var f=LocalMediaSupervisor.class.getDeclaredField("root");f.setAccessible(true);return f.get(s).toString();
    }
    @Test void expiredQueuedInputTerminalizesWithoutChildAndDoesNotStarveLaterInput() throws Exception {
        var expired=media.finalized();UUID first=media.request(expired,UUID.randomUUID().toString());
        media.h.db.update("UPDATE robotable_service.media_input SET created_at=clock_timestamp()-interval '2 hours',expires_at=clock_timestamp()-interval '1 hour' WHERE id=?",UUID.fromString(expired.get("upload_id").asText()));
        UUID second=media.request(media.finalized(),UUID.randomUUID().toString());var s=supervisor("import sys\nsys.exit(17)\n");s.tick();
        assertEquals("failed",media.h.db.queryForObject("SELECT state FROM robotable_service.request WHERE id=?",String.class,first));
        assertEquals("input_expired",media.h.db.queryForObject("SELECT error_code FROM robotable_service.request WHERE id=?",String.class,first));
        assertFalse(media.h.db.queryForObject("SELECT retryable FROM robotable_service.request WHERE id=?",Boolean.class,first));
        assertEquals(second,s.status().get("last_request_id"));assertEquals(1L,s.status().get("launch_count"));assertFalse((Boolean)s.status().get("circuit_open"));
    }
    @Test void concurrentTicksLaunchOnlyOneChild() throws Exception {
        media.request(media.finalized(),UUID.randomUUID().toString());var s=supervisor("import time\ntime.sleep(2)\n");
        var pool=Executors.newFixedThreadPool(8);try{var jobs=new ArrayList<Future<?>>();for(int i=0;i<16;i++)jobs.add(pool.submit(s::tick));for(var f:jobs)f.get();}finally{pool.shutdownNow();}
        assertEquals(1L,s.status().get("launch_count"));assertTrue((Boolean)s.status().get("active"));
    }
}
