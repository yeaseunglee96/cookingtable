package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.IOException;
import java.net.SocketTimeoutException;
import java.util.Map;
import java.util.Set;

import org.junit.jupiter.api.Test;

import com.anthropic.core.JsonValue;
import com.anthropic.core.http.Headers;
import com.anthropic.errors.AnthropicIoException;
import com.anthropic.errors.BadRequestException;
import com.anthropic.errors.InternalServerException;
import com.anthropic.errors.NotFoundException;
import com.anthropic.errors.PermissionDeniedException;
import com.anthropic.errors.RateLimitException;
import com.anthropic.errors.UnauthorizedException;
import com.anthropic.errors.UnexpectedStatusCodeException;

/**
 * S15P31E109-769: what the outside services' refusals mean. The exceptions are built with the SDK's own builders from the bodies Anthropic documents
 * (no call is made), the YouTube and Google voice answers are the JSON those APIs send. Pure: no database.
 */
class ProviderIssueTest {
    static final Headers NONE = Headers.builder().build();
    static JsonValue error(String type, String message) { return JsonValue.from(Map.of("type", "error", "error", Map.of("type", type, "message", message))); }

    static final String NO_CREDIT = "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits.";

    // ---------- Anthropic ----------
    @Test void creditGoneIsBillingWhetherItComesAs400Or402() {
        var as400 = ProviderIssue.anthropic(BadRequestException.builder().headers(NONE).body(error("invalid_request_error", NO_CREDIT)).build());
        assertEquals(ProviderIssue.ANTHROPIC, as400.provider());
        assertEquals("billing", as400.kind());
        assertEquals("provider_billing", as400.code());
        assertEquals(400, as400.http());
        assertEquals("AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요.", as400.notice());

        var as402 = ProviderIssue.anthropic(UnexpectedStatusCodeException.builder().statusCode(402).headers(NONE).body(error("billing_error", "There's an issue with your billing or payment details.")).build());
        assertEquals("billing", as402.kind());
        assertEquals(402, as402.http());

        // an organisation that set a spending limit is told "usage limits", also a stop that waits for the people who run the account
        var limit = ProviderIssue.anthropic(BadRequestException.builder().headers(NONE).body(error("invalid_request_error", "You have reached your specified API usage limits. You will regain access on 2026-12-01 at 00:00 UTC.")).build());
        assertEquals("billing", limit.kind());
    }

    @Test void aBadKeyOrNoPermissionIsAuth() {
        var bad = ProviderIssue.anthropic(UnauthorizedException.builder().headers(NONE).body(error("authentication_error", "invalid x-api-key")).build());
        assertEquals("auth", bad.kind());
        assertEquals("provider_auth", bad.code());
        assertEquals(401, bad.http());
        assertEquals(ProviderIssue.NOTICE_BLOCKED, bad.notice(), "the person cannot fix a key: they are told the team is on it");
        var denied = ProviderIssue.anthropic(PermissionDeniedException.builder().headers(NONE).body(error("permission_error", "Your API key does not have permission to use the specified resource.")).build());
        assertEquals("auth", denied.kind());
        assertEquals(403, denied.http());
    }

    @Test void rateLimitAndOverloadAreTwoCodesWithTheSameWordsForThePerson() {
        var rate = ProviderIssue.anthropic(RateLimitException.builder().headers(NONE).body(error("rate_limit_error", "Number of request tokens has exceeded your per-minute rate limit")).build());
        assertEquals("rate_limit", rate.kind());
        assertEquals("provider_rate_limited", rate.code());
        assertEquals(429, rate.http());
        // 529 is not a class of its own in the SDK: it arrives as a server error with that status
        var busy = ProviderIssue.anthropic(InternalServerException.builder().statusCode(529).headers(NONE).body(error("overloaded_error", "Overloaded")).build());
        assertEquals("overloaded", busy.kind());
        assertEquals("provider_overloaded", busy.code());
        assertEquals(529, busy.http());
        assertEquals("지금 사용자가 많아요. 잠시 뒤 다시 해 주세요.", rate.notice());
        assertEquals(rate.notice(), busy.notice());
        assertNotEquals(rate.code(), busy.code(), "the codes stay apart so the admin can tell them apart");
    }

    @Test void theFourReasonsEachHaveTheirOwnCode() {
        var codes = Set.of(
            ProviderIssue.anthropic(402, "billing_error", "").code(), ProviderIssue.anthropic(401, "", "").code(),
            ProviderIssue.anthropic(429, "", "").code(), ProviderIssue.anthropic(529, "", "").code());
        assertEquals(Set.of("provider_billing", "provider_auth", "provider_rate_limited", "provider_overloaded"), codes);
    }

