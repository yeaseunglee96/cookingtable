package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.flywaydb.core.Flyway;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Real loopback HTTP + security + disposable PostgreSQL16 + real filesystem. No mock worker or model calls. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ServiceIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate db;
    Path root;
    String url,base;
    final HttpClient client=HttpClient.newHttpClient();
    final JsonMapper json=JsonMapper.builder().build();
    record Reply(int code,JsonNode body,byte[] bytes) {}
    final List<String> extra=new ArrayList<>(); // extra --property=value arguments for a specific test class
    @BeforeAll void start() throws Exception {
        root=Files.createTempDirectory("robotable-task209-");
        pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1")
            .setServerConfig("fsync","on").setServerConfig("synchronous_commit","on").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE task209_isolated");
        url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/task209_isolated";
        db=new JdbcTemplate(new DriverManagerDataSource(url,"postgres",""));
        boot();
    }
    void boot() {
        var args=new ArrayList<>(List.of("--server.port=0","--spring.datasource.url="+url,"--spring.datasource.username=postgres",
            "--spring.datasource.password=","--service.artifact-root="+root,"--spring.main.banner-mode=off"));args.addAll(extra);
        app=new SpringApplicationBuilder(Application.class).profiles("local-fixture").run(args.toArray(String[]::new));
        base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port");
    }
    @AfterAll void stop() throws Exception {if(app!=null)app.close();if(pg!=null)pg.close();}
    Reply http(String who,String method,String path,Object data,String...headers) throws Exception {
        byte[] bytes=data==null?new byte[0]:data instanceof byte[] b?b:json.writeValueAsBytes(data);
        var builder=HttpRequest.newBuilder(URI.create(base+path)).timeout(java.time.Duration.ofSeconds(15));
        if(who!=null)builder.header("Authorization","Basic "+Base64.getEncoder().encodeToString((who+":fixture-"+who).getBytes(StandardCharsets.UTF_8)));
        builder.header("Content-Type",data instanceof byte[]?"application/octet-stream":"application/json");
        for(int i=0;i<headers.length;i+=2)builder.header(headers[i],headers[i+1]);
        var response=client.send(builder.method(method,HttpRequest.BodyPublishers.ofByteArray(bytes)).build(),HttpResponse.BodyHandlers.ofByteArray());
        JsonNode node=null;
        if(response.headers().firstValue("content-type").orElse("").contains("json") && response.body().length>0)node=json.readTree(response.body());
        return new Reply(response.statusCode(),node,response.body());
    }
    UUID create() throws Exception {
        Reply r=http("alice","POST","/api/v1/requests",Map.of("input_ref","fixture:sample-v1"),"Idempotency-Key",UUID.randomUUID().toString());
        assertEquals(201,r.code);return UUID.fromString(r.body.get("request_id").asText());
    }
    JsonNode claim(UUID id) throws Exception {var r=http("worker","POST","/internal/v1/requests/"+id+"/claim",null);assertEquals(200,r.code);return r.body;}
    String path(JsonNode a,String operation) {return "/internal/v1/attempts/"+a.get("attempt_id").asText()+"/"+operation+"?lease_epoch="+a.get("lease_epoch").asLong();}
    UUID stage(JsonNode a,byte[] b) throws Exception {
        var r=http("worker","POST",path(a,"artifacts"),b,"X-Content-SHA256",ArtifactStore.sha(b));assertEquals(200,r.code);return UUID.fromString(r.body.get("artifact_id").asText());
    }
    Reply complete(JsonNode a,UUID artifact) throws Exception {return http("worker","POST",path(a,"complete"),Map.of("artifact_id",artifact));}
    @Test void createIsIdempotentUnderConcurrencyAndChangedPayloadConflicts() throws Exception {
        String key=UUID.randomUUID().toString();var pool=Executors.newFixedThreadPool(6);
        try {
            var futures=new ArrayList<Future<Reply>>();
            for(int i=0;i<6;i++)futures.add(pool.submit(()->http("alice","POST","/api/v1/requests",Map.of("input_ref","fixture:sample-v1"),"Idempotency-Key",key)));
            Set<String> ids=new HashSet<>();for(var f:futures){var response=f.get();assertEquals(201,response.code);ids.add(response.body.get("request_id").asText());}
            assertEquals(1,ids.size());assertEquals(1,db.queryForObject("SELECT count(*) FROM robotable_service.request WHERE owner_id='alice' AND idempotency_key=?",Integer.class,key));
            assertEquals(409,http("alice","POST","/api/v1/requests",Map.of("input_ref","fixture:sample-v2"),"Idempotency-Key",key).code);
            assertEquals(201,http("bob","POST","/api/v1/requests",Map.of("input_ref","fixture:sample-v2"),"Idempotency-Key",key).code);
        } finally {pool.shutdownNow();}
    }
    @Test void databaseValidationUsesSynchronousDurabilitySettings() {
        assertEquals("on",db.queryForObject("SHOW fsync",String.class));
        assertEquals("on",db.queryForObject("SHOW synchronous_commit",String.class));
    }
    @Test void corsAllowsOnlyExactLocalCustomerOriginAndNeverInternalWorkerApi() throws Exception {
        String origin="http://127.0.0.1:19008";
        var allowed=client.send(HttpRequest.newBuilder(URI.create(base+"/api/v1/requests"))
            .method("OPTIONS",HttpRequest.BodyPublishers.noBody()).header("Origin",origin)
            .header("Access-Control-Request-Method","POST")
            .header("Access-Control-Request-Headers","authorization,content-type,idempotency-key").build(),HttpResponse.BodyHandlers.ofString());
        assertEquals(200,allowed.statusCode());assertEquals(origin,allowed.headers().firstValue("Access-Control-Allow-Origin").orElse(""));
        assertTrue(allowed.headers().firstValue("Access-Control-Allow-Credentials").isEmpty());
        for(String denied:List.of("http://localhost:19008","http://127.0.0.1:19009","https://attacker.example")) {
            var response=client.send(HttpRequest.newBuilder(URI.create(base+"/api/v1/requests")).method("OPTIONS",HttpRequest.BodyPublishers.noBody())
                .header("Origin",denied).header("Access-Control-Request-Method","POST").build(),HttpResponse.BodyHandlers.ofString());
            assertEquals(403,response.statusCode());assertTrue(response.headers().firstValue("Access-Control-Allow-Origin").isEmpty());
        }
        var worker=client.send(HttpRequest.newBuilder(URI.create(base+"/internal/v1/requests/"+UUID.randomUUID()+"/claim"))
            .method("OPTIONS",HttpRequest.BodyPublishers.noBody()).header("Origin",origin).header("Access-Control-Request-Method","POST").build(),HttpResponse.BodyHandlers.ofString());
        assertEquals(403,worker.statusCode());
    }
    @Test void ownershipAndRolesProtectAllCustomerAndWorkerOperations() throws Exception {
        UUID id=create();
        assertEquals(401,http(null,"GET","/api/v1/requests/"+id,null).code);
        for(String path:List.of("/api/v1/requests/"+id,"/api/v1/requests/"+id+"/result"))assertEquals(404,http("bob","GET",path,null).code);
        for(String operation:List.of("cancel","retry"))assertEquals(404,http("bob","POST","/api/v1/requests/"+id+"/"+operation,null,"Idempotency-Key","k").code);
        assertEquals(403,http("alice","POST","/internal/v1/requests/"+id+"/claim",null).code);
        assertEquals(403,http("worker","GET","/api/v1/requests/"+id,null).code);
        assertEquals(403,http("alice","GET","/ops/v1/reconciliation",null).code);
    }
    @Test void publishedResultIsSafeOwnerProjectionAndDuplicateCompleteDoesNotAdvanceRevision() throws Exception {
        UUID id=create();JsonNode a=claim(id);byte[] bytes="synthetic fixture; no model output".getBytes(StandardCharsets.UTF_8);UUID artifact=stage(a,bytes);
        assertEquals(409,http("alice","GET","/api/v1/requests/"+id+"/result",null).code);
        Reply completed=complete(a,artifact);assertEquals(200,completed.code);
        assertEquals(completed.body.get("revision"),complete(a,artifact).body.get("revision"));
        var status=http("alice","GET","/api/v1/requests/"+id,null).body;
        assertEquals("succeeded",status.get("state").asText());assertTrue(status.get("progress").isNull());assertTrue(status.get("stale").isNull());
        for(String hidden:List.of("run_id","attempt_id","lease_epoch","worker_id","input_ref","owner_id","sha256","raw_receipt"))assertFalse(status.has(hidden),hidden);
        assertFalse(status.toString().contains(root.toString()));
        String access=status.get("result").get("items").get(0).get("access_url").asText();
        assertArrayEquals(bytes,http("alice","GET",access,null).bytes);assertEquals(404,http("bob","GET",access,null).code);
        assertEquals(409,http("alice","POST","/api/v1/requests/"+id+"/cancel",null,"Idempotency-Key","after").code);
        Files.write(root.resolve("published").resolve(artifact.toString()),"tampered".getBytes(StandardCharsets.UTF_8));
        assertEquals(409,http("alice","GET",access,null).code);
        assertTrue(http("ops","GET","/ops/v1/reconciliation",null).body.get("invalid_or_missing").toString().contains(artifact.toString()));
    }
    @Test void staleLeaseCannotHeartbeatStageOrCompleteAndReclaimAllocatesNewAttempt() throws Exception {
        UUID id=create();JsonNode old=claim(id);UUID artifact=stage(old,new byte[]{1,2});
        db.update("UPDATE robotable_service.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=?",UUID.fromString(old.get("attempt_id").asText()));
        assertEquals(409,http("worker","POST",path(old,"heartbeat"),null).code);
        assertEquals(409,complete(old,artifact).code);
        JsonNode current=claim(id);assertNotEquals(old.get("attempt_id"),current.get("attempt_id"));
        assertEquals(old.get("lease_epoch").asLong()+1,current.get("lease_epoch").asLong());
        assertEquals(409,http("worker","POST",path(old,"artifacts"),new byte[]{1},"X-Content-SHA256",ArtifactStore.sha(new byte[]{1})).code);
        assertEquals(409,http("worker","POST",path(old,"fail"),null).code);
    }
    @Test void cancelAndCompletionRaceHasOneTerminalWinner() throws Exception {
        for(int trial=0;trial<4;trial++) {
            UUID id=create();JsonNode a=claim(id);UUID artifact=stage(a,new byte[]{5});
            var pool=Executors.newFixedThreadPool(2);var start=new CountDownLatch(1);
            try {
                var completed=pool.submit(()->{start.await();return complete(a,artifact);});
                var cancelled=pool.submit(()->{start.await();return http("alice","POST","/api/v1/requests/"+id+"/cancel",null,"Idempotency-Key","cancel");});
                start.countDown();int c=completed.get().code,k=cancelled.get().code;
                assertTrue((c==200&&k==409)||(c==409&&k==200),"completion="+c+" cancel="+k);
                String state=http("alice","GET","/api/v1/requests/"+id,null).body.get("state").asText();
                assertTrue(Set.of("succeeded","cancelled").contains(state));
            } finally {pool.shutdownNow();}
        }
    }
    @Test void failureRetryIsIdempotentAndOldAttemptRemainsFenced() throws Exception {
        UUID id=create();JsonNode a=claim(id);assertEquals(200,http("worker","POST",path(a,"fail"),null).code);
        var retried=http("alice","POST","/api/v1/requests/"+id+"/retry",null,"Idempotency-Key","retry");assertEquals(200,retried.code);
        var replay=http("alice","POST","/api/v1/requests/"+id+"/retry",null,"Idempotency-Key","retry");assertEquals(retried.body.get("revision"),replay.body.get("revision"));
        JsonNode b=claim(id);assertNotEquals(a.get("attempt_id"),b.get("attempt_id"));assertEquals(409,http("worker","POST",path(a,"heartbeat"),null).code);
    }
    @Test void hashMismatchOversizeAndInvalidInputNeverPublish() throws Exception {
        UUID id=create();JsonNode a=claim(id);
        assertEquals(400,http("worker","POST",path(a,"artifacts"),new byte[]{1},"X-Content-SHA256","0".repeat(64)).code);
        byte[] large=new byte[1048577];assertEquals(413,http("worker","POST",path(a,"artifacts"),large,"X-Content-SHA256",ArtifactStore.sha(large)).code);
        assertEquals(400,http("alice","POST","/api/v1/requests",Map.of("input_ref","https://external.invalid/video"),"Idempotency-Key","external").code);
        assertEquals(400,http("alice","POST","/api/v1/requests",Map.of("input_ref","fixture:sample-v1","owner_id","bob"),"Idempotency-Key","extra").code);
        assertEquals(400,http("alice","GET","/api/v1/requests/not-a-uuid",null).code);
    }
    @Test void movedArtifactBeforeDbCommitIsReconciledAndCanBeReplayed() throws Exception {
        UUID id=create();JsonNode a=claim(id);UUID artifact=stage(a,new byte[]{7});
        // Simulate filesystem success + SQL rollback/crash, preserving existing staged DB metadata.
        Files.move(root.resolve("staged").resolve(artifact.toString()),root.resolve("published").resolve(artifact.toString()),StandardCopyOption.ATOMIC_MOVE);
        var diagnostics=http("ops","GET","/ops/v1/reconciliation",null).body;
        assertTrue(diagnostics.get("published_pending_db").toString().contains(artifact.toString()));
        assertEquals(409,http("alice","GET","/api/v1/requests/"+id+"/result",null).code);
        assertEquals(200,complete(a,artifact).code);
    }
    @Test void missingFileNeverBecomesSuccess() throws Exception {
        UUID id=create();JsonNode a=claim(id);UUID artifact=stage(a,new byte[]{8});
        Files.delete(root.resolve("staged").resolve(artifact.toString()));
        assertEquals(409,complete(a,artifact).code);
        assertEquals("publishing",http("alice","GET","/api/v1/requests/"+id,null).body.get("state").asText());
    }
    @Test void filesystemOrphansAreReportedWithoutDeletingOrPromoting() throws Exception {
        UUID staged=UUID.randomUUID(),published=UUID.randomUUID();
        Files.write(root.resolve("staged").resolve(staged.toString()),new byte[]{1});
        Files.write(root.resolve("published").resolve(published.toString()),new byte[]{2});
        var report=http("ops","GET","/ops/v1/reconciliation",null).body;
        assertTrue(report.get("untracked_staged").toString().contains(staged.toString()));
        assertTrue(report.get("untracked_published").toString().contains(published.toString()));
        assertTrue(Files.exists(root.resolve("staged").resolve(staged.toString())));
        assertEquals(0,db.queryForObject("SELECT count(*) FROM robotable_service.artifact WHERE id IN (?,?)",Integer.class,staged,published));
    }
    @Test void restartPreservesRequestsRevisionsAndPublishedBytes() throws Exception {
        UUID id=create();JsonNode a=claim(id);UUID artifact=stage(a,new byte[]{9,10});assertEquals(200,complete(a,artifact).code);
        var before=http("alice","GET","/api/v1/requests/"+id,null).body;
        app.close();boot();
        var after=http("alice","GET","/api/v1/requests/"+id,null).body;
        assertEquals(before.get("revision"),after.get("revision"));assertEquals(before.get("result"),after.get("result"));
        assertArrayEquals(new byte[]{9,10},http("alice","GET",after.get("result").get("items").get(0).get("access_url").asText(),null).bytes);
    }
    @Test void migrationsValidateRepeatAndFailedMigrationRollsBackWithoutTouchingResearchNamespace() throws Exception {
        var f=app.getBean(Flyway.class);assertEquals(0,f.migrate().migrationsExecuted);assertTrue(f.validateWithResult().validationSuccessful);
        assertFalse(db.queryForObject("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='recipe_pilot')",Boolean.class));
        // Failure isolated to another newly-created database; never clean/drop an existing database.
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE task209_migration_failure");
        var ds=new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/task209_migration_failure","postgres","");
        Path broken=Files.createDirectory(root.resolve("broken-migration"));
        Files.writeString(broken.resolve("V1__fail.sql"),"CREATE SCHEMA isolated_failure; CREATE TABLE isolated_failure.before_failure(id int); SELECT 1/0;");
        var bad=Flyway.configure().dataSource(ds).locations("filesystem:"+broken).cleanDisabled(true).load();
        assertThrows(Exception.class,bad::migrate);
        assertFalse(new JdbcTemplate(ds).queryForObject("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='isolated_failure')",Boolean.class));
        Files.writeString(broken.resolve("V1__fail.sql"),"CREATE SCHEMA isolated_failure; CREATE TABLE isolated_failure.recovered(id int);");
        assertEquals(1,bad.migrate().migrationsExecuted);
    }
    @Test void quiescedLogicalSnapshotRestoresIntoNewDatabaseWithMatchingArtifacts() throws Exception {
        UUID id=create();JsonNode a=claim(id);byte[] payload={12,13,14};UUID artifact=stage(a,payload);assertEquals(200,complete(a,artifact).code);
        // No concurrent mutators in this JUnit test. Production backup coordination is not implemented.
        Path backup=Files.createDirectory(root.resolve("logical-backup"));
        List<String> tables=List.of("request","attempt","artifact","operation");
        try(var connection=new DriverManagerDataSource(url,"postgres","").getConnection()) {
            connection.setAutoCommit(false);connection.setTransactionIsolation(java.sql.Connection.TRANSACTION_REPEATABLE_READ);
            var copy=connection.unwrap(org.postgresql.PGConnection.class).getCopyAPI();
            for(String table:tables)try(var writer=Files.newBufferedWriter(backup.resolve(table+".csv"),StandardCharsets.UTF_8)) {
                copy.copyOut("COPY robotable_service."+table+" TO STDOUT WITH (FORMAT CSV, HEADER TRUE)",writer);
            }
            connection.commit();
        }
        Path restoredFiles=Files.createDirectory(backup.resolve("published"));
        try(var entries=Files.list(root.resolve("published"))) {
            for(Path file:entries.toList())Files.copy(file,restoredFiles.resolve(file.getFileName()));
        }
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE task209_restored");
        var restored=new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/task209_restored","postgres","");
        var migrations=Flyway.configure().dataSource(restored).locations("classpath:db/migration").cleanDisabled(true).load();migrations.migrate();
        try(var connection=restored.getConnection()) {
            connection.setAutoCommit(false);
            var copy=connection.unwrap(org.postgresql.PGConnection.class).getCopyAPI();
            for(String table:tables)try(var reader=Files.newBufferedReader(backup.resolve(table+".csv"),StandardCharsets.UTF_8)) {
                copy.copyIn("COPY robotable_service."+table+" FROM STDIN WITH (FORMAT CSV, HEADER TRUE)",reader);
            }
            connection.commit();
        }
        var restoredDb=new JdbcTemplate(restored);
        for(String table:tables)assertEquals(db.queryForObject("SELECT count(*) FROM robotable_service."+table,Long.class),restoredDb.queryForObject("SELECT count(*) FROM robotable_service."+table,Long.class));
        assertEquals("succeeded",restoredDb.queryForObject("SELECT state FROM robotable_service.request WHERE id=?",String.class,id));
        String hash=restoredDb.queryForObject("SELECT sha256 FROM robotable_service.artifact WHERE id=?",String.class,artifact);
        assertEquals(hash,ArtifactStore.sha(Files.readAllBytes(restoredFiles.resolve(artifact.toString()))));
        assertArrayEquals(payload,Files.readAllBytes(restoredFiles.resolve(artifact.toString())));
        assertTrue(migrations.validateWithResult().validationSuccessful);
    }
}
