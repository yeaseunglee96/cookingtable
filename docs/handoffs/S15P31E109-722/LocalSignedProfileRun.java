package com.robotable.app;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.*;
import com.nimbusds.jose.jwk.*;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

/** Isolated local browser fixture: ephemeral signing key and database; never production OAuth. */
public class LocalSignedProfileRun {
 public static void main(String[] args)throws Exception {
  var key=new RSAKeyGenerator(2048).keyID("fixture-k1").generate();
  var a=UUID.randomUUID().toString(); var b=UUID.randomUUID().toString();
  String ta=ProdJwtTest.sign(key,ProdJwtTest.claims(a).build()).substring(7),tb=ProdJwtTest.sign(key,ProdJwtTest.claims(b).build()).substring(7);
  byte[] set=new JWKSet(List.of(key.toPublicJWK())).toString().getBytes(StandardCharsets.UTF_8);
  var auth=HttpServer.create(new InetSocketAddress("127.0.0.1",19316),0);
  auth.createContext("/jwks",x->{x.getResponseHeaders().add("Content-Type","application/json");x.sendResponseHeaders(200,set.length);x.getResponseBody().write(set);x.close();});
  auth.createContext("/token/a",x->{byte[] v=("{\"access_token\":\""+ta+"\"}").getBytes(StandardCharsets.UTF_8);x.getResponseHeaders().add("Content-Type","application/json");x.sendResponseHeaders(200,v.length);x.getResponseBody().write(v);x.close();});
  auth.createContext("/token/b",x->{byte[] v=("{\"access_token\":\""+tb+"\"}").getBytes(StandardCharsets.UTF_8);x.getResponseHeaders().add("Content-Type","application/json");x.sendResponseHeaders(200,v.length);x.getResponseBody().write(v);x.close();});auth.start();
  var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
  new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE profile_signed_browser");
  var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=19312","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/profile_signed_browser","--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=prod-jwt","--app.auth.jwks-uri=http://127.0.0.1:19316/jwks","--app.participation.enabled=true","--app.participation.campaign-id=fixture-campaign");
  var sql=app.getBean(JdbcTemplate.class);sql.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)new String[]{"합성 항목 1","합성 항목 2","합성 항목 3"});
  Runtime.getRuntime().addShutdownHook(new Thread(()->{app.close();try{pg.close();}catch(Exception ignored){}auth.stop(0);}));
  System.out.println("SIGNED_FIXTURE_READY dbPort="+pg.getPort());Thread.currentThread().join();
 }
}
