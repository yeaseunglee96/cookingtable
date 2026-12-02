package com.robotable.auth;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Properties;
import java.util.UUID;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.JavaMailSenderImpl;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.annotation.Transactional;

/** Explicit opt-in: invalid or incomplete SMTP configuration stops startup rather than opening registration. */
@Configuration
@ConditionalOnProperty(name="auth.email.smtp.enabled", havingValue="true")
class EmailSmtpConfiguration {
    @Bean EmailOutboxSender emailOutboxSender(JdbcTemplate db, Clock clock,
        @Value("${auth.email.smtp.host}") String host, @Value("${auth.email.smtp.port}") int port,
        @Value("${auth.email.smtp.username}") String username, @Value("${auth.email.smtp.password}") String password,
        @Value("${auth.email.smtp.from}") String from, @Value("${auth.email.public-origin}") String origin,
        @Value("${auth.email.outbox-key}") String key) {
        if (host.isBlank() || port < 1 || port > 65535 || username.isBlank() || password.isBlank() || EmailAccounts.email(from) == null)
            throw new IllegalArgumentException("incomplete email SMTP configuration");
        JavaMailSenderImpl mail = new JavaMailSenderImpl();
        mail.setHost(host); mail.setPort(port); mail.setUsername(username); mail.setPassword(password);
        Properties props = mail.getJavaMailProperties();
        props.setProperty("mail.smtp.auth", "true");
        props.setProperty("mail.smtp.starttls.enable", "true");
        props.setProperty("mail.smtp.starttls.required", "true");
        props.setProperty("mail.smtp.ssl.checkserveridentity", "true");
        props.setProperty("mail.smtp.connectiontimeout", "5000");
        props.setProperty("mail.smtp.timeout", "5000");
        props.setProperty("mail.smtp.writetimeout", "5000");
        return new EmailOutboxSender(db, clock, mail, EmailAccounts.email(from), origin, key);
    }
}

/** Outbox encryption keeps recoverable tokens off the database in plaintext. Delivery is at least once. */
class EmailOutboxSender implements EmailActionSender {
    private final JdbcTemplate db;
    private final Clock clock;
    private final JavaMailSender mail;
    private final String from;
    private final String origin;
    private final SecretKeySpec key;
    private final SecureRandom random = new SecureRandom();
    EmailOutboxSender(JdbcTemplate db, Clock clock, JavaMailSender mail, String from, String origin, String encodedKey) {
        URI uri = URI.create(origin);
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null || uri.getUserInfo() != null ||
            uri.getQuery() != null || uri.getFragment() != null || !(uri.getPath().isEmpty() || uri.getPath().equals("/")))
            throw new IllegalArgumentException("email public origin must be an HTTPS origin");
        byte[] bytes;
        try { bytes = Base64.getDecoder().decode(encodedKey); } catch (IllegalArgumentException ex) { throw new IllegalArgumentException("invalid outbox key"); }
        if (bytes.length != 32) throw new IllegalArgumentException("outbox key must be 32 bytes");
        this.key = new SecretKeySpec(bytes,"AES"); this.db=db; this.clock=clock; this.mail=mail; this.from=from;
        this.origin=uri.toString().replaceAll("/$", "");
    }
    private byte[] crypt(int mode, UUID id, String email, String purpose, byte[] input) {
        try {
            byte[] nonce = new byte[12], data;
            if (mode == Cipher.ENCRYPT_MODE) { random.nextBytes(nonce); data=input; }
            else { if (input.length < 28) throw new IllegalStateException(); System.arraycopy(input,0,nonce,0,12); data=java.util.Arrays.copyOfRange(input,12,input.length); }
            Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(mode,key,new GCMParameterSpec(128,nonce));
            cipher.updateAAD((id+"\n"+email+"\n"+purpose).getBytes(StandardCharsets.UTF_8));
            byte[] result=cipher.doFinal(data);
            if (mode == Cipher.DECRYPT_MODE) return result;
            byte[] output=new byte[nonce.length+result.length]; System.arraycopy(nonce,0,output,0,nonce.length); System.arraycopy(result,0,output,nonce.length,result.length); return output;
        } catch (Exception e) { throw new IllegalStateException("email outbox cryptography failed"); }
    }
    /** Joins the caller's signup/recovery transaction; no SMTP work occurs before commit. */
    @Override public void send(String email, String purpose, String token) {
        UUID id=UUID.randomUUID();
        db.update("INSERT INTO auth_service.email_outbox(id,email,purpose,token_hash,encrypted_token,next_attempt_at) VALUES (?,?,?,?,?,?)",
            id,email,purpose,Sessions.hash(token),crypt(Cipher.ENCRYPT_MODE,id,email,purpose,token.getBytes(StandardCharsets.US_ASCII)),Timestamp.from(clock.instant()));
    }
    record Pending(UUID id, String email, String purpose, byte[] encrypted, int attempts) {}
    /** Row lock covers send and update: crash after SMTP acceptance can produce a duplicate message. */
    @Scheduled(fixedDelayString="${auth.email.outbox-delay-ms:5000}")
    @Transactional
    public void deliver() {
        Timestamp now=Timestamp.from(clock.instant());
        db.update("DELETE FROM auth_service.email_outbox o USING auth_service.email_action_token t WHERE o.token_hash=t.token_hash AND (t.consumed_at IS NOT NULL OR t.expires_at <= ?)",now);
        List<Pending> rows=db.query("""
            SELECT o.id,o.email,o.purpose,o.encrypted_token,o.attempts FROM auth_service.email_outbox o
            JOIN auth_service.email_action_token t ON t.token_hash=o.token_hash
            WHERE o.sent_at IS NULL AND o.next_attempt_at<=? AND t.consumed_at IS NULL AND t.expires_at>?
            ORDER BY o.created_at FOR UPDATE OF o SKIP LOCKED LIMIT 1""",
            (rs,i)->new Pending(rs.getObject(1,UUID.class),rs.getString(2),rs.getString(3),rs.getBytes(4),rs.getInt(5)),now,now);
        if(rows.isEmpty()) return;
        Pending item=rows.get(0);
        try {
            String token=new String(crypt(Cipher.DECRYPT_MODE,item.id(),item.email(),item.purpose(),item.encrypted()),StandardCharsets.US_ASCII);
            String url=origin+"/app/email-action?purpose="+item.purpose()+"#token="+token;
            SimpleMailMessage message=new SimpleMailMessage(); message.setFrom(from); message.setTo(item.email());
            message.setSubject(item.purpose().equals("verify") ? "레시픽 이메일 확인" : "레시픽 비밀번호 재설정");
            message.setText("아래 링크를 열어 요청을 완료하세요. 요청하지 않았다면 이 메일을 무시하세요.\n\n"+url);
            mail.send(message);
            db.update("DELETE FROM auth_service.email_outbox WHERE id=?", item.id());
        } catch (Exception failure) {
            // Do not log provider exceptions: they may contain addresses, credentials or tokens.
            long delay=Math.min(300, 5L << Math.min(item.attempts(),6));
            db.update("UPDATE auth_service.email_outbox SET attempts=attempts+1,next_attempt_at=? WHERE id=?", Timestamp.from(clock.instant().plusSeconds(delay)),item.id());
        }
    }
}
