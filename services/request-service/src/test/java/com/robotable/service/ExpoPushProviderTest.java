package com.robotable.service;

import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Local HTTP only; never sends to Expo. */
class ExpoPushProviderTest {
    private static final String TOKEN="ExponentPushToken[syntheticToken1234567890]";
    @Test void fixedEndpointAndDefaultOff() {
        assertEquals("https://exp.host/--/api/v2/push/send",ExpoPushProvider.OFFICIAL_ENDPOINT.toString());
        var provider=new ExpoPushProvider(false,"",Duration.ofSeconds(1),URI.create("http://127.0.0.1/"),HttpClient.newHttpClient());
        assertFalse(provider.configured());
        assertEquals("expo_push_disabled",assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(TOKEN,"request")).code);
    }
    @Test void requestPayloadAuthAndTicketClassification() throws Exception {
        var status=new AtomicReference<>(200);
        var reply=new AtomicReference<>("{\"data\":{\"status\":\"ok\",\"id\":\"ticket-1\"}}");
        var receiptReply=new AtomicReference<>("{\"data\":{}}");
        var receiptHttpStatus=new AtomicReference<>(200);
        var auth=new AtomicReference<String>();
        var body=new AtomicReference<String>();
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/--/api/v2/push/send",exchange->{
            auth.set(exchange.getRequestHeaders().getFirst("Authorization"));
            body.set(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
            byte[] bytes=reply.get().getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(status.get(),bytes.length);
            exchange.getResponseBody().write(bytes);exchange.close();
        });
        server.createContext("/--/api/v2/push/getReceipts",exchange->{
            auth.set(exchange.getRequestHeaders().getFirst("Authorization"));
            body.set(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
            byte[] bytes=receiptReply.get().getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(receiptHttpStatus.get(),bytes.length);
            exchange.getResponseBody().write(bytes);exchange.close();
        });
        server.start();
        try {
            URI local=URI.create("http://127.0.0.1:"+server.getAddress().getPort()+"/--/api/v2/push/send");
            var provider=new ExpoPushProvider(true,"secret-test",Duration.ofSeconds(2),local,HttpClient.newHttpClient());
            assertEquals("ticket-1",provider.send(TOKEN,"00000000-0000-0000-0000-000000000001"));
            assertEquals("Bearer secret-test",auth.get());
            assertTrue(body.get().contains("00000000-0000-0000-0000-000000000001"));
            assertTrue(body.get().contains(TOKEN));
            assertFalse(body.get().contains("secret-test"));
            new ExpoPushProvider(true,"",Duration.ofSeconds(2),local,HttpClient.newHttpClient()).send(TOKEN,"request");
            assertNull(auth.get());
            status.set(429);assertKind(provider,ExpoPushProvider.FailureKind.RETRYABLE);
            status.set(503);assertKind(provider,ExpoPushProvider.FailureKind.RETRYABLE);
            status.set(408);assertKind(provider,ExpoPushProvider.FailureKind.AMBIGUOUS);
            status.set(401);assertKind(provider,ExpoPushProvider.FailureKind.PERMANENT);
            status.set(200);
            reply.set("{\"data\":{\"status\":\"error\",\"details\":{\"error\":\"DeviceNotRegistered\"}}}");
            assertKind(provider,ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED);
            reply.set("{\"data\":{\"status\":\"error\",\"details\":{\"error\":\"MessageTooBig\"}}}");
            assertKind(provider,ExpoPushProvider.FailureKind.PERMANENT);
            reply.set("{\"data\":{\"status\":\"ok\"}}");
            assertKind(provider,ExpoPushProvider.FailureKind.AMBIGUOUS);
            assertFalse(provider.receipt("ticket-1").found());
            assertTrue(body.get().contains("ticket-1"));
            assertEquals("Bearer secret-test",auth.get());
            receiptReply.set("{\"data\":{\"ticket-1\":{\"status\":\"ok\"}}}");
            assertEquals("ok",provider.receipt("ticket-1").status());
            receiptReply.set("{\"data\":{\"ticket-1\":{\"status\":\"error\",\"details\":{\"error\":\"DeviceNotRegistered\"}}}}");
            assertEquals("DeviceNotRegistered",provider.receipt("ticket-1").error());
            receiptHttpStatus.set(429);
            assertEquals(ExpoPushProvider.FailureKind.RETRYABLE,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.receipt("ticket-1")).kind);
            receiptHttpStatus.set(401);
            assertEquals(ExpoPushProvider.FailureKind.PERMANENT,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.receipt("ticket-1")).kind);
        } finally { server.stop(0); }
    }
    @Test void timeoutIsAmbiguousAndNeverClassifiedAsRetryable() throws Exception {
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/send",exchange->{
            try { Thread.sleep(250); } catch(InterruptedException e) { Thread.currentThread().interrupt(); }
            exchange.close();
        });
        server.start();
        try {
            URI local=URI.create("http://127.0.0.1:"+server.getAddress().getPort()+"/send");
            var provider=new ExpoPushProvider(true,"",Duration.ofMillis(50),local,HttpClient.newHttpClient());
            assertKind(provider,ExpoPushProvider.FailureKind.AMBIGUOUS);
        } finally { server.stop(0); }
    }
    private static void assertKind(ExpoPushProvider provider,ExpoPushProvider.FailureKind kind) {
        assertEquals(kind,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(TOKEN,"request")).kind);
    }
}
