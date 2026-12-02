package com.robotable.auth;
import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;

@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class EmailAccountsIntegrationTest {
 @TestConfiguration static class Config { @Bean FakeSender sender() { return new FakeSender(); } }
 static class FakeSender implements EmailActionSender {
   final Map<String,String> sent = new HashMap<>();
   EmailActionSender delegate;
   public void send(String email,String purpose,String token) { if(delegate != null) delegate.send(email,purpose,token); else sent.put(email+":"+purpose, token); }
 }
 EmbeddedPostgres pg; ConfigurableApplicationContext app; Path keys;
 @BeforeAll void start() throws Exception {
   keys=Files.createTempDirectory("auth-email"); Path key=AuthServiceIntegrationTest.newKey(keys,"key.pem",2048);
   pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
   app=new SpringApplicationBuilder(Application.class,Config.class).run("--server.port=0", "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres", "--spring.datasource.username=postgres", "--spring.datasource.password=", "--auth.signing-key-file="+key);
 }
 @AfterAll void stop() throws Exception { if(app!=null)app.close(); if(pg!=null)pg.close(); if(keys!=null)try(var files=Files.walk(keys)){files.sorted(Comparator.reverseOrder()).forEach(f->f.toFile().delete());} }
 @Test void verifyRecoveryAndRevocation() {
   var accounts=app.getBean(EmailAccounts.class); var sender=app.getBean(FakeSender.class); var db=app.getBean(JdbcTemplate.class);
   String email=UUID.randomUUID()+"@example.invalid", old="old-password-123", next="new-password-456";
   accounts.signup(email,old); String verify=sender.sent.get(email+":verify"); assertNotNull(verify);
   assertNull(accounts.login(email,old)); assertTrue(accounts.verify(verify,old)); assertFalse(accounts.verify(verify,old));
   var a=accounts.login(email,old); var b=accounts.login(email,old); assertNotNull(a); assertNotNull(b);
   accounts.recovery(email); String reset=sender.sent.get(email+":reset"); assertTrue(accounts.reset(reset,next)); assertFalse(accounts.reset(reset,next));
   var sessions=app.getBean(Sessions.class); assertThrows(Sessions.InvalidRefreshToken.class,()->sessions.refresh(a.refreshToken())); assertThrows(Sessions.InvalidRefreshToken.class,()->sessions.refresh(b.refreshToken()));
   assertNull(accounts.login(email,old)); assertNotNull(accounts.login(email,next));
   String hash=db.queryForObject("SELECT password_hash FROM auth_service.email_account WHERE email=?",String.class,email); assertTrue(hash.startsWith("$2")); assertNotEquals(next,hash);
 }
 @Test void expiresAndSharedLimiter() {
   var accounts=app.getBean(EmailAccounts.class); var sender=app.getBean(FakeSender.class); var db=app.getBean(JdbcTemplate.class);
   String email=UUID.randomUUID()+"@example.invalid"; accounts.signup(email,"test-password-123"); String token=sender.sent.get(email+":verify");
   db.update("UPDATE auth_service.email_action_token SET expires_at=now()-interval '1 second' WHERE email=?",email); assertFalse(accounts.verify(token,"test-password-123"));
   var clock=app.getBean(java.time.Clock.class); var a=new EmailRateLimit(db,clock,20); var b=new EmailRateLimit(db,clock,20);
   String address=UUID.randomUUID().toString(); for(int i=0;i<5;i++)assertTrue((i%2==0?a:b).allow("test",address,email)); assertFalse(b.allow("test",address,email));
 }
 @Test void concurrentVerificationConsumesOnlyOnce() throws Exception {
   var accounts=app.getBean(EmailAccounts.class); var sender=app.getBean(FakeSender.class);
   String email=UUID.randomUUID()+"@example.invalid", password="test-password-123";
   accounts.signup(email,password); String token=sender.sent.get(email+":verify");
   var pool=java.util.concurrent.Executors.newFixedThreadPool(2);
   try {
     var gate=new java.util.concurrent.CountDownLatch(1);
     var one=pool.submit(()->{gate.await();return accounts.verify(token,password);});
     var two=pool.submit(()->{gate.await();return accounts.verify(token,password);});
     gate.countDown(); assertNotEquals(one.get(),two.get());
   } finally { pool.shutdownNow(); }
 }
 @Test void httpContract() throws Exception {
   String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/auth/email";
   var http=java.net.http.HttpClient.newHttpClient(); var json=tools.jackson.databind.json.JsonMapper.builder().build();
   String email=UUID.randomUUID()+"@example.invalid", password="test-password-123";
   java.util.function.BiFunction<String,Map<String,String>,Integer> post=(path,body)-> { try {
     var request=java.net.http.HttpRequest.newBuilder(java.net.URI.create(base+path)).header("Content-Type","application/json").POST(java.net.http.HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body))).build();
     return http.send(request,java.net.http.HttpResponse.BodyHandlers.discarding()).statusCode();
   } catch(Exception e) { throw new RuntimeException(e); } };
   assertEquals(202,post.apply("/signup",Map.of("email",email,"password",password)));
   assertEquals(401,post.apply("/login",Map.of("email",email,"password",password)));
   String token=app.getBean(FakeSender.class).sent.get(email+":verify");
   assertEquals(204,post.apply("/verify",Map.of("token",token,"password",password)));
   assertEquals(200,post.apply("/login",Map.of("email",email,"password",password)));
   assertEquals(202,post.apply("/recovery",Map.of("email","missing@example.invalid")));
 }

 @Test void outboxRetriesIntoLocalSmtpSink() throws Exception {
   var accounts=app.getBean(EmailAccounts.class); var fake=app.getBean(FakeSender.class); var db=app.getBean(JdbcTemplate.class);
   String email=UUID.randomUUID()+"@example.invalid", password="test-password-123";
   var mail=new org.springframework.mail.javamail.JavaMailSenderImpl(); mail.setHost("127.0.0.1");
   int unused; try(var socket=new java.net.ServerSocket(0,1,java.net.InetAddress.getLoopbackAddress())) { unused=socket.getLocalPort(); }
   mail.setPort(unused); mail.getJavaMailProperties().setProperty("mail.smtp.connectiontimeout","1000"); mail.getJavaMailProperties().setProperty("mail.smtp.timeout","2000");
   String key=Base64.getEncoder().encodeToString(new byte[32]);
   var outbox=new EmailOutboxSender(db,app.getBean(java.time.Clock.class),mail,"sender@example.invalid","https://example.invalid",key);
   var tx=new org.springframework.transaction.support.TransactionTemplate(app.getBean(org.springframework.transaction.PlatformTransactionManager.class));
   fake.delegate=outbox; try { accounts.signup(email,password); } finally { fake.delegate=null; }
   byte[] ciphertext=db.queryForObject("SELECT encrypted_token FROM auth_service.email_outbox WHERE email=?",byte[].class,email);
   assertTrue(ciphertext.length > 43);
   tx.executeWithoutResult(status->outbox.deliver());
   assertEquals(1,db.queryForObject("SELECT attempts FROM auth_service.email_outbox WHERE email=?",Integer.class,email));
   try(var server=new java.net.ServerSocket(0,1,java.net.InetAddress.getLoopbackAddress())) {
     server.setSoTimeout(10000); mail.setPort(server.getLocalPort());
     var pool=java.util.concurrent.Executors.newSingleThreadExecutor();
     try {
       var captured=pool.submit(()-> { try(var connection=server.accept()) {
         connection.setSoTimeout(10000); var reader=new java.io.BufferedReader(new java.io.InputStreamReader(connection.getInputStream(),java.nio.charset.StandardCharsets.US_ASCII));
         var writer=new java.io.BufferedWriter(new java.io.OutputStreamWriter(connection.getOutputStream(),java.nio.charset.StandardCharsets.US_ASCII));
         writer.write("220 local-test ESMTP\r\n"); writer.flush(); String line; var data=new StringBuilder(); boolean reading=false;
         while((line=reader.readLine())!=null) {
           if(reading) { if(line.equals(".")) { writer.write("250 queued\r\n"); writer.flush(); reading=false; } else data.append(line).append("\r\n"); continue; }
           if(line.startsWith("EHLO")) writer.write("250-local-test\r\n250 8BITMIME\r\n");
           else if(line.startsWith("DATA")) { writer.write("354 end with dot\r\n"); reading=true; }
           else if(line.startsWith("QUIT")) { writer.write("221 bye\r\n"); writer.flush(); break; }
           else writer.write("250 ok\r\n"); writer.flush();
         } return data.toString();
       }});
       db.update("UPDATE auth_service.email_outbox SET next_attempt_at=now()-interval '1 second' WHERE email=?",email);
       tx.executeWithoutResult(status->outbox.deliver()); String raw=captured.get(15,java.util.concurrent.TimeUnit.SECONDS);
       var message=new jakarta.mail.internet.MimeMessage(jakarta.mail.Session.getInstance(new Properties()),new java.io.ByteArrayInputStream(raw.getBytes(java.nio.charset.StandardCharsets.US_ASCII)));
       String body=message.getContent().toString(); String prefix="https://example.invalid/app/email-action?purpose=verify#token=";
       assertTrue(body.contains(prefix)); String token=body.substring(body.indexOf(prefix)+prefix.length()).strip();
       assertFalse(new String(ciphertext,java.nio.charset.StandardCharsets.ISO_8859_1).contains(token));
       assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.email_outbox WHERE email=?",Integer.class,email));
       tx.executeWithoutResult(status->{ outbox.send(email,"verify",token); status.setRollbackOnly(); });
       assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.email_outbox WHERE email=?",Integer.class,email));
       assertTrue(accounts.verify(token,password)); assertNotNull(accounts.login(email,password));
     } finally { pool.shutdownNow(); }
   }
 }
 @Test void legacyV4UpgradePreservesUnverifiedAccounts() {
   var source=pg.getPostgresDatabase();
   var v4=org.flywaydb.core.Flyway.configure().dataSource(source).schemas("legacy_upgrade").defaultSchema("legacy_upgrade").target("4").load(); v4.migrate();
   var db=new JdbcTemplate(source); db.update("INSERT INTO legacy_upgrade.local_account(email,password_hash,owner_id) VALUES (?,?,?)","legacy@example.invalid","old-hash",UUID.randomUUID());
   org.flywaydb.core.Flyway.configure().dataSource(source).schemas("legacy_upgrade").defaultSchema("legacy_upgrade").target("5").load().migrate();
   assertEquals(1,db.queryForObject("SELECT count(*) FROM legacy_upgrade.local_account",Integer.class));
   assertEquals(0,db.queryForObject("SELECT count(*) FROM legacy_upgrade.email_account",Integer.class));
 }

 @Test void outboxWorkersSkipLockedAndReplacementCancelsOld() throws Exception {
   var accounts=app.getBean(EmailAccounts.class); var fake=app.getBean(FakeSender.class); var db=app.getBean(JdbcTemplate.class);
   String email=UUID.randomUUID()+"@example.invalid", password="test-password-123"; accounts.signup(email,password); String token=fake.sent.get(email+":verify");
   var entered=new java.util.concurrent.CountDownLatch(1); var release=new java.util.concurrent.CountDownLatch(1); var sends=new java.util.concurrent.atomic.AtomicInteger();
   var mail=new org.springframework.mail.javamail.JavaMailSenderImpl() { @Override public void send(org.springframework.mail.SimpleMailMessage message) {
     sends.incrementAndGet(); entered.countDown(); try { if(!release.await(10,java.util.concurrent.TimeUnit.SECONDS)) throw new RuntimeException(); } catch(InterruptedException e) { Thread.currentThread().interrupt(); throw new RuntimeException(e); }
   }};
   var outbox=new EmailOutboxSender(db,app.getBean(java.time.Clock.class),mail,"sender@example.invalid","https://example.invalid",Base64.getEncoder().encodeToString(new byte[32]));
   var tx=new org.springframework.transaction.support.TransactionTemplate(app.getBean(org.springframework.transaction.PlatformTransactionManager.class));
   tx.executeWithoutResult(status->outbox.send(email,"verify",token));
   var pool=java.util.concurrent.Executors.newFixedThreadPool(2);
   try {
     var first=pool.submit(()->tx.executeWithoutResult(status->outbox.deliver())); assertTrue(entered.await(10,java.util.concurrent.TimeUnit.SECONDS));
     var second=pool.submit(()->tx.executeWithoutResult(status->outbox.deliver())); second.get(5,java.util.concurrent.TimeUnit.SECONDS);
     assertEquals(1,sends.get()); release.countDown(); first.get(10,java.util.concurrent.TimeUnit.SECONDS);
   } finally { release.countDown(); pool.shutdownNow(); }
   assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.email_outbox WHERE email=?",Integer.class,email));
   tx.executeWithoutResult(status->outbox.send(email,"verify",token)); accounts.signup(email,password);
   assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.email_outbox WHERE email=?",Integer.class,email));
 }

 @Test void optInSmtpAdapterStartsWithCompleteConfiguration() {
   String key=Base64.getEncoder().encodeToString(new byte[32]);
   try(var configured=new SpringApplicationBuilder(Application.class).run("--server.port=0",
     "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres",
     "--spring.datasource.username=postgres", "--spring.datasource.password=", "--auth.signing-key-file="+keys.resolve("key.pem"),
     "--auth.email.smtp.enabled=true", "--auth.email.smtp.host=127.0.0.1", "--auth.email.smtp.port=9",
     "--auth.email.smtp.username=fixture", "--auth.email.smtp.password=fixture", "--auth.email.smtp.from=sender@example.invalid",
     "--auth.email.public-origin=https://example.invalid", "--auth.email.outbox-key="+key)) {
     assertTrue(configured.getBean(EmailAccounts.class).enabled());
     var sender=configured.getBean(EmailOutboxSender.class); assertNotNull(sender);
   }
 }

 @Test void ipRateBoundariesAndDefault() {
   var db=app.getBean(JdbcTemplate.class); var clock=app.getBean(java.time.Clock.class);
   assertThrows(IllegalArgumentException.class,()->new EmailRateLimit(db,clock,0));
   assertThrows(IllegalArgumentException.class,()->new EmailRateLimit(db,clock,10001));
   int configured=Integer.parseInt(app.getEnvironment().getProperty("auth.email.rate-limit-ip-per-minute")); assertEquals(20,configured);
   var fixed=java.time.Clock.fixed(java.time.Instant.parse("2026-01-01T00:00:00Z"),java.time.ZoneOffset.UTC);
   var normal=new EmailRateLimit(db,fixed,configured); String ip=UUID.randomUUID().toString(), kind=UUID.randomUUID().toString();
   for(int i=0;i<20;i++) assertTrue(normal.allow(kind,ip,null)); assertFalse(normal.allow(kind,ip,null));
   var strict=new EmailRateLimit(db,fixed,2); String other=UUID.randomUUID().toString();
   assertTrue(strict.allow(kind,other,null)); assertTrue(strict.allow(kind,other,null)); assertFalse(strict.allow(kind,other,null));
 }

 @Test void forwardedHeaderCannotBypassObservedPeerLimit() {
   var clock=java.time.Clock.fixed(java.time.Instant.parse("2026-02-01T00:00:00Z"),java.time.ZoneOffset.UTC);
   var limiter=new EmailRateLimit(app.getBean(JdbcTemplate.class),clock,2);
   var api=new EmailAccountsApi(app.getBean(EmailAccounts.class),limiter);
   var request=new org.springframework.mock.web.MockHttpServletRequest(); request.setRemoteAddr("198.51.100.19");
   request.addHeader("X-Forwarded-For","203.0.113.1"); assertEquals(400,api.verify(null,request).getStatusCode().value());
   request.removeHeader("X-Forwarded-For"); request.addHeader("X-Forwarded-For","203.0.113.2");
   assertEquals(400,api.verify(null,request).getStatusCode().value());
   request.removeHeader("X-Forwarded-For"); request.addHeader("X-Forwarded-For","203.0.113.3");
   assertEquals(429,api.verify(null,request).getStatusCode().value());
 }

}
