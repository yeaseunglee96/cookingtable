package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-769: when an Instagram link ends and what the app is told about it. A Meta long-lived token lasts about 60 days; the production row said
 * 2036-10-31 (3650 days) because Meta's answer had no expires_in and the code filled in ten years. Pure: no database, no call to Meta.
 */
class InstagramExpiryTest {
    static final JsonMapper JSON = JsonMapper.builder().build();
    static final Instant NOW = Instant.parse("2026-11-13T06:00:00Z");

    @Test void metasOwnExpiresInIsUsedLessAMinute() {
        var answer = JSON.readTree("{\"access_token\":\"x\",\"token_type\":\"bearer\",\"expires_in\":5183944}");
        assertEquals(NOW.plusSeconds(5183944 - 60), InstagramPublish.linkEnd(answer, NOW));
    }

    @Test void withoutExpiresInTheLinkEndsInSixtyDaysLessAMargin_neverTenYears() {
        Instant end = InstagramPublish.linkEnd(JSON.readTree("{\"access_token\":\"x\"}"), NOW);
        assertEquals(NOW.plus(Duration.ofDays(58)), end, "60 days, less the 2-day margin");
        assertTrue(end.isBefore(NOW.plus(Duration.ofDays(60))), "never later than the usual 60 days");
        // the answers that mean 'not given': zero, negative, not a number, no body at all
        for (String body : new String[] {"{\"expires_in\":0}", "{\"expires_in\":-5}", "{\"expires_in\":\"soon\"}", "{}"})
            assertEquals(end, InstagramPublish.linkEnd(JSON.readTree(body), NOW), body);
        assertEquals(end, InstagramPublish.linkEnd(null, NOW));
        assertEquals(Duration.ofDays(60), InstagramPublish.FALLBACK_LIFETIME);
        assertEquals(Duration.ofDays(7), InstagramPublish.RECONNECT_SOON);
    }

    @Test void aShortAnswerIsNotStretched() {
        // when the exchange for a long-lived token failed, the short one's own hour is what is kept, so the status says so soon
        assertEquals(NOW.plusSeconds(3600 - 60), InstagramPublish.linkEnd(JSON.readTree("{\"expires_in\":3600}"), NOW));
        assertEquals(NOW.plusSeconds(60), InstagramPublish.linkEnd(JSON.readTree("{\"expires_in\":30}"), NOW), "never in the past");
    }

    static Map<String, Object> view(Instant expiresAt) { return InstagramPublish.view(true, "@cook", expiresAt, NOW); }

    @Test void noLinkAtAllIsNeitherConnectedNorExpired() {
        var v = InstagramPublish.view(true, null, null, NOW);
        assertEquals(false, v.get("connected"));
        assertEquals(false, v.get("expired"), "nothing was ever linked: the app says 'connect', not 'ended'");
        assertEquals(false, v.get("reconnect_soon"));
        assertEquals(0L, v.get("days_left"));
        assertEquals("", v.get("account"));
        assertEquals("", v.get("expires_at"));
        assertEquals(true, v.get("available"));
    }

    @Test void aLinkWithManyDaysLeftIsJustConnected() {
        var v = view(NOW.plus(Duration.ofDays(50)).plusSeconds(3600));
        assertEquals(true, v.get("connected"));
        assertEquals(false, v.get("expired"));
        assertEquals(false, v.get("reconnect_soon"));
        assertEquals(50L, v.get("days_left"));
        assertEquals("@cook", v.get("account"));
        assertEquals(NOW.plus(Duration.ofDays(50)).plusSeconds(3600).toString(), v.get("expires_at"));
    }

    @Test void theReconnectSignalComesSevenDaysBeforeTheEnd() {
        assertEquals(false, view(NOW.plus(Duration.ofDays(7)).plusSeconds(1)).get("reconnect_soon"), "just over seven days: not yet");
        var seven = view(NOW.plus(Duration.ofDays(7)));
        assertEquals(true, seven.get("reconnect_soon"));
        assertEquals(7L, seven.get("days_left"));
        var six = view(NOW.plus(Duration.ofDays(6)).plusSeconds(12 * 3600));
        assertEquals(true, six.get("reconnect_soon"));
        assertEquals(6L, six.get("days_left"), "whole days left, so the line reads '6일 뒤'");
        var hours = view(NOW.plus(Duration.ofHours(20)));
        assertEquals(true, hours.get("connected"));
        assertEquals(true, hours.get("reconnect_soon"));
        assertEquals(0L, hours.get("days_left"), "under a day: the app says it ends today");
    }

