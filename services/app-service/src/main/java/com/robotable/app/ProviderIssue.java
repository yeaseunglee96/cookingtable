package com.robotable.app;

import java.util.Locale;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import com.anthropic.errors.AnthropicException;
import com.anthropic.errors.AnthropicServiceException;

/**
 * S15P31E109-769: 바깥 서비스(Anthropic·YouTube·Google 음성)가 거절하거나 실패했을 때 "무엇이 막혔는지"를 한 곳에서 가른다.
 * 전에는 크레딧이 떨어져도, 하루 올리기 한도가 차도, 목소리가 안 나와도 사용자는 "올리지 못했어요" 한 줄만 보았고 운영자는 알 길이 없었다.
 * <ul>
 * <li>{@link Issue#code()}: 앱이 받는 오류 코드(서로 달라야 앱이 알맞은 말을 한다), {@link Issue#notice()}: 사용자에게 보일 쉬운 말</li>
 * <li>{@link Issue#stage()}·{@link #adminText}: 관리자 오류 리포트(error_report)에 남는 서비스·종류와 한 줄 설명 ({@link ErrorReports#fromProvider})</li>
 * </ul>
 * 사용자·토큰·요청 내용은 여기에 넣지 않는다. 서비스가 돌려준 글은 판별에만 쓰고 어디에도 저장하지 않는다.
 */
final class ProviderIssue {
    private ProviderIssue() { }

    static final String ANTHROPIC = "anthropic", YOUTUBE = "youtube", GOOGLE_TTS = "google_tts";
    static final String BILLING = "billing", QUOTA = "quota", RATE_LIMIT = "rate_limit", OVERLOADED = "overloaded", AUTH = "auth", UNAVAILABLE = "unavailable";

    /**
     * 앱에 보이는 말. 응답(provider_error.message, youtube_quota 의 message)에도 실어 보내지만 앱은 코드로 같은 글을 고른다(앱의 readsteps.ts·publishnotice.ts 와 맞춰 둠).
     * 서버 글을 먼저 쓰는 것은 숏폼의 voice_notice 뿐이다.
     */
    static final String NOTICE_BLOCKED = "AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요.";
    static final String NOTICE_BUSY = "지금 사용자가 많아요. 잠시 뒤 다시 해 주세요.";
    static final String NOTICE_YOUTUBE_QUOTA = "오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요.";

    /**
     * provider: 어느 서비스(anthropic·youtube·google_tts), kind: 무엇이(billing 결제·크레딧, quota 하루 한도, rate_limit 429, overloaded 529, auth 키·권한,
     * unavailable 서버 오류·연결 실패, http_NNN 그 밖의 응답), http: 서비스가 답한 상태 코드(0 = 답 자체가 없음),
     * code: 앱이 받는 코드, notice: 사용자에게 할 말(없으면 "": 앱이 평소 안내를 쓴다).
     */
    record Issue(String provider, String kind, int http, String code, String notice) {
        /** 관리자 오류 리포트의 단계 칸: 같은 서비스·종류끼리 한 묶음이 된다 */
        String stage() { return "provider:" + provider + ":" + kind; }
        String admin() { return adminText(this); }
    }

    /** 사용자가 알아들을 수 있는 이유로 바깥 서비스가 거절했다: {"error": code, "message": notice} 로 답한다 */
    static final class Refusal extends RuntimeException {
        final Issue issue;
        final HttpStatus status;
        Refusal(Issue issue, HttpStatus status) { super(issue.code(), null, false, false); this.issue = issue; this.status = status; }
    }

    @RestControllerAdvice
    static class Advice {
        @ExceptionHandler(Refusal.class)
        ResponseEntity<Map<String, Object>> refused(Refusal r) {
            return ResponseEntity.status(r.status).body(Map.of("error", r.issue.code(), "message", r.issue.notice()));
        }
    }

