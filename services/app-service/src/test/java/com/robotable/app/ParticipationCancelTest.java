package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** S15P31E109-803: a participant cancels their own online registration from the receipt screen. */
class ParticipationCancelTest {
 @Test void cancelReleasesReservationErasesContactAndBlocksAfterVideoLink() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE participation_cancel");
   var keyFile=java.nio.file.Files.createTempFile("participation-cancel-",".key");byte[] secret=new byte[32];new java.security.SecureRandom().nextBytes(secret);java.nio.file.Files.writeString(keyFile,Base64.getEncoder().encodeToString(secret));
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/participation_cancel","--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=dev-header","--app.dev-admin-owners=fixture-admin","--app.participation.contact-key-file="+keyFile,"--app.request-service-url=http://127.0.0.1:9","--app.request-service-key=fixture-key","--app.participation.media-initial-delay-ms=3600000")) {
    var sql=app.getBean(JdbcTemplate.class); var api=org.springframework.test.util.AopTestUtils.<ParticipationApi>getTargetObject(app.getBean(ParticipationApi.class));
    api.enabled=true;api.campaign="fixture-campaign";
    String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/participation"; var client=HttpClient.newHttpClient(); var json=JsonMapper.builder().build();
    var items=List.of("합성 항목 1","합성 항목 2");
    sql.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)items.toArray(String[]::new));
    sql.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis) VALUES ('fixture-campaign','fixture-v1',1,100,clock_timestamp()-interval '1 day',clock_timestamp()+interval '1 day','recruitment_only')");
    java.util.function.BiFunction<String,Integer,HttpResponse<String>> register=(owner,count)->{try{
     var in=new HashMap<String,Object>();in.put("client_event_id",UUID.randomUUID().toString());in.put("campaign_id","fixture-campaign");in.put("document_version","fixture-v1");in.put("document_sha256",ParticipationApi.sha256(items));in.put("checked",List.of(true,true));in.put("name","합성 이름");in.put("phone","010-1234-5678");in.put("email","cancel@example.com");in.put("planned_video_count",count);
     return client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(in))).build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.Function<String,HttpResponse<String>> cancel=owner->{try{return client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id",owner).DELETE().build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.Function<String,HttpResponse<String>> mine=owner->{try{return client.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id",owner).GET().build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.Supplier<Integer> reserved=()->sql.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id='fixture-campaign'",Integer.class);

    // nothing to cancel: unknown account and an account without a registration
    assertEquals(404,cancel.apply("fixture-nobody").statusCode());
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE owner_id='fixture-nobody'",Integer.class));

    assertEquals(201,register.apply("fixture-a",2).statusCode());
    assertEquals(201,register.apply("fixture-b",1).statusCode());
    assertEquals(3,reserved.get());
    UUID regA=sql.queryForObject("SELECT r.id FROM app_service.participation_registration r JOIN app_service.app_user u ON u.id=r.user_id WHERE u.owner_id='fixture-a'",UUID.class);

    // cancel before any video: the two videos return, contact/registration/pledge go, the account stays
    var done=cancel.apply("fixture-a");
    assertEquals(200,done.statusCode());
    assertTrue(done.headers().firstValue("cache-control").orElse("").contains("no-store"));
    var body=json.readTree(done.body());
    assertTrue(body.path("cancelled").asBoolean());assertEquals(2,body.path("released_video_count").asInt());assertEquals(89,body.path("remaining_count").asInt());
    assertEquals(1,reserved.get());
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration WHERE id=?",Integer.class,regA));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_contact WHERE registration_id=?",Integer.class,regA));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_pledge WHERE registration_id=?",Integer.class,regA));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE owner_id='fixture-a'",Integer.class));
    // one contact-free research event records the cancellation
    var event=sql.queryForMap("SELECT source_id,payload::text AS payload FROM app_service.participation_research_event WHERE participation_id=? AND source_table='participation_cancellation'",regA);
    assertEquals(regA.toString(),event.get("source_id"));
    String payload=(String)event.get("payload");
    assertTrue(payload.contains("\"planned_video_count\": 2"),payload);
    assertFalse(payload.contains("cancel@example.com") || payload.contains("010-1234-5678") || payload.contains("합성 이름"),payload);
    var after=json.readTree(mine.apply("fixture-a").body());
    assertTrue(after.path("registration").isNull());assertEquals(0,after.path("pledges").size());

    // a second cancel finds nothing and changes nothing
    assertEquals(404,cancel.apply("fixture-a").statusCode());
    assertEquals(1,reserved.get());

    // the participant can sign up again before the deadline
    assertEquals(201,register.apply("fixture-a",3).statusCode());
    assertEquals(4,reserved.get());

    // once a video record is attached to the registration, cancellation is refused and nothing changes
    UUID userB=sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='fixture-b'",UUID.class);
    UUID record=UUID.randomUUID();
    sql.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,'합성 요리',current_date,300)",record,userB,"cancel-video");
    var link=client.send(HttpRequest.newBuilder(URI.create(base+"/me/records")).header("X-Owner-Id","fixture-b").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"record_id\":\""+record+"\"}")).build(),HttpResponse.BodyHandlers.ofString());
    assertEquals(201,link.statusCode());
    var refused=cancel.apply("fixture-b");
    assertEquals(409,refused.statusCode());
    assertEquals(1,json.readTree(mine.apply("fixture-b").body()).path("linked_records").size());
    assertEquals(4,reserved.get());
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_registration WHERE user_id=?",Integer.class,userB));
    assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.participation_contact c JOIN app_service.participation_registration r ON r.id=c.registration_id WHERE r.user_id=?",Integer.class,userB));
    assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE source_table='participation_cancellation' AND participation_id<>?",Integer.class,regA));
   } finally { java.nio.file.Files.deleteIfExists(keyFile); }
  }
 }
}
