package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.io.*;
import java.net.*;
import java.net.http.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class PaperVoiceRealHttpHomeTest {
 @Test void 종이모집음성을실제멀티파트와ffmpeg로등록한다() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE voice_http_home");
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/voice_http_home","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.paper-test.enabled=true","--VOICE_WORKER_TOKEN=","--READ_ENABLED=false","--ANTHROPIC_API_KEY=","--GOOGLE_TTS_API_KEY=","--app.video.sweep-initial-delay-ms=3600000")) {
    var db=app.getBean(JdbcTemplate.class); UUID user=UUID.randomUUID();
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'paper-owner','합성')",user);
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,paper_test) VALUES ('paper','v1',100,10000,now()-interval '1 day','2026-11-18 23:59:00+09','recruitment_only',true)");
    String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1"; var http=HttpClient.newHttpClient(); var json=JsonMapper.builder().build();
    var policy=http.send(HttpRequest.newBuilder(URI.create(root+"/rewards/paper-test-policy?campaign_id=paper")).GET().build(),HttpResponse.BodyHandlers.ofString());
    assertEquals(200,policy.statusCode());var p=json.readTree(policy.body());assertTrue(p.path("active").asBoolean());assertEquals("unknown",p.path("individual_confirmation").asString());assertFalse(p.path("training_export").asBoolean());
    byte[] wav=tone();String boundary="fixture-boundary-591"; var body=new ByteArrayOutputStream();
    body.write(("--"+boundary+"\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"tone.wav\"\r\nContent-Type: audio/wav\r\n\r\n").getBytes(StandardCharsets.UTF_8));body.write(wav);
    body.write(("\r\n--"+boundary+"\r\nContent-Disposition: form-data; name=\"consent\"\r\n\r\nfalse\r\n--"+boundary+"\r\nContent-Disposition: form-data; name=\"paper_test_campaign_id\"\r\n\r\npaper\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8));
    var request=HttpRequest.newBuilder(URI.create(root+"/publish/voice/mine")).header("X-Owner-Id","paper-owner").header("Content-Type","multipart/form-data; boundary="+boundary).PUT(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build();
    var response=http.send(request,HttpResponse.BodyHandlers.ofString());assertEquals(200,response.statusCode(),response.body());var result=json.readTree(response.body());assertTrue(result.path("registered").asBoolean());assertTrue(result.path("seconds").asDouble()>=3);
    var saved=db.queryForMap("SELECT consent_source,consent_text,consent_at,policy_campaign_id,policy_applied_at,octet_length(ref_wav) bytes,seconds FROM app_service.my_voice WHERE user_id=?",user);
    assertEquals("paper_test",saved.get("consent_source"));assertNull(saved.get("consent_text"));assertNull(saved.get("consent_at"));assertEquals("paper",saved.get("policy_campaign_id"));assertNotNull(saved.get("policy_applied_at"));assertTrue(((Number)saved.get("bytes")).intValue()>44);
    assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event",Integer.class));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.consent_event",Integer.class));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.voice_job",Integer.class));
    System.out.println("PAPER_VOICE_HTTP_OK input_tone_seconds=4 converted_seconds="+saved.get("seconds")+" output_bytes="+saved.get("bytes")+" policy_training_export=false individual_confirmation=unknown");
   }
  }
 }
 static byte[] tone() {int rate=32000, samples=rate*4;ByteBuffer b=ByteBuffer.allocate(44+samples*2).order(ByteOrder.LITTLE_ENDIAN);b.put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(36+samples*2).put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII)).putInt(16).putShort((short)1).putShort((short)1).putInt(rate).putInt(rate*2).putShort((short)2).putShort((short)16).put("data".getBytes(StandardCharsets.US_ASCII)).putInt(samples*2);for(int i=0;i<samples;i++)b.putShort((short)(8000*Math.sin(2*Math.PI*440*i/rate)));return b.array();}
}