    @Test void aLinkThatEndedIsExpiredFromTheFirstSecond_notAfterAFullDay() {
        // the old status counted truncated days, so for the first 24 hours after the end it still answered "connected" while posting answered 428
        for (Duration ago : new Duration[] {Duration.ZERO, Duration.ofSeconds(1), Duration.ofHours(3), Duration.ofDays(30)}) {
            var v = view(NOW.minus(ago));
            assertEquals(false, v.get("connected"), "ended " + ago + " ago");
            assertEquals(true, v.get("expired"), "ended " + ago + " ago");
            assertEquals(false, v.get("reconnect_soon"));
            assertEquals(0L, v.get("days_left"));
            assertEquals("@cook", v.get("account"), "the account stays so the app can say which one ended");
        }
    }

    @Test void aLinkIsNeverTakenToEndLaterThan60DaysAfterItWasMade() {
        Instant made = Instant.parse("2026-11-03T07:05:15Z");
        // the production row: made 2026-11-03, stored as ending 2036-10-31
        assertEquals(Instant.parse("2027-01-02T07:05:15Z"), InstagramPublish.effectiveEnd(Instant.parse("2036-10-31T07:05:15Z"), made));
        assertEquals(Instant.parse("2026-12-31T07:05:15Z"), InstagramPublish.effectiveEnd(Instant.parse("2026-12-31T07:05:15Z"), made), "an earlier end (what a new link stores) stays");
        assertEquals(Instant.parse("2027-01-02T07:05:15Z"), InstagramPublish.effectiveEnd(Instant.parse("2027-01-02T07:05:15Z"), made), "exactly 60 days stays");
        assertEquals(Instant.parse("2027-01-02T07:05:15Z"), InstagramPublish.effectiveEnd(Instant.parse("2027-01-02T07:05:16Z"), made), "one second over is cut back");
        assertEquals(Instant.parse("2036-10-31T07:05:15Z"), InstagramPublish.effectiveEnd(Instant.parse("2036-10-31T07:05:15Z"), null), "no made time: nothing to cap by, as stored");
        // what the app sees for the production row on 2026-11-13: 50 days left (not 3640), no reconnect signal yet
        var v = InstagramPublish.view(true, "@cook", InstagramPublish.effectiveEnd(Instant.parse("2036-10-31T07:05:15Z"), made), Instant.parse("2026-11-13T07:00:00Z"));
        assertEquals(true, v.get("connected"));
        assertEquals(false, v.get("reconnect_soon"));
        assertEquals(50L, v.get("days_left"));
        // the same row on 2026-12-27 (6 days left): the signal is on
        var soon = InstagramPublish.view(true, "@cook", InstagramPublish.effectiveEnd(Instant.parse("2036-10-31T07:05:15Z"), made), Instant.parse("2026-12-27T07:00:00Z"));
        assertEquals(true, soon.get("reconnect_soon"));
        assertEquals(6L, soon.get("days_left"));
    }

    // ---------- Meta says the token is no good ----------
    static final String EXPIRED_TOKEN = "{\"error\":{\"message\":\"Error validating access token: Session has expired\",\"type\":\"OAuthException\",\"code\":190,\"error_subcode\":463}}";

    InstagramPublish metaAnswers(String answer) {
        return new InstagramPublish(null, null, null, "app", "secret", "cfg", "", "") {
            @Override JsonNode post(String url, String form, String token) { return JSON.readTree(answer); }
        };
    }

    @Test void metasErrorCode190MeansTheTokenIsNoGood_otherRefusalsStayA502() {
        assertTrue(InstagramPublish.tokenRefused(JSON.readTree(EXPIRED_TOKEN)));
        assertFalse(InstagramPublish.tokenRefused(JSON.readTree("{\"error\":{\"code\":100,\"message\":\"Invalid parameter\"}}")));
        assertFalse(InstagramPublish.tokenRefused(JSON.readTree("{\"id\":\"123\"}")));
        assertFalse(InstagramPublish.tokenRefused(null));

        var link = new InstagramPublish.Link("t", "ig1", "@cook");
        var ig = metaAnswers(EXPIRED_TOKEN);
        // both calls that can find out (making the container, publishing it) end the link the same way: 428, like an ended link
        var e1 = assertThrows(InstagramPublish.TokenRefused.class, () -> ig.create(link, "x"));
        assertEquals(HttpStatus.PRECONDITION_REQUIRED, e1.getStatusCode());
        assertThrows(InstagramPublish.TokenRefused.class, () -> ig.finish(UUID.randomUUID(), link, "container", null, "instagram"));
        var other = metaAnswers("{\"error\":{\"code\":100,\"message\":\"Invalid parameter\"}}");
        var e2 = assertThrows(ResponseStatusException.class, () -> other.create(link, "x"));
        assertEquals(HttpStatus.BAD_GATEWAY, e2.getStatusCode());
        assertFalse(e2 instanceof InstagramPublish.TokenRefused);
    }

    @Test void theFieldsTheOldAppReadsAreStillThere() {
        var v = view(NOW.plus(Duration.ofDays(3)));
        for (String key : new String[] {"available", "connected", "account", "days_left"}) assertTrue(v.containsKey(key), key);
        assertInstanceOf(Number.class, v.get("days_left"));
    }
}
