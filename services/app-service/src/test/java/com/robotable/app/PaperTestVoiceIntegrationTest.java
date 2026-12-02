package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.flywaydb.core.Flyway;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.method.support.ModelAndViewContainer;
import org.springframework.core.MethodParameter;
import org.springframework.web.context.request.NativeWebRequest;
import org.springframework.web.bind.support.WebDataBinderFactory;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

class PaperTestVoiceIntegrationTest {
 @Test void 종이근거와개인클릭동의를분리한다() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE paper_voice_fixture");
   String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/paper_voice_fixture";
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("39").load().migrate();
   var beforeDb=new JdbcTemplate(new DriverManagerDataSource(url,"postgres",""));UUID normalUser=UUID.randomUUID();
   beforeDb.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'normal-owner','일반사용자')",normalUser);
   beforeDb.update("INSERT INTO app_service.my_voice(user_id,ref_wav,seconds,prompt_text,consent_text) VALUES (?, ?,4,'기존 문장','기존 개인 동의')",normalUser,new byte[]{1,2,3});
   var original=beforeDb.queryForMap("SELECT ref_wav,seconds,prompt_text,consent_text,consent_at,created_at FROM app_service.my_voice WHERE user_id=?",normalUser);
   try(var ctx=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/paper_voice_fixture","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.paper-test.enabled=true","--VOICE_WORKER_TOKEN=","--READ_ENABLED=false","--ANTHROPIC_API_KEY=","--GOOGLE_TTS_API_KEY=","--app.video.sweep-initial-delay-ms=3600000")) {
    var db=ctx.getBean(JdbcTemplate.class);var app=ctx.getBean(AppApi.class);var reward=ctx.getBean(RewardApi.class);
    UUID paperUser=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'paper-owner','시험자')",paperUser);
    var upgraded=db.queryForMap("SELECT ref_wav,seconds,prompt_text,consent_text,consent_at,created_at FROM app_service.my_voice WHERE user_id=?",normalUser);assertArrayEquals((byte[])original.remove("ref_wav"),(byte[])upgraded.remove("ref_wav"));assertEquals(original,upgraded);assertEquals("app_click",db.queryForObject("SELECT consent_source FROM app_service.my_voice WHERE user_id=?",String.class,normalUser));
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,paper_test) VALUES ('paper','v1',100,10000,now()-interval '1 day','2026-11-18 23:59:00+09','recruitment_only',true)");
    var voice=new MyVoice(db,app,"unused","",5){@Override byte[] toWav(byte[] input){return new byte[44+32000*2*4];}};voice.paperPolicy=reward;
    var mvc=MockMvcBuilders.standaloneSetup(voice).setCustomArgumentResolvers(new HandlerMethodArgumentResolver(){public boolean supportsParameter(MethodParameter p){return p.hasParameterAnnotation(Caller.Owner.class);}public Object resolveArgument(MethodParameter p,ModelAndViewContainer m,NativeWebRequest r,WebDataBinderFactory b){return "paper-owner";}}).build();
    assertEquals("모집 때 종이로 받음",reward.paperTestPolicy("paper").getBody().get("consent_evidence_text"));
    var purposes=(java.util.List<?>)ctx.getBean(UsageConsentApi.class).current("paper-owner","paper").getBody().get("purposes");assertEquals("모집 때 종이로 받음",((java.util.Map<?,?>)purposes.get(0)).get("consent_evidence_text"));
    var audio=new MockMultipartFile("audio","fixture.wav","audio/wav",new byte[]{1});
    var paperInfo=voice.mine("paper-owner","paper");assertNull(paperInfo.get("consent_text"));assertEquals(MyVoice.PAPER_PROMPT,paperInfo.get("prompt_text"));assertFalse(((String)paperInfo.get("prompt_text")).contains("동의"));
    assertEquals(200,mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get("/api/app/v1/publish/voice/mine").param("paper_test_campaign_id","paper")).andReturn().getResponse().getStatus());
    assertEquals(200,mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart(org.springframework.http.HttpMethod.PUT,"/api/app/v1/publish/voice/mine").file(audio).param("consent","false").param("paper_test_campaign_id","paper")).andReturn().getResponse().getStatus());var paper=db.queryForMap("SELECT consent_source,consent_text,consent_at,policy_campaign_id,policy_applied_at,prompt_text FROM app_service.my_voice WHERE user_id=?",paperUser);
    assertEquals("paper_test",paper.get("consent_source"));assertNull(paper.get("consent_text"));assertNull(paper.get("consent_at"));assertEquals("paper",paper.get("policy_campaign_id"));assertNotNull(paper.get("policy_applied_at"));assertEquals(MyVoice.PAPER_PROMPT,paper.get("prompt_text"));
    voice.register("normal-owner",audio,true,null);var normal=db.queryForMap("SELECT consent_source,consent_text,consent_at,policy_campaign_id FROM app_service.my_voice WHERE user_id=?",normalUser);
    assertEquals("app_click",normal.get("consent_source"));assertEquals(MyVoice.CONSENT,normal.get("consent_text"));assertNotNull(normal.get("consent_at"));assertNull(normal.get("policy_campaign_id"));
    assertEquals(409,assertThrows(ResponseStatusException.class,()->voice.register("normal-owner",audio,false,"paper")).getStatusCode().value());assertEquals(normal,db.queryForMap("SELECT consent_source,consent_text,consent_at,policy_campaign_id FROM app_service.my_voice WHERE user_id=?",normalUser));
    assertEquals(400,assertThrows(ResponseStatusException.class,()->voice.register("paper-owner",audio,true,"paper")).getStatusCode().value());
    ((RewardApi)org.springframework.test.util.AopTestUtils.getTargetObject(reward)).paperTestEnabled=false;
    assertEquals(409,assertThrows(ResponseStatusException.class,()->voice.register("paper-owner",audio,false,"paper")).getStatusCode().value());assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.voice_job",Integer.class));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event",Integer.class));
    ((RewardApi)org.springframework.test.util.AopTestUtils.getTargetObject(reward)).paperTestEnabled=true;db.update("UPDATE reward.campaign SET ends_at=clock_timestamp()-interval '1 second' WHERE id='paper'");
    assertEquals(409,assertThrows(ResponseStatusException.class,()->voice.mine("paper-owner","paper")).getStatusCode().value());assertEquals("paper_test",db.queryForObject("SELECT consent_source FROM app_service.my_voice WHERE user_id=?",String.class,paperUser));
   }
  }
 }
}
