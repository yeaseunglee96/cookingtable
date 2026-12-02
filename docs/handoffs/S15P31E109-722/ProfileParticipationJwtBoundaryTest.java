package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import com.nimbusds.jose.jwk.*;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** One isolated test: locally signed fixture JWTs, no OAuth or pledge POST. */
class ProfileParticipationJwtBoundaryTest {
 @Test void verifiedOwnersSeeOnlyTheirOwnProfiles() throws Exception {
  var key=new RSAKeyGenerator(2048).keyID("fixture-k1").generate();
  var other=new RSAKeyGenerator(2048).keyID("fixture-k1").generate();
  byte[] set=new JWKSet(List.of(key.toPublicJWK())).toString().getBytes(StandardCharsets.UTF_8);
  var jwks=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  jwks.createContext("/jwks",x->{x.getResponseHeaders().add("Content-Type","application/json");x.sendResponseHeaders(200,set.length);x.getResponseBody().write(set);x.close();});jwks.start();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE profile_jwt_fixture");
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/profile_jwt_fixture","--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=prod-jwt","--app.auth.jwks-uri=http://127.0.0.1:"+jwks.getAddress().getPort()+"/jwks","--app.participation.enabled=true","--app.participation.campaign-id=fixture-campaign")) {
    var sql=app.getBean(JdbcTemplate.class);sql.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)new String[]{"합성 항목"});
    String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";var client=HttpClient.newHttpClient();var json=JsonMapper.builder().build();
    String a=UUID.randomUUID().toString(),b=UUID.randomUUID().toString();String ta=ProdJwtTest.sign(key,ProdJwtTest.claims(a).build()),tb=ProdJwtTest.sign(key,ProdJwtTest.claims(b).build()),invalid=ProdJwtTest.sign(other,ProdJwtTest.claims(a).build());
    java.util.function.Function<HttpRequest,HttpResponse<String>> send=req->{try{return client.send(req,HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
    java.util.function.BiFunction<String,String,HttpRequest> get=(path,token)->HttpRequest.newBuilder(URI.create(base+path)).header("Authorization",token).GET().build();
    java.util.function.BiFunction<String,String,HttpRequest> post=(token,nickname)->HttpRequest.newBuilder(URI.create(base+"/users")).header("Authorization",token).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"nickname\":\""+nickname+"\"}")).build();
    assertEquals(401,send.apply(get.apply("/participation/me",ta)).statusCode());
    assertEquals(401,send.apply(get.apply("/me",invalid)).statusCode());
    var createA=send.apply(post.apply(ta,"합성계정에이"));assertEquals(201,createA.statusCode());
    String idA=json.readTree(createA.body()).path("user_id").asString();
    var meA=send.apply(get.apply("/me",ta));assertEquals(200,meA.statusCode());assertEquals(idA,json.readTree(meA.body()).path("user_id").asString());
    var participationA=send.apply(get.apply("/participation/me",ta));assertEquals(200,participationA.statusCode());assertEquals(idA,json.readTree(participationA.body()).path("account_id").asString());assertEquals(0,json.readTree(participationA.body()).path("pledges").size());
    var spoof=HttpRequest.newBuilder(URI.create(base+"/participation/me")).header("Authorization",tb).header("X-Owner-Id",a).GET().build();assertEquals(401,send.apply(spoof).statusCode());
    var createB=send.apply(post.apply(tb,"합성계정비"));assertEquals(201,createB.statusCode());String idB=json.readTree(createB.body()).path("user_id").asString();assertNotEquals(idA,idB);
    var participationB=send.apply(get.apply("/participation/me",tb));assertEquals(200,participationB.statusCode());assertEquals(idB,json.readTree(participationB.body()).path("account_id").asString());assertEquals(0,json.readTree(participationB.body()).path("pledges").size());
    var duplicate=send.apply(post.apply(ta,"다른합성별명"));assertEquals(409,duplicate.statusCode());assertEquals("already_registered",json.readTree(duplicate.body()).path("error").asString());
    assertEquals(2,sql.queryForObject("SELECT count(*) FROM app_service.app_user",Integer.class));assertEquals(0,sql.queryForObject("SELECT count(*) FROM app_service.participation_pledge",Integer.class));
   }
  } finally {jwks.stop(0);}
 }
}