    @Test void aServerErrorOrADeadConnectionIsNotedButHasNoWordsForThePerson() {
        var oops = ProviderIssue.anthropic(InternalServerException.builder().statusCode(500).headers(NONE).body(error("api_error", "Internal server error")).build());
        assertEquals("unavailable", oops.kind());
        assertEquals("", oops.notice(), "the app keeps its usual 'could not read it' words");
        var io = ProviderIssue.anthropic(new AnthropicIoException("connect failed", new SocketTimeoutException("slow")));
        assertEquals("unavailable", io.kind());
        assertEquals(0, io.http(), "no answer at all");
        assertEquals("unavailable", ProviderIssue.anthropic(new RuntimeException("wrapped", new AnthropicIoException("reset"))).kind(), "a cause is looked at too");
        // another model path (an OpenAI-compatible endpoint of our own) is not Anthropic's: its connection errors are not sorted here
        assertNull(ProviderIssue.anthropic(new IOException("reset")));
        assertNull(ProviderIssue.anthropic(new RuntimeException("wrapped", new SocketTimeoutException("slow"))));
    }

    @Test void aModelThatIsGoneOrAPickyRequestIsKeptAsItsOwnStatus() {
        var gone = ProviderIssue.anthropic(NotFoundException.builder().headers(NONE).body(error("not_found_error", "model: claude-sonnet-5-5")).build());
        assertEquals("http_404", gone.kind());
        assertEquals("provider_error", gone.code());
        assertEquals("", gone.notice());
        assertEquals("provider:anthropic:http_404", gone.stage());
        assertEquals("http_400", ProviderIssue.anthropic(400, "invalid_request_error", "image too large").kind(), "a 400 about something else than credit stays a 400");
    }

    @Test void aBugOfOursIsNotAProviderIssue() {
        assertNull(ProviderIssue.anthropic(new IllegalStateException("boom")));
        assertNull(ProviderIssue.anthropic(new NullPointerException()));
        assertNull(ProviderIssue.anthropic(null));
    }

    @Test void aCodeKeptInTheUsageRowGivesBackTheSameWordsForTheApp() {
        // finish() rebuilds the answer from read_usage.error ("provider_billing:BadRequestException"), so the codes and the words have to round-trip
        for (var original : java.util.List.of(ProviderIssue.anthropic(402, "billing_error", ""), ProviderIssue.anthropic(401, "", ""), ProviderIssue.anthropic(429, "", ""),
                ProviderIssue.anthropic(529, "", ""), ProviderIssue.anthropic(503, "", ""), ProviderIssue.anthropic(404, "not_found_error", ""))) {
            var back = ProviderIssue.anthropicByCode(original.code() + ":BadRequestException");
            assertEquals(original.provider(), back.provider());
            assertEquals(original.code(), back.code());
            assertEquals(original.notice(), back.notice());
            assertEquals(original.code().equals("provider_error") ? "other" : original.kind(), back.kind());
        }
        assertEquals("other", ProviderIssue.anthropicByCode("provider_error").kind());
        assertNull(ProviderIssue.anthropicByCode("BadRequestException"), "an ordinary error text is not a code");
        assertNull(ProviderIssue.anthropicByCode("reserved"));
        assertNull(ProviderIssue.anthropicByCode(""));
        assertNull(ProviderIssue.anthropicByCode(null));
    }

    // ---------- YouTube ----------
    static final String QUOTA = "{\"error\":{\"code\":403,\"message\":\"The request cannot be completed because you have exceeded your <a href=\\\"/youtube/v3/getting-started#quota\\\">quota</a>.\","
        + "\"errors\":[{\"message\":\"The request cannot be completed because you have exceeded your quota.\",\"domain\":\"youtube.quota\",\"reason\":\"quotaExceeded\"}]}}";

    @Test void todaysUploadQuotaIsOneCodeWithPlainWords() {
        var q = ProviderIssue.youtube(403, QUOTA);
        assertEquals(ProviderIssue.YOUTUBE, q.provider());
        assertEquals("quota", q.kind());
        assertEquals("youtube_quota", q.code());
        assertEquals("오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요.", q.notice());
        assertEquals("youtube_quota", ProviderIssue.youtube(403, QUOTA.replace("quotaExceeded", "dailyLimitExceeded")).code());
        assertEquals("youtube_quota", ProviderIssue.youtube(403, QUOTA.replace("quotaExceeded", "uploadLimitExceeded")).code(), "a channel's own daily upload cap says the same");
        assertEquals("youtube_quota", ProviderIssue.youtube(429, QUOTA).code());
        assertEquals("youtube_quota", ProviderIssue.youtube(403, "<html>quotaExceeded</html>").code(), "not JSON: the words are looked for in the text");
    }

