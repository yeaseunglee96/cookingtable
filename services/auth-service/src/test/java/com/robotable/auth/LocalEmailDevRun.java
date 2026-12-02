package com.robotable.auth;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.SecureRandom;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import jakarta.mail.Session;
import jakarta.mail.internet.MimeMessage;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mail.javamail.JavaMailSenderImpl;

/** Loopback-only disposable UI fixture. Never use this class for real accounts or mail. */
public class LocalEmailDevRun {
    static int smtpPort;
    static final AtomicReference<String> lastLink = new AtomicReference<>();
    static final Map<String,String> links = new java.util.concurrent.ConcurrentHashMap<>();
    static final byte[] keyBytes = new byte[32];
    @TestConfiguration static class Config {
        @Bean EmailOutboxSender emailOutboxSender(JdbcTemplate db, java.time.Clock clock) {
            JavaMailSenderImpl mail = new JavaMailSenderImpl(); mail.setHost("127.0.0.1"); mail.setPort(smtpPort);
            mail.getJavaMailProperties().setProperty("mail.smtp.connectiontimeout","2000");
            mail.getJavaMailProperties().setProperty("mail.smtp.timeout","2000");
            return new EmailOutboxSender(db,clock,mail,"fixture@example.invalid","https://example.invalid",Base64.getEncoder().encodeToString(keyBytes));
        }
    }
    public static void main(String[] args) throws Exception {
        new SecureRandom().nextBytes(keyBytes);
        ServerSocket smtp = new ServerSocket(0, 8, InetAddress.getByName("127.0.0.1")); smtpPort=smtp.getLocalPort();
        Thread smtpThread=new Thread(() -> {
            while(!smtp.isClosed()) try(var c=smtp.accept()) { accept(c); } catch(IOException e) { if(!smtp.isClosed()) System.err.println("fixture SMTP failed"); }
        },"fixture-smtp"); smtpThread.setDaemon(true); smtpThread.start();
        HttpServer inbox=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        inbox.createContext("/last", x -> {
            if (!x.getRequestMethod().equals("GET")) { x.sendResponseHeaders(405,-1); x.close(); return; }
            String link=lastLink.getAndSet(null);
            x.getResponseHeaders().set("Cache-Control","no-store");
            if(link==null) { x.sendResponseHeaders(204,-1); x.close(); return; }
            byte[] data=link.getBytes(StandardCharsets.UTF_8); x.sendResponseHeaders(200,data.length); x.getResponseBody().write(data); x.close();
        });
        inbox.createContext("/take", x -> {
            if (!x.getRequestMethod().equals("GET")) { x.sendResponseHeaders(405,-1); x.close(); return; }
            String q=x.getRequestURI().getRawQuery();
            String address=q != null && q.startsWith("email=") ? URLDecoder.decode(q.substring(6),StandardCharsets.UTF_8) : "";
            String link=links.remove(address); x.getResponseHeaders().set("Cache-Control","no-store");
            if(link==null) { x.sendResponseHeaders(204,-1); x.close(); return; }
            byte[] data=link.getBytes(StandardCharsets.UTF_8); x.sendResponseHeaders(200,data.length); x.getResponseBody().write(data); x.close();
        }); inbox.start();
        Path keys=Files.createTempDirectory("email-ui-fixture"); Path signing=AuthServiceIntegrationTest.newKey(keys,"key.pem",2048);
        EmbeddedPostgres pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
        var app=new SpringApplicationBuilder(Application.class,Config.class).run("--server.port=0", "--server.address=127.0.0.1", "--spring.main.banner-mode=off",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres", "--spring.datasource.username=postgres",
            "--spring.datasource.password=", "--auth.signing-key-file="+signing, "--auth.email.outbox-delay-ms=50",
            "--auth.email.rate-limit-ip-per-minute=1000");
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            try { app.close(); pg.close(); inbox.stop(0); smtp.close(); Files.deleteIfExists(signing); Files.deleteIfExists(keys); } catch(Exception ignored) {}
        }));
        System.out.println("FIXTURE_AUTH_PORT="+app.getEnvironment().getProperty("local.server.port"));
        System.out.println("FIXTURE_INBOX_PORT="+inbox.getAddress().getPort());
    }
    private static void accept(Socket c) throws IOException {
        c.setSoTimeout(5000);
        var r=new BufferedReader(new InputStreamReader(c.getInputStream(),StandardCharsets.US_ASCII));
        var w=new BufferedWriter(new OutputStreamWriter(c.getOutputStream(),StandardCharsets.US_ASCII));
        w.write("220 loopback fixture\r\n"); w.flush(); String line; boolean data=false; StringBuilder message=new StringBuilder();
        while((line=r.readLine())!=null) {
            if(data) {
                if(line.equals(".")) {
                    try {
                        var parsed=new MimeMessage(Session.getInstance(new Properties()),new ByteArrayInputStream(message.toString().getBytes(StandardCharsets.US_ASCII)));
                        String text=parsed.getContent().toString(); int start=text.indexOf("https://example.invalid/app/email-action?");
                        if(start<0) throw new IllegalStateException();
                        String link=text.substring(start).strip(); lastLink.set(link);
                        var recipients=parsed.getRecipients(jakarta.mail.Message.RecipientType.TO);
                        if(recipients == null || recipients.length != 1) throw new IllegalStateException();
                        String recipient=((jakarta.mail.internet.InternetAddress)recipients[0]).getAddress();
                        links.put(recipient,link);
                        w.write("250 queued\r\n");
                    } catch(Exception e) { w.write("451 fixture parsing failed\r\n"); }
                    w.flush(); data=false;
                } else message.append(line).append("\r\n");
                continue;
            }
            if(line.startsWith("EHLO")) w.write("250-loopback\r\n250 8BITMIME\r\n");
            else if(line.startsWith("DATA")) { data=true; w.write("354 end with dot\r\n"); }
            else if(line.startsWith("QUIT")) { w.write("221 bye\r\n"); w.flush(); break; }
            else w.write("250 ok\r\n"); w.flush();
        }
    }
}