    // ---------- Anthropic ----------
    /**
     * Claude 호출이 던진 예외를 가른다. 서비스가 답한 거절이 아니면(우리 코드 오류 등) null: 다른 곳에서 하던 대로 처리한다.
     * 답을 못 받은 연결 실패·시간 초과는 unavailable.
     */
    static Issue anthropic(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause() == t ? null : t.getCause()) {
            if (t instanceof AnthropicServiceException s) return anthropic(s.statusCode(), errorType(s), bodyText(s));
            // 답을 못 받았다(연결 실패·시간 초과·읽을 수 없는 응답): SDK 가 AnthropicException 으로 감싸 준 것만. 다른 모델 길(예: Runpod 의 OpenAI 호환 주소)의 오류는 여기서 가르지 않는다
            if (t instanceof AnthropicException) return anthropic(0, "", "");
        }
        return null;
    }

    /** 상태 코드·오류 종류(error.type)·본문으로 가른다. 본문은 판별에만 쓴다. */
    static Issue anthropic(int status, String type, String body) {
        String t = type == null ? "" : type.toLowerCase(Locale.ROOT), b = body == null ? "" : body.toLowerCase(Locale.ROOT);
        // 크레딧이 떨어지면 400 invalid_request_error "Your credit balance is too low ..." 로 온다(신형은 402 billing_error). 한도를 정해 둔 조직의 "usage limits" 도 같은 쪽
        if (status == 402 || t.equals("billing_error") || b.contains("credit balance") || b.contains("usage limits")) return claude(BILLING, status);
        if (status == 401 || status == 403 || t.equals("authentication_error") || t.equals("permission_error")) return claude(AUTH, status);
        if (status == 429 || t.equals("rate_limit_error")) return claude(RATE_LIMIT, status);
        if (status == 529 || t.equals("overloaded_error")) return claude(OVERLOADED, status);
        if (status == 0 || status == 408 || status >= 500 || t.equals("api_error") || t.equals("timeout_error")) return claude(UNAVAILABLE, status);
        // 400·404·413·422: 우리가 보낸 요청이나 모델 이름이 맞지 않는다(모델이 내려가면 404). 사용자에게 할 말은 없지만 운영자는 알아야 한다
        return claude("http_" + status, status);
    }

    /** 종류 하나의 코드와 말(코드는 서로 달라야 앱이 알맞은 말을 고른다). 거절 사유가 아닌 종류(http_NNN)는 provider_error */
    private static Issue claude(String kind, int http) {
        return switch (kind) {
            case BILLING -> new Issue(ANTHROPIC, kind, http, "provider_billing", NOTICE_BLOCKED);
            case AUTH -> new Issue(ANTHROPIC, kind, http, "provider_auth", NOTICE_BLOCKED);
            case RATE_LIMIT -> new Issue(ANTHROPIC, kind, http, "provider_rate_limited", NOTICE_BUSY);
            case OVERLOADED -> new Issue(ANTHROPIC, kind, http, "provider_overloaded", NOTICE_BUSY);
            case UNAVAILABLE -> new Issue(ANTHROPIC, kind, http, "provider_unavailable", "");
            default -> new Issue(ANTHROPIC, kind, http, "provider_error", "");
        };
    }

    /**
     * read_usage.error 에 남은 글("provider_billing:BadRequestException")에서 그 Issue 를 다시 만든다. 답을 만드는 finish() 가 쓴다. 코드가 아니면 null.
     * 상태 코드는 행에 없어 0 이고, 종류가 http_NNN 인 것은 "other" 로 돌아온다(앱은 code 만 본다).
     */
    static Issue anthropicByCode(String error) {
        String code = error == null ? "" : error.split(":", 2)[0];
        return switch (code) {
            case "provider_billing" -> claude(BILLING, 0);
            case "provider_auth" -> claude(AUTH, 0);
            case "provider_rate_limited" -> claude(RATE_LIMIT, 0);
            case "provider_overloaded" -> claude(OVERLOADED, 0);
            case "provider_unavailable" -> claude(UNAVAILABLE, 0);
            case "provider_error" -> claude("other", 0);
            default -> null;
        };
    }

    private static String errorType(AnthropicServiceException s) {
        try { return s.errorType().map(x -> x.asString()).orElse(""); } catch (RuntimeException e) { return ""; }
    }

    private static String bodyText(AnthropicServiceException s) {
        try { return String.valueOf(s.body()); } catch (RuntimeException e) { return ""; }
    }

    // ---------- YouTube ----------
    private static final JsonMapper JSON = JsonMapper.builder().build();

    /**
     * YouTube 올리기가 하루 한도에 걸렸으면 그 일(403 quotaExceeded·dailyLimitExceeded, 채널의 uploadLimitExceeded), 아니면 null.
     * 올리기 한 번이 한도 1600 중 큰 몫이라(기본 하루 1만 단위) 하루 예닐곱 번이면 찬다.
     */
    static Issue youtube(int status, String body) {
        if (status != 403 && status != 429) return null;
        String b = reasons(body);
        if (b.contains("quotaexceeded") || b.contains("dailylimitexceeded") || b.contains("uploadlimitexceeded"))
            return new Issue(YOUTUBE, QUOTA, status, "youtube_quota", NOTICE_YOUTUBE_QUOTA);
        return null;
    }

    /** Google API 오류 본문의 error.errors[].reason 들을 소문자로 이은 글. 읽을 수 없으면 본문 전체(소문자)로 찾는다. */
    static String reasons(String body) {
        if (body == null) return "";
        try {
            JsonNode n = JSON.readTree(body).path("error");
            StringBuilder out = new StringBuilder();
            for (JsonNode x : n.path("errors")) out.append(x.path("reason").asText("")).append(' ');
            out.append(n.path("status").asText("")).append(' ').append(n.path("reason").asText(""));
            if (!out.toString().isBlank()) return out.toString().toLowerCase(Locale.ROOT);
        } catch (RuntimeException ignored) { /* JSON 이 아니면 아래에서 본문으로 찾는다 */ }
        return body.toLowerCase(Locale.ROOT);
    }

    // ---------- Google 음성(Cloud Text-to-Speech) ----------
    /**
     * 음성 한 문장이 실패한 이유가 "이 요청만의 문제"가 아니라 서비스 전체의 일이면 그 일, 아니면 null.
     * 429 한도, 403 결제·사용 막힘(BILLING_DISABLED·SERVICE_DISABLED), 401·키가 틀린 400, 5xx. 글자 하나 때문에 나는 400 은 null.
     */
    static Issue tts(int status, String body) {
        String b = reasons(body), raw = body == null ? "" : body.toLowerCase(Locale.ROOT);
        if (status == 429) return new Issue(GOOGLE_TTS, QUOTA, status, "tts_quota", "");
        if (status == 403 && (b.contains("billing") || raw.contains("billing"))) return new Issue(GOOGLE_TTS, BILLING, status, "tts_billing", "");
        if (status == 401 || status == 403 || (status == 400 && (b.contains("api_key_invalid") || raw.contains("api key not valid"))))
            return new Issue(GOOGLE_TTS, AUTH, status, "tts_auth", "");
        if (status >= 500 || status == 0) return new Issue(GOOGLE_TTS, UNAVAILABLE, status, "tts_unavailable", "");
        return null;
    }

    // ---------- 관리자에게 ----------
    /** 관리자 오류 리포트에 한 줄로 남는 설명(어느 서비스가 왜 막혔고 무엇을 해 볼지). 쉬운 말로 쓴다. */
    static String adminText(Issue i) {
        String what = switch (i.provider()) {
            case ANTHROPIC -> "Anthropic(AI 단계 나누기): " + switch (i.kind()) {
                case BILLING -> "크레딧이 모자라거나 결제에 문제가 있어요. Anthropic 콘솔의 Billing을 확인해 주세요";
                case AUTH -> "API 키가 거절됐어요. 키와 권한을 확인해 주세요";
                case RATE_LIMIT -> "요청 한도에 걸렸어요(429)";
                case OVERLOADED -> "Anthropic 서버가 붐벼요(529)";
                case UNAVAILABLE -> "서버 오류이거나 연결하지 못했어요";
                default -> "예상하지 못한 응답이에요. 모델 이름과 요청 모양을 확인해 주세요";
            };
            case YOUTUBE -> "YouTube 올리기: " + (QUOTA.equals(i.kind()) ? "오늘 올리기 한도를 다 썼어요(quotaExceeded). 내일 다시 풀려요" : "올리지 못했어요");
            case GOOGLE_TTS -> "Google 음성(TTS): " + switch (i.kind()) {
                case BILLING -> "결제가 꺼져 있거나 크레딧이 끝났어요. 숏폼이 소리 없이 만들어져요";
                case QUOTA -> "사용 한도를 넘었어요(429). 숏폼이 소리 없이 만들어져요";
                case AUTH -> "API 키가 맞지 않거나 이 API 사용이 막혀 있어요. 숏폼이 소리 없이 만들어져요";
                default -> "서버가 응답하지 않아요. 숏폼이 소리 없이 만들어져요";
            };
            default -> i.provider() + " " + i.kind();
        };
        return what + (i.http() > 0 ? " (HTTP " + i.http() + ")" : "");
    }
}