    @Test void otherYouTubeRefusalsAreNotTakenForTheQuota() {
        assertNull(ProviderIssue.youtube(403, "{\"error\":{\"code\":403,\"errors\":[{\"reason\":\"forbidden\"}]}}"), "forbidden is not the quota");
        assertNull(ProviderIssue.youtube(403, "{\"error\":{\"code\":403,\"errors\":[{\"reason\":\"youtubeSignupRequired\"}]}}"));
        assertNull(ProviderIssue.youtube(401, QUOTA), "the status has to be 403 or 429");
        assertNull(ProviderIssue.youtube(500, "{}"));
        assertNull(ProviderIssue.youtube(403, null));
        assertNull(ProviderIssue.youtube(403, ""));
    }

    // ---------- Google 음성 ----------
    @Test void googleVoiceTroubleOfTheServiceIsToldApartFromABadLine() {
        assertEquals("quota", ProviderIssue.tts(429, "{\"error\":{\"status\":\"RESOURCE_EXHAUSTED\"}}").kind());
        assertEquals("billing", ProviderIssue.tts(403, "{\"error\":{\"code\":403,\"message\":\"This API method requires billing to be enabled.\",\"status\":\"PERMISSION_DENIED\","
            + "\"details\":[{\"reason\":\"BILLING_DISABLED\"}]}}").kind());
        assertEquals("auth", ProviderIssue.tts(403, "{\"error\":{\"code\":403,\"message\":\"Cloud Text-to-Speech API has not been used in project 1 before or it is disabled.\",\"status\":\"PERMISSION_DENIED\"}}").kind());
        assertEquals("auth", ProviderIssue.tts(400, "{\"error\":{\"code\":400,\"message\":\"API key not valid. Please pass a valid API key.\",\"status\":\"INVALID_ARGUMENT\"}}").kind());
        assertEquals("auth", ProviderIssue.tts(401, "{}").kind());
        assertEquals("unavailable", ProviderIssue.tts(503, "{}").kind());
        assertEquals("unavailable", ProviderIssue.tts(0, null).kind(), "no answer at all");
        // one line the voice cannot say is that line's problem, not the service's: nothing to tell the admin
        assertNull(ProviderIssue.tts(400, "{\"error\":{\"code\":400,\"message\":\"Invalid text\",\"status\":\"INVALID_ARGUMENT\"}}"));
        assertNull(ProviderIssue.tts(400, "{}"));
        assertNull(ProviderIssue.tts(404, "{}"));
    }

    @Test void theShortVoiceWordsForThePerson() {
        assertEquals("목소리를 만들지 못해 소리 없이 만들었어요", ShortVoice.notice("error"));
        assertEquals("목소리가 일부 단계에서만 들어갔어요", ShortVoice.notice("partial"));
        assertEquals("오늘 목소리 사용량을 다 써서 소리 없이 만들었어요", ShortVoice.notice("limit"));
        assertEquals("아직 목소리를 쓸 수 없어서 소리 없이 만들었어요", ShortVoice.notice("off"));
        assertEquals("", ShortVoice.notice("ok"));
        assertEquals("", ShortVoice.notice(null));
    }

    // ---------- 관리자에게 ----------
    @Test void theAdminLineNamesTheServiceTheReasonAndTheStatusInKorean() {
        String billing = ProviderIssue.anthropic(400, "invalid_request_error", NO_CREDIT).admin();
        assertTrue(billing.startsWith("Anthropic(AI 단계 나누기): 크레딧이 모자라거나"), billing);
        assertTrue(billing.endsWith("(HTTP 400)"), billing);
        assertTrue(ProviderIssue.youtube(403, QUOTA).admin().contains("quotaExceeded"));
        assertTrue(ProviderIssue.tts(403, "billing").admin().startsWith("Google 음성(TTS): 결제가"), "a short without its voice is said in the line too");
        assertFalse(ProviderIssue.anthropic(0, "", "").admin().contains("HTTP"), "no status when there was no answer");
        assertEquals("provider:google_tts:billing", ProviderIssue.tts(403, "billing").stage());
    }
}
