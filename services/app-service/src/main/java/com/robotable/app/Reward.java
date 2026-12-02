package com.robotable.app;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.Map;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Component;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * Shared parts of the reward (cash-equivalent points) feature, S15P31E109-484. The rules live in the database
 * (V11__reward.sql: reward.submit / approve / release_due / request_payout / set_payout_state ...); this class only holds
 * the settings, the account-number sealing and the mapping from a database refusal to an HTTP answer the app can read.
 *
 * Off unless app.reward.enabled=true. Real money is never sent by this code: the only payout provider is "mock".
 */
@Component
class Reward {
    /** an answer the app can act on: HTTP status plus a short machine code in {"error": code} */
    static class Refusal extends RuntimeException {
        final HttpStatus status; final String code;
        Refusal(HttpStatus status, String code) { super(code, null, false, false); this.status = status; this.code = code; }
    }

    final boolean enabled;
    final String provider;
    final long minPayout;
    private final byte[] key;
    private final SecureRandom random = new SecureRandom();

    Reward(@Value("${app.reward.enabled:false}") boolean enabled,
           @Value("${app.reward.payout-provider:none}") String provider,
           @Value("${app.reward.min-payout:5000}") long minPayout,
           @Value("${app.reward.account-key:}") String key) {
        this.enabled = enabled; this.provider = provider; this.minPayout = minPayout;
        this.key = key.isBlank() ? null : Base64.getDecoder().decode(key);
        if (this.key != null && this.key.length != 32) throw new IllegalStateException("app.reward.account-key must be 32 bytes (base64)");
    }

    void requireOn() { if (!enabled) throw new Refusal(HttpStatus.SERVICE_UNAVAILABLE, "rewards_closed"); }

    // ---------- account numbers: AES-256-GCM with a key only the server has, the same scheme as publish tokens ----------
    String seal(String plain) {
        if (key == null) throw new Refusal(HttpStatus.SERVICE_UNAVAILABLE, "payout_not_configured");
        try {
            byte[] iv = new byte[12]; random.nextBytes(iv);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, iv));
            byte[] out = c.doFinal(plain.getBytes(StandardCharsets.UTF_8));
            return Base64.getEncoder().encodeToString(ByteBuffer.allocate(iv.length + out.length).put(iv).put(out).array());
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    String open(String sealed) {
        if (key == null) throw new Refusal(HttpStatus.SERVICE_UNAVAILABLE, "payout_not_configured");
        try {
            byte[] all = Base64.getDecoder().decode(sealed);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, all, 0, 12));
            return new String(c.doFinal(all, 12, all.length - 12), StandardCharsets.UTF_8);
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    /** the database functions refuse with fixed messages; turn them into codes the app can show */
    static Refusal refusal(DataAccessException e) {
        if (e instanceof DuplicateKeyException) return new Refusal(HttpStatus.CONFLICT, "duplicate_video");
        String m = String.valueOf(e.getMostSpecificCause().getMessage());
        if (m.contains("insufficient points")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "insufficient_points");
        if (m.contains("below minimum")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "below_minimum");
        if (m.contains("no verified payout method")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "payout_method_unverified");
        if (m.contains("adult verification required")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "adult_verification_required");
        if (m.contains("budget exhausted")) return new Refusal(HttpStatus.CONFLICT, "budget_exhausted");
        if (m.contains("cannot approve") || m.contains("cannot reject") || m.contains("cannot revoke")) return new Refusal(HttpStatus.CONFLICT, "wrong_state");
        if (m.contains("illegal payout transition")) return new Refusal(HttpStatus.CONFLICT, "wrong_state");
        if (m.contains("bonus already granted")) return new Refusal(HttpStatus.CONFLICT, "bonus_already_granted");
        if (m.contains("record not owned")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "record_not_owned");
        if (m.contains("bonus points out of range")) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "rule_violation");
        if (m.contains("no campaign")) return new Refusal(HttpStatus.NOT_FOUND, "no_campaign");
        if (m.contains("no bonus")) return new Refusal(HttpStatus.NOT_FOUND, "no_bonus");
        if (m.contains("no payout")) return new Refusal(HttpStatus.NOT_FOUND, "no_payout");   // S15P31E109-550: was 500
        // a table CHECK (e.g. 50,000 per video, no negative balance): the server's message language varies, the SQLSTATE does not
        if ("23514".equals(sqlState(e))) return new Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "rule_violation");
        throw e;
    }

    static String sqlState(DataAccessException e) {
        for (Throwable t = e; t != null; t = t.getCause()) if (t instanceof java.sql.SQLException s && s.getSQLState() != null) return s.getSQLState();
        return null;
    }

    @RestControllerAdvice(assignableTypes = {RewardApi.class, RewardAdmin.class, VideoApi.class, AppApi.class})   // VideoApi (S15P31E109-562) answers the same {"error": code}; AppApi (S15P31E109-639) for 410 record_deleted
    static class Answers {
        @ExceptionHandler(Refusal.class)
        ResponseEntity<Map<String, Object>> refused(Refusal r) { return ResponseEntity.status(r.status).body(Map.of("error", r.code)); }
    }
}
