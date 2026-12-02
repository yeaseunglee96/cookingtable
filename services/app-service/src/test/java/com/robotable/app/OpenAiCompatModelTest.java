package com.robotable.app;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;

class OpenAiCompatModelTest {
    private static final String HEAD = ": 연결 유지\r\nevent: message\r\ndata: {\"model\":\"actual\",\r\ndata: \"choices\":[{\"index\":0,\"delta\":{\"content\":\"한글\"},\"finish_reason\":null}]}\r\n\r\n";
    private static final String TAIL = "data: {\"model\":\"actual\",\"choices\":[{\"index\":0,\"delta\":{\"content\":null},\"finish_reason\":\"stop\"}]}\n\n"
        + "data: {\"model\":\"actual\",\"choices\":[],\"usage\":{\"prompt_tokens\":12,\"completion_tokens\":4,\"prompt_tokens_details\":{\"cached_tokens\":3}}}\n\n"
        + "data: [DONE]\n\n";

    @Test void receivesSplitUtf8AndChecksRequestAndActualUsage() throws Exception {
        var request = new AtomicReference<String>();
        var auth = new AtomicReference<String>();
        var server = server();
        server.createContext("/v1/chat/completions", e -> {
            request.set(new String(e.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            auth.set(e.getRequestHeaders().getFirst("Authorization"));
            e.getResponseHeaders().set("Content-Type", "text/event-stream; charset=utf-8");
            e.sendResponseHeaders(200, 0);
            for (byte b : (HEAD + TAIL).getBytes(StandardCharsets.UTF_8)) { e.getResponseBody().write(b); e.getResponseBody().flush(); }
            e.close();
        }); server.start();
        try {
            var answer = client(server).ask(List.of(new byte[]{1, 2, 3}), "지시문");
            assertEquals("한글", answer.text()); assertEquals("actual", answer.model());
            assertEquals(12, answer.input()); assertEquals(4, answer.output()); assertEquals(3, answer.cacheRead());
            var sent = JsonMapper.builder().build().readTree(request.get());
            assertEquals("Bearer secret", auth.get()); assertTrue(sent.path("stream").asBoolean());
            assertTrue(sent.path("stream_options").path("include_usage").asBoolean());
            assertFalse(sent.path("chat_template_kwargs").path("enable_thinking").asBoolean(true));
            assertEquals(48000, sent.path("max_tokens").asInt()); assertEquals("requested", sent.path("model").asText());
            assertTrue(request.get().contains("data:image/jpeg;base64,AQID")); assertTrue(request.get().contains("지시문"));
        } finally { server.stop(0); }
    }

    @Test void rejectsIncompleteOrUntrustworthyStreams() {
        var client = new OpenAiCompatModel("https://example.test/v1", "secret", "requested");
        for (String bad : List.of(
                HEAD + TAIL.replace("data: [DONE]\n\n", ""),
                HEAD + TAIL.replace("\"stop\"", "\"length\""),
                HEAD + TAIL.replace("\"stop\"", "\"content_filter\""),
                HEAD + TAIL.replace("12", "-1"),
                HEAD + TAIL.replace("12", "1.5"),
                HEAD + TAIL.replace("12", "2"),
                HEAD + TAIL.replace("\"actual\"", "\"different\""),
                (HEAD + TAIL).replace("\"model\":\"actual\",", ""),
                HEAD + "data: {\"error\":{\"message\":\"secret upstream details\"}}\n\n" + TAIL,
                HEAD + "data: invalid\n\n" + TAIL,
                HEAD + TAIL.replace("\"prompt_tokens\":12,", ""),
                HEAD.replace("한글", "가".repeat(OpenAiCompatModel.MAX_TEXT_CHARS + 1)) + TAIL,
                HEAD + TAIL + "data: {}\n\n",
                TAIL)) {
            assertThrows(IOException.class, () -> client.parse(bad));
        }
        assertDoesNotThrow(() -> client.parse(HEAD + TAIL));
    }

    @Test void concatenatesAllContentDeltas() throws Exception {
        var client = new OpenAiCompatModel("https://example.test/v1", "secret", "requested");
        var answer = client.parse(HEAD + "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"추가\"},\"finish_reason\":null}]}\n\n" + TAIL);
        assertEquals("한글추가", answer.text());
    }

    @Test void rejectsPlaintextRemoteAndCredentialBearingUrls() {
        for (String url : List.of("http://example.test/v1", "http://192.168.1.1/v1", "https://secret@example.test/v1", "https://example.test/v1?key=secret", "https://example.test/v1#fragment"))
            assertThrows(IllegalArgumentException.class, () -> new OpenAiCompatModel(url, "secret", "requested"));
    }

    @Test void rejectsHttpFailureAndDoesNotRetry() throws Exception {
        var calls = new AtomicInteger(); var server = server();
        server.createContext("/v1/chat/completions", e -> { calls.incrementAndGet(); e.sendResponseHeaders(503, -1); e.close(); }); server.start();
        try { assertThrows(IOException.class, () -> client(server).ask(List.of(), "지시문")); assertEquals(1, calls.get()); }
        finally { server.stop(0); }
    }

    @Test void rejectsOversizedBodyWhileReceiving() throws Exception {
        var server = server();
        server.createContext("/v1/chat/completions", e -> {
            e.getResponseHeaders().set("Content-Type", "text/event-stream"); e.sendResponseHeaders(200, 0);
            try { e.getResponseBody().write(new byte[OpenAiCompatModel.MAX_RESPONSE_BYTES + 1]); } catch (IOException ignored) { } finally { e.close(); }
        }); server.start();
        try { assertThrows(IOException.class, () -> client(server).ask(List.of(), "지시문")); } finally { server.stop(0); }
    }

    @Test void timesOutAfterHeadersAndPartialBodyWithoutRetry() throws Exception {
        var calls = new AtomicInteger(); var server = server();
        server.setExecutor(java.util.concurrent.Executors.newCachedThreadPool(r -> { var t = new Thread(r); t.setDaemon(true); return t; }));
        server.createContext("/v1/chat/completions", e -> {
            calls.incrementAndGet(); e.getResponseHeaders().set("Content-Type", "text/event-stream"); e.sendResponseHeaders(200, 0);
            e.getResponseBody().write(": keepalive\n\n".getBytes(StandardCharsets.UTF_8)); e.getResponseBody().flush();
            try { Thread.sleep(1500); } catch (InterruptedException ex) { Thread.currentThread().interrupt(); } finally { e.close(); }
        }); server.start();
        try {
            var client = new OpenAiCompatModel(url(server), "secret", "requested", Duration.ofMillis(350));
            assertThrows(HttpTimeoutException.class, () -> client.ask(List.of(), "지시문")); assertEquals(1, calls.get());
        } finally { server.stop(0); }
    }

    @Test void sendsConfiguredTokenLimitAndAccepts48000TokenEventsWithinBounds() throws Exception {
        var request = new AtomicReference<String>();
        String piece = "data: {\"model\":\"actual\",\"choices\":[{\"index\":0,\"delta\":{\"content\":\"조리사진\"},\"finish_reason\":null}]}\n\n";
        String stream = piece.repeat(48000) + TAIL.replace("\"completion_tokens\":4", "\"completion_tokens\":48000");
        byte[] bytes = stream.getBytes(StandardCharsets.UTF_8);
        assertTrue(bytes.length < OpenAiCompatModel.MAX_RESPONSE_BYTES);
        assertTrue(4 * 48000 < OpenAiCompatModel.MAX_TEXT_CHARS);
        var server = server();
        server.createContext("/v1/chat/completions", e -> {
            request.set(new String(e.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            e.getResponseHeaders().set("Content-Type", "text/event-stream");
            e.sendResponseHeaders(200, bytes.length); e.getResponseBody().write(bytes); e.close();
        }); server.start();
        try {
            var answer = new OpenAiCompatModel(url(server), "secret", "requested", Duration.ofSeconds(20), 48000).ask(List.of(), "지시문");
            assertEquals(48000, answer.output()); assertEquals("조리사진".repeat(48000), answer.text());
            assertEquals(48000, JsonMapper.builder().build().readTree(request.get()).path("max_tokens").asInt());
            new OpenAiCompatModel(url(server), "secret", "requested", Duration.ofSeconds(20), 23456).ask(List.of(), "지시문");
            assertEquals(23456, JsonMapper.builder().build().readTree(request.get()).path("max_tokens").asInt());
        } finally { server.stop(0); }
    }

    @Test void rejectsInvalidTimeoutAndOutputLimits() {
        for (int tokens : List.of(0, -1, 48001))
            assertThrows(IllegalArgumentException.class, () -> new OpenAiCompatModel("https://example.test/v1", "secret", "requested", Duration.ofSeconds(10), tokens));
        for (Duration timeout : List.of(Duration.ZERO, Duration.ofSeconds(-1), Duration.ofSeconds(3601)))
            assertThrows(IllegalArgumentException.class, () -> new OpenAiCompatModel("https://example.test/v1", "secret", "requested", timeout, 48000));
    }

    private static HttpServer server() throws IOException { return HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0); }
    private static String url(HttpServer server) { return "http://127.0.0.1:" + server.getAddress().getPort() + "/v1"; }
    private static OpenAiCompatModel client(HttpServer server) { return new OpenAiCompatModel(url(server), "secret", "requested", Duration.ofSeconds(5)); }
}
