package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ParticipationApiTest {
 @Test void contactKeyStopsAtSeoulMidnight() throws Exception {
  var file=java.nio.file.Files.createTempFile("participation-expiry-",".key");
  byte[] secret=new byte[32];new java.security.SecureRandom().nextBytes(secret);java.nio.file.Files.writeString(file,Base64.getEncoder().encodeToString(secret));
  try {
   var before=new ParticipationContactCrypto(file.toString(),java.time.Clock.fixed(java.time.Instant.parse("2026-11-30T14:59:00Z"),java.time.ZoneId.of("Asia/Seoul")));
   var sealed=before.seal("fixture-campaign","합성 이름","010-1234-5678","test@example.com");
   assertEquals("test@example.com",before.open("fixture-campaign",sealed.nonce(),sealed.ciphertext()).email());
   var after=new ParticipationContactCrypto(file.toString(),java.time.Clock.fixed(java.time.Instant.parse("2026-11-30T15:00:00Z"),java.time.ZoneId.of("Asia/Seoul")));
   assertTrue(after.expired());assertNull(after.open("fixture-campaign",sealed.nonce(),sealed.ciphertext()));
   after.eraseKey();assertFalse(java.nio.file.Files.exists(file));
  } finally { java.nio.file.Files.deleteIfExists(file); }
 }
 @Test void configuredDocumentsRequireExplicitChoicesAndAccountIsolation() throws Exception {
  UUID upload=UUID.randomUUID();byte[] videoBytes="synthetic finalized video".getBytes(StandardCharsets.UTF_8);
  String videoHash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(videoBytes));
  var videoOwner=new AtomicReference<>("fixture-a");var videoState=new AtomicReference<>("finalized");
  var videoSize=new AtomicLong(videoBytes.length);var videoSha=new AtomicReference<>(videoHash);
  var videoServer=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  videoServer.createContext("/internal/v1/delivery/uploads/",exchange->{
   try(exchange) {
    String path=exchange.getRequestURI().getPath();
    if(!path.endsWith("/"+upload) && !path.endsWith("/"+upload+"/content")) { exchange.sendResponseHeaders(404,-1);return; }
    byte[] body=path.endsWith("/content") ? videoBytes : ("{\"owner_id\":\""+videoOwner.get()+"\",\"state\":\""+videoState.get()+"\",\"size_bytes\":"+videoSize.get()+",\"sha256\":\""+videoSha.get()+"\"}").getBytes(StandardCharsets.UTF_8);
    exchange.sendResponseHeaders(200,body.length);exchange.getResponseBody().write(body);
   }
  });videoServer.start();
  try {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE participation_fixture");
   var keyFile=java.nio.file.Files.createTempFile("participation-fixture-",".key");byte[] secret=new byte[32];new java.security.SecureRandom().nextBytes(secret);java.nio.file.Files.writeString(keyFile,Base64.getEncoder().encodeToString(secret));
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/participation_fixture","--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=dev-header","--app.dev-admin-owners=fixture-admin","--app.participation.contact-key-file="+keyFile,"--app.request-service-url=http://127.0.0.1:"+videoServer.getAddress().getPort(),"--app.request-service-key=fixture-key","--app.participation.media-initial-delay-ms=3600000")) {
    var sql=app.getBean(JdbcTemplate.class); var api=org.springframework.test.util.AopTestUtils.<ParticipationApi>getTargetObject(app.getBean(ParticipationApi.class));
    String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1"; var client=HttpClient.newHttpClient(); var json=JsonMapper.builder().build();
    java.util.function.BiFunction<String,Map<String,Object>,HttpResponse<String>> post=(owner,body)->{try{return client.send(HttpRequest.newBuilder(URI.create(base+"/participation/me")).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.Function<String,HttpResponse<String>> get=owner->{try{return client.send(HttpRequest.newBuilder(URI.create(base+"/participation/me")).header("X-Owner-Id",owner).GET().build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.BiFunction<String,Map<String,Object>,HttpResponse<String>> patchContact=(owner,body)->{try{return client.send(HttpRequest.newBuilder(URI.create(base+"/participation/me/contact")).header("X-Owner-Id",owner).header("Content-Type","application/json").method("PATCH",HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    for(String owner:List.of("fixture-a","fixture-b")) sql.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",UUID.randomUUID(),owner,owner);
    var items=List.of("합성 항목 1","합성 항목 2","합성 항목 3");
    var input=new HashMap<String,Object>(); input.put("client_event_id",UUID.randomUUID().toString()); input.put("campaign_id","fixture-campaign"); input.put("document_version","fixture-v1"); input.put("document_sha256",ParticipationApi.sha256(items)); input.put("checked",List.of(true,true,true)); input.put("name","테스트 이름"); input.put("phone","010-1234-5678"); input.put("email","test@example.com"); input.put("planned_video_count",2);
    assertEquals(503,post.apply("fixture-a",input).statusCode()); api.enabled=true;api.campaign="fixture-campaign";
    assertEquals(503,post.apply("fixture-a",input).statusCode());
    sql.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)items.toArray(String[]::new));
    sql.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis) VALUES ('fixture-campaign','fixture-v1',1,100,clock_timestamp()-interval '1 day',clock_timestamp()+interval '1 day','recruitment_only')");
    var pending=json.readTree(get.apply("fixture-unregistered").body());assertTrue(pending.path("profile_pending").asBoolean());assertTrue(pending.path("account_id").isNull());assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE owner_id='fixture-unregistered'",Integer.class));
    var incomplete=new HashMap<>(input); incomplete.put("checked",List.of(true,false,true)); assertEquals(400,post.apply("fixture-a",incomplete).statusCode());
    var stale=new HashMap<>(input); stale.put("document_sha256","0".repeat(64)); assertEquals(400,post.apply("fixture-a",stale).statusCode());
    var created=post.apply("fixture-a",input); assertEquals(201,created.statusCode()); assertTrue(created.headers().firstValue("cache-control").orElse("").contains("no-store")); var retry=post.apply("fixture-a",input); assertEquals(200,retry.statusCode()); assertTrue(retry.headers().firstValue("cache-control").orElse("").contains("no-store"));
    var contact=Map.<String,Object>of("name","수정한 이름","phone","010-9999-8888","email","new@example.com");
    assertEquals(404,patchContact.apply("fixture-b",contact).statusCode());
    assertEquals(400,patchContact.apply("fixture-a",Map.of("name","수정한 이름","phone","invalid","email","private@example.com")).statusCode());
    var contactUpdate=patchContact.apply("fixture-a",contact);assertEquals(200,contactUpdate.statusCode());assertTrue(contactUpdate.headers().firstValue("cache-control").orElse("").contains("no-store"));
    assertEquals("new@example.com",json.readTree(contactUpdate.body()).path("email").asString());
    assertEquals("수정한 이름",json.readTree(get.apply("fixture-a").body()).path("registration").path("name").asString());
    assertEquals("new@example.com",json.readTree(get.apply("fixture-a").body()).path("registration").path("email").asString());
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration",Integer.class));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_pledge",Integer.class));
    assertEquals(2,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertFalse(new String(sql.queryForObject("SELECT ciphertext FROM app_service.participation_contact LIMIT 1",byte[].class)).contains("new@example.com"));
    var changedContact=new HashMap<>(input);changedContact.put("phone","010-9999-8888");assertEquals(409,post.apply("fixture-a",changedContact).statusCode());
    assertEquals(2,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertFalse(new String(sql.queryForObject("SELECT ciphertext FROM app_service.participation_contact LIMIT 1",byte[].class)).contains("test@example.com"));
    var forbidden=client.send(HttpRequest.newBuilder(URI.create(base+"/admin/participation")).header("X-Owner-Id","fixture-a").GET().build(),HttpResponse.BodyHandlers.ofString());assertEquals(403,forbidden.statusCode());
    var admin=client.send(HttpRequest.newBuilder(URI.create(base+"/admin/participation")).header("X-Owner-Id","fixture-admin").GET().build(),HttpResponse.BodyHandlers.ofString());assertEquals(200,admin.statusCode());assertEquals("new@example.com",json.readTree(admin.body()).path("registrations").get(0).path("email").asString());
    assertEquals(201,post.apply("fixture-unregistered",new HashMap<>(input) {{ put("client_event_id",UUID.randomUUID().toString()); }}).statusCode());
    assertEquals("test@example.com",json.readTree(get.apply("fixture-unregistered").body()).path("registration").path("email").asString());
    UUID unregisteredId=sql.queryForObject("SELECT r.id FROM app_service.participation_registration r JOIN app_service.app_user u ON u.id=r.user_id WHERE u.owner_id='fixture-unregistered'",UUID.class);
    sql.update("DELETE FROM app_service.participation_contact WHERE registration_id=?",unregisteredId);
    assertEquals(410,patchContact.apply("fixture-unregistered",contact).statusCode());
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_contact WHERE registration_id=?",Integer.class,unregisteredId));
    var other=json.readTree(get.apply("fixture-b").body()); assertEquals(0,other.path("pledges").size()); var mine=get.apply("fixture-a"); assertTrue(mine.headers().firstValue("cache-control").orElse("").contains("no-store")); var mineJson=json.readTree(mine.body()); assertEquals(1,mineJson.path("pledges").size()); assertNotEquals(mineJson.path("account_id").asString(),other.path("account_id").asString());
    var newId=new HashMap<>(input); newId.put("client_event_id",UUID.randomUUID().toString()); assertEquals(409,post.apply("fixture-a",newId).statusCode());
    assertEquals(2,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration",Integer.class));
    assertEquals(2,sql.queryForObject("SELECT count(*) FROM app_service.participation_pledge WHERE cardinality(items)=3",Integer.class));
    assertEquals(2,sql.queryForObject("SELECT count(*) FROM app_service.participation_pledge WHERE checked=ARRAY[true,true,true]",Integer.class));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.usage_consent_event",Integer.class));
    sql.update("UPDATE app_service.participation_document SET items=?::text[] WHERE campaign_id='fixture-campaign'",(Object)new String[]{"변경된 합성 항목","합성 항목 2","합성 항목 3"});
    var changed=new HashMap<>(input); changed.put("document_sha256",ParticipationApi.sha256(List.of("변경된 합성 항목","합성 항목 2","합성 항목 3")));
    assertEquals(409,post.apply("fixture-a",changed).statusCode());
    assertEquals("합성 항목 1",json.readTree(get.apply("fixture-a").body()).path("pledges").get(0).path("items").get(0).asString());
    UUID record=UUID.randomUUID();UUID ownerId=sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='fixture-a'",UUID.class);
    sql.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,'합성 요리',current_date,30)",record,ownerId,"new-video");
    var linkRequest=HttpRequest.newBuilder(URI.create(base+"/participation/me/records")).header("X-Owner-Id","fixture-a").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"record_id\":\""+record+"\"}")).build();
    assertEquals(201,client.send(linkRequest,HttpResponse.BodyHandlers.ofString()).statusCode());
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=?",Integer.class,record));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,record));
    sql.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id) VALUES (?,?,?,?,'evaluation','fixture-campaign')",upload,record,videoBytes.length,videoHash);
    videoState.set("receiving");assertEquals(200,client.send(linkRequest,HttpResponse.BodyHandlers.ofString()).statusCode());videoState.set("finalized");
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_record WHERE record_id=?",Integer.class,record));
    assertEquals(200,patchContact.apply("fixture-a",Map.of("name","다시 수정한 이름","phone","010-7777-6666","email","again@example.com")).statusCode());
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_record WHERE record_id=?",Integer.class,record));
    assertEquals(4,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertNull(sql.queryForObject("SELECT finalized_at FROM app_service.record_video WHERE upload_id=?",java.sql.Timestamp.class,upload));
    var link=client.send(linkRequest,HttpResponse.BodyHandlers.ofString());assertEquals(200,link.statusCode());
    assertNull(sql.queryForObject("SELECT finalized_at FROM app_service.record_video WHERE upload_id=?",java.sql.Timestamp.class,upload));
    sql.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count) VALUES (?,1,'fixture','[{\"label\":\"수정후 단계\",\"start_s\":0,\"end_s\":1}]'::jsonb,1)",record);
    sql.update("INSERT INTO app_service.result_rating(id,user_id,record_id,client_rating_id,score,scale,rated_at,rated_revision,draft_steps,edits,train_consent_at_rating) VALUES (?,?,?,'fixture-rating-1',5,5,clock_timestamp(),1,'[{\"label\":\"수정전 단계\",\"start_s\":0,\"end_s\":1}]'::jsonb,'[{\"op\":\"rename\"}]'::jsonb,true)",UUID.randomUUID(),ownerId,record);
    UUID read=UUID.randomUUID();
    sql.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,'requested-fixture','actual-fixture','medium','fixture-v1',?,3,1,3,'ok',clock_timestamp())",read,ownerId,"new-video","0".repeat(64));
    sql.update("INSERT INTO app_service.step_read_log(read_id,seconds,recipe,ko,ingredients,ingredients_source) VALUES (?,'[{\"t\":0,\"verb\":\"slice\"}]'::jsonb,'[{\"step\":\"slice\"}]'::jsonb,'[\"썰기\"]'::jsonb,'[\"채소\"]'::jsonb,'fixture')",read);
    sql.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,'[{\"label\":\"초안\"}]'::jsonb,?,'fixture-v1','new-video')",read,"0".repeat(64));
    UUID review=UUID.randomUUID();UUID reviewRevision=UUID.randomUUID();
    sql.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source) VALUES (?,?,NULL,'review-fixture-1',?,'unknown')",review,ownerId,read);
    sql.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps,changes) VALUES (?,?,'revision-fixture','[{\"label\":\"수정후\"}]'::jsonb,'[{\"op\":\"rename\"}]'::jsonb)",reviewRevision,review);
    sql.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'review-event-1','dissatisfied','{}'::jsonb)",UUID.randomUUID(),review);
    var adminAfter=client.send(HttpRequest.newBuilder(URI.create(base+"/admin/participation")).header("X-Owner-Id","fixture-admin").GET().build(),HttpResponse.BodyHandlers.ofString());assertEquals(200,adminAfter.statusCode());
    var adminJson=json.readTree(adminAfter.body());assertTrue(adminJson.path("ratings").get(0).path("draft_steps").isArray());assertTrue(adminJson.path("ratings").get(0).path("edits").isArray());assertTrue(adminJson.path("ratings").get(0).path("final_steps").isArray());
    assertEquals(1,adminJson.path("reviews").size());
    assertTrue(adminJson.path("reviews").get(0).path("event_payload").isObject());
    assertTrue(adminJson.path("reviews").get(0).path("corrected_steps").isNull());
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='step_revision'",Integer.class,record));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='result_rating' AND payload->'draft_steps'->0->>'label'='수정전 단계'",Integer.class,record));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='step_read_log' AND payload->'seconds'->0->>'verb'='slice' AND payload->>'ingredients_source'='fixture'",Integer.class,record));
    UUID registrationId=sql.queryForObject("SELECT id FROM app_service.participation_registration WHERE user_id=? AND campaign_id='fixture-campaign'",UUID.class,ownerId);
    UUID ratingId=sql.queryForObject("SELECT id FROM app_service.result_rating WHERE record_id=?",UUID.class,record);
    var select=client.send(HttpRequest.newBuilder(URI.create(base+"/admin/participation/selections/"+registrationId)).header("X-Owner-Id","fixture-admin").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"evidence_type\":\"rating\",\"evidence_id\":\""+ratingId+"\",\"reason\":\"합성 평가의 수정 전후를 확인했습니다\"}")).build(),HttpResponse.BodyHandlers.ofString());
    assertEquals(201,select.statusCode());
    var revisionPayload=sql.queryForObject("SELECT app_service.participation_payload('review_revision','{\"client_revision_id\":\"revision-fixture\",\"parent_revision_id\":\"00000000-0000-0000-0000-000000000001\",\"changes\":[{\"op\":\"rename\"}],\"steps\":[{\"label\":\"썰기\"}]}'::jsonb)::text",String.class);
    assertTrue(revisionPayload.contains("parent_revision_id"));assertTrue(revisionPayload.contains("revision-fixture"));assertTrue(revisionPayload.contains("rename"));
    var removed=client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","fixture-a").DELETE().build(),HttpResponse.BodyHandlers.ofString());assertEquals(204,removed.statusCode());
    // S15P31E109-774: fixture-a's 2 planned videos went back to the counter with its registration; fixture-unregistered's 2 stay
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration WHERE id=?",Integer.class,registrationId));
    assertEquals(2,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_selection_event WHERE registration_id=? AND action='selected' AND evidence_id=?",Integer.class,registrationId,ratingId));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='step_revision'",Integer.class,record));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='result_rating' AND payload->'draft_steps'->0->>'label'='수정전 단계'",Integer.class,record));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE record_id=? AND source_table='step_read_log' AND payload->'seconds'->0->>'verb'='slice'",Integer.class,record));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE jsonb_exists(payload,'user_id') OR jsonb_exists(payload,'email') OR jsonb_exists(payload,'phone') OR jsonb_exists(payload,'name')",Integer.class));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_contact WHERE registration_id IN (SELECT participation_id FROM app_service.participation_research_event WHERE record_id=?)",Integer.class,record));
    for(int i=0;i<28;i++) { var booking=new HashMap<>(changed);booking.put("client_event_id",UUID.randomUUID().toString());booking.put("planned_video_count",3);assertEquals(201,post.apply("quota-"+i,booking).statusCode()); }
    var refill=new HashMap<>(changed);refill.put("client_event_id",UUID.randomUUID().toString());refill.put("planned_video_count",2);assertEquals(201,post.apply("quota-refill",refill).statusCode());   // the 2 given back above (774): 88 before the race
    var last=new HashMap<>(changed);last.put("client_event_id",UUID.randomUUID().toString());last.put("planned_video_count",2);
    var competing=new HashMap<>(changed);competing.put("client_event_id",UUID.randomUUID().toString());competing.put("planned_video_count",2);
    var pool=java.util.concurrent.Executors.newFixedThreadPool(2);try {
     var gate=new java.util.concurrent.CountDownLatch(1);
     var a=pool.submit(()->{gate.await();return post.apply("quota-last",last).statusCode();});
     var b=pool.submit(()->{gate.await();return post.apply("quota-competing",competing).statusCode();});
     gate.countDown();assertEquals(Set.of(201,409),Set.of(a.get(),b.get()));
    } finally { pool.shutdownNow(); }
    var overflow=new HashMap<>(changed);overflow.put("client_event_id",UUID.randomUUID().toString());overflow.put("planned_video_count",1);
    assertEquals(409,post.apply("quota-overflow",overflow).statusCode());
    assertEquals(90,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration WHERE campaign_id='fixture-campaign' AND user_id=(SELECT id FROM app_service.app_user WHERE owner_id='quota-overflow')",Integer.class));
    // S15P31E109-774: deleting a registered account opens its planned videos again, in each campaign, and someone else can book them;
    // a counter already fixed by hand below the registration stays at 0 and does not stop the deletion
    UUID quota1=sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='quota-1'",UUID.class);
    sql.update("INSERT INTO app_service.participation_capacity(campaign_id,reserved_count) VALUES ('other-campaign',3)");
    sql.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'other-campaign',2)",UUID.randomUUID(),quota1);
    assertEquals(204,client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","quota-1").DELETE().build(),HttpResponse.BodyHandlers.ofString()).statusCode());
    assertEquals(87,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    assertEquals(1,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='other-campaign'",Integer.class));
    assertEquals(201,post.apply("quota-reopened",new HashMap<>(changed) {{ put("client_event_id",UUID.randomUUID().toString()); put("planned_video_count",3); }}).statusCode());
    assertEquals(90,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    sql.update("UPDATE app_service.participation_capacity SET reserved_count=1 WHERE campaign_id='fixture-campaign'");
    assertEquals(204,client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","quota-2").DELETE().build(),HttpResponse.BodyHandlers.ofString()).statusCode());
    assertEquals(0,sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class));
    java.nio.file.Files.delete(keyFile);
    assertEquals(503,patchContact.apply("quota-0",contact).statusCode());
   } finally { java.nio.file.Files.deleteIfExists(keyFile); }
  }
  } finally {videoServer.stop(0);}
 }
}
