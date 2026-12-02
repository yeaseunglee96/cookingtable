package com.robotable.auth;

import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Health check and daily cleanup.
 *
 * GET /api/auth/healthz says only whether the database answers and a signing key is loaded — no versions, counts or
 * key ids — so it is safe behind the public Nginx path and useful for deploy checks.
 *
 * Cleanup keeps the tables from growing forever: finished login attempts (they expire after 10 minutes), unused app
 * login codes (60 seconds) and refresh
 * tokens that expired more than a day ago. The day of grace keeps a retired token's row while a stolen copy could still
 * be tried, so reuse is still recognised (and the family revoked) instead of looking like an unknown token.
 */
@RestController
@EnableScheduling
public class Housekeeping {
    static final Duration REFRESH_GRACE = Duration.ofDays(1);
    private static final Logger log = LoggerFactory.getLogger(Housekeeping.class);
    private final JdbcTemplate db;
    private final SigningKeys keys;
    private final Clock clock;

    public Housekeeping(JdbcTemplate db, SigningKeys keys, Clock clock) {
        this.db = db;
        this.keys = keys;
        this.clock = clock;
    }

    @GetMapping("/api/auth/healthz")
    public ResponseEntity<Map<String, String>> health() {
        boolean dbOk;
        try {
            dbOk = Integer.valueOf(1).equals(db.queryForObject("SELECT 1", Integer.class));
        } catch (Exception e) {
            dbOk = false;
        }
        boolean keyOk = keys.current() != null && keys.current().isPrivate();
        Map<String, String> out = new LinkedHashMap<>();
        out.put("status", dbOk && keyOk ? "ok" : "unavailable");
        out.put("database", dbOk ? "ok" : "unavailable");
        out.put("signing_key", keyOk ? "ok" : "unavailable");
        return ResponseEntity.status(dbOk && keyOk ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE)
            .cacheControl(CacheControl.noStore()).body(out);
    }

    /** Daily at 04:10 KST, just before the 04:30 KST database backup (the server clock is UTC, so the zone is explicit).
     *  Returns {attempts, refresh tokens, app login codes} removed. */
    @Scheduled(cron = "${auth.cleanup-cron:0 10 4 * * *}", zone = "Asia/Seoul")
    public int[] cleanup() {
        Timestamp now = Timestamp.from(clock.instant());
        int attempts = db.update("DELETE FROM auth_service.oauth_attempt WHERE expires_at < ?", now);
        int tokens = db.update("DELETE FROM auth_service.refresh_token WHERE expires_at < ?", Timestamp.from(clock.instant().minus(REFRESH_GRACE)));
        int appCodes = db.update("DELETE FROM auth_service.app_login_code WHERE expires_at < ?", now);
        if (attempts + tokens + appCodes > 0)
            log.info("cleanup removed {} login attempts, {} expired refresh tokens and {} app login codes", attempts, tokens, appCodes);
        return new int[] {attempts, tokens, appCodes};
    }
}
