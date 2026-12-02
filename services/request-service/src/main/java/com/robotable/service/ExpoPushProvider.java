package com.robotable.service;

import java.io.IOException;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.Map;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Sends one minimal notification to Expo. An accepted ticket is not a delivery receipt. */
@Component
final class ExpoPushProvider implements AnalysisNotifications.Provider {
    static final URI OFFICIAL_ENDPOINT=URI.create("https://exp.host/--/api/v2/push/send");
    static final URI OFFICIAL_RECEIPTS=URI.create("https://exp.host/--/api/v2/push/getReceipts");
    record Receipt(boolean found,String status,String error) {}
    enum FailureKind { RETRYABLE, PERMANENT, AMBIGUOUS, DEVICE_NOT_REGISTERED }
    static final class SendFailure extends Exception {
        final FailureKind kind;
        final String code;
        SendFailure(FailureKind kind,String code) { super(code);this.kind=kind;this.code=code; }
    }
    private static final JsonMapper JSON=JsonMapper.builder().build();
    private final HttpClient http;
    private final URI endpoint;
    private final URI receiptsEndpoint;
    private final Duration timeout;
    private final String accessToken;
    private final boolean enabled;

    @Autowired ExpoPushProvider(@Value("${service.analysis-push-enabled:false}") boolean enabled,
                     @Value("${service.expo-push-access-token:}") String accessToken,
                     @Value("${service.expo-push-timeout-ms:10000}") long timeoutMs) {
        this(enabled,accessToken,Duration.ofMillis(timeoutMs),OFFICIAL_ENDPOINT,OFFICIAL_RECEIPTS,
             HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build());
    }
    // Only synthetic tests can replace the fixed production endpoint.
    ExpoPushProvider(boolean enabled,String accessToken,Duration timeout,URI endpoint,HttpClient http) {
        this(enabled,accessToken,timeout,endpoint,endpoint.resolve("getReceipts"),http);
    }
    ExpoPushProvider(boolean enabled,String accessToken,Duration timeout,URI endpoint,URI receiptsEndpoint,HttpClient http) {
        if(timeout.isZero()||timeout.isNegative()||timeout.compareTo(Duration.ofSeconds(60))>0)
            throw new IllegalArgumentException("expo_push_timeout_invalid");
        this.enabled=enabled;this.accessToken=accessToken==null?"":accessToken.strip();
        this.timeout=timeout;this.endpoint=endpoint;this.receiptsEndpoint=receiptsEndpoint;this.http=http;
    }
    @Override public boolean configured() { return enabled; }

    @Override public String send(String token,String requestId) throws SendFailure { return send(token,requestId,"ready"); }
    @Override public String send(String token,String requestId,String kind) throws SendFailure {
        if(!enabled) throw new SendFailure(FailureKind.PERMANENT,"expo_push_disabled");
        final String payload;
        try {
            var words=AnalysisNotifications.words(kind,requestId);
            payload=JSON.writeValueAsString(Map.of("to",token,"title",words.title(),
                "body",words.body(),"data",Map.of("request_id",requestId,"kind","failed".equals(kind)?"failed":"ready")));
        } catch(Exception e) { throw new SendFailure(FailureKind.PERMANENT,"payload_invalid"); }
        final HttpResponse<String> response=post(endpoint,payload);
        int status=response.statusCode();
        if(status==408)
            throw new SendFailure(FailureKind.AMBIGUOUS,"http_408");
        if(status==429||status>=500)
            throw new SendFailure(FailureKind.RETRYABLE,"http_"+status);
        if(status!=200)
            throw new SendFailure(FailureKind.PERMANENT,"http_"+status);
        try {
            JsonNode root=JSON.readTree(response.body());
            JsonNode data=root.path("data");
            if(data.isArray()) {
                if(data.size()!=1) throw new SendFailure(FailureKind.AMBIGUOUS,"ticket_count_invalid");
                data=data.get(0);
            }
            String ticketStatus=data.path("status").asText("");
            if("ok".equals(ticketStatus) && !data.path("id").asText("").isBlank()) return data.path("id").asText();
            if("error".equals(ticketStatus)) {
                String error=data.path("details").path("error").asText("ticket_error");
                if("DeviceNotRegistered".equals(error))
                    throw new SendFailure(FailureKind.DEVICE_NOT_REGISTERED,error);
                if("MessageRateExceeded".equals(error))
                    throw new SendFailure(FailureKind.RETRYABLE,error);
                throw new SendFailure(FailureKind.PERMANENT,error.replaceAll("[^A-Za-z0-9_]","_"));
            }
            throw new SendFailure(FailureKind.AMBIGUOUS,"ticket_unrecognized");
        } catch(SendFailure e) { throw e; }
          catch(Exception e) { throw new SendFailure(FailureKind.AMBIGUOUS,"ticket_unreadable"); }
    }
    @Override public Receipt receipt(String ticketId) throws SendFailure {
        if(!enabled) throw new SendFailure(FailureKind.PERMANENT,"expo_push_disabled");
        if(ticketId==null||ticketId.isBlank()) throw new SendFailure(FailureKind.PERMANENT,"ticket_missing");
        try {
            String payload=JSON.writeValueAsString(Map.of("ids",new String[]{ticketId}));
            var response=post(receiptsEndpoint,payload);
            int status=response.statusCode();
            if(status!=200) throw new SendFailure(status==429||status==408||status>=500?FailureKind.RETRYABLE:FailureKind.PERMANENT,"receipt_http_"+status);
            JsonNode root=JSON.readTree(response.body());
            JsonNode data=root.path("data");
            if(!data.isObject()) throw new SendFailure(FailureKind.RETRYABLE,"receipt_unreadable");
            JsonNode result=data.path(ticketId);
            if(result.isMissingNode()) return new Receipt(false,"",null);
            String receiptStatus=result.path("status").asText("");
            if("ok".equals(receiptStatus)) return new Receipt(true,"ok",null);
            if("error".equals(receiptStatus))
                return new Receipt(true,"error",result.path("details").path("error").asText("receipt_error").replaceAll("[^A-Za-z0-9_]","_"));
            throw new SendFailure(FailureKind.RETRYABLE,"receipt_unrecognized");
        } catch(SendFailure e) { throw e; }
          catch(Exception e) { throw new SendFailure(FailureKind.RETRYABLE,"receipt_unreadable"); }
    }
    private HttpResponse<String> post(URI uri,String payload) throws SendFailure {
        var builder=HttpRequest.newBuilder(uri).timeout(timeout)
            .header("Content-Type","application/json").header("Accept","application/json")
            .POST(HttpRequest.BodyPublishers.ofString(payload));
        if(!accessToken.isEmpty()) builder.header("Authorization","Bearer "+accessToken);
        try { return http.send(builder.build(),HttpResponse.BodyHandlers.ofString()); }
        catch(InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new SendFailure(FailureKind.AMBIGUOUS,"transport_interrupted");
        } catch(IOException e) { throw new SendFailure(FailureKind.AMBIGUOUS,"transport_unknown"); }
    }
}
