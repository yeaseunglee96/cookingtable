package com.robotable.app;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Flow;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** HTTPS 포드의 응답 조각을 합치고 실제 모델과 사용량을 함께 검증한다. 재시도는 하지 않는다. */
final class OpenAiCompatModel implements StepReader.Model {
    // 48000토큰 응답은 본문 외에도 토큰별 이벤트의 JSON 메타데이터를 포함한다.
    static final int MAX_RESPONSE_BYTES = 32 * 1024 * 1024;
    static final int MAX_TEXT_CHARS = 512 * 1024;
    static final Duration DEFAULT_TIMEOUT = Duration.ofSeconds(1800);
    private final URI uri;
    private final String key, model;
    static final int DEFAULT_MAX_TOKENS = 48000;
    private final Duration timeout;
    private final int maxTokens;
    private final HttpClient http;
    private final JsonMapper json = JsonMapper.builder().build();

    OpenAiCompatModel(String baseUrl, String key, String model) {
        this(baseUrl, key, model, DEFAULT_TIMEOUT);
    }

    OpenAiCompatModel(String baseUrl, String key, String model, Duration timeout) {
        this(baseUrl, key, model, timeout, DEFAULT_MAX_TOKENS);
    }

    OpenAiCompatModel(String baseUrl, String key, String model, Duration timeout, int maxTokens) {
        validateSettings(timeout, maxTokens);
        uri = URI.create(baseUrl.replaceAll("/+$", "") + "/chat/completions");
        String host = uri.getHost();
        boolean local = List.of("localhost", "127.0.0.1", "[::1]", "::1").contains(host == null ? "" : host);
        if (host == null || uri.getUserInfo() != null || uri.getQuery() != null || uri.getFragment() != null
                || !("https".equals(uri.getScheme()) || ("http".equals(uri.getScheme()) && local)))
            throw new IllegalArgumentException("READ_BASE_URL은 HTTPS 주소여야 합니다");
        this.key = key; this.model = model; this.timeout = timeout; this.maxTokens = maxTokens;
        http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).followRedirects(HttpClient.Redirect.NEVER).build();
    }

    static void validateSettings(Duration timeout, int maxTokens) {
        if (timeout == null || timeout.isZero() || timeout.isNegative() || timeout.compareTo(Duration.ofHours(1)) > 0)
            throw new IllegalArgumentException("포드 응답 제한 시간은 0초 초과 3600초 이하여야 합니다");
        if (maxTokens < 1 || maxTokens > DEFAULT_MAX_TOKENS)
            throw new IllegalArgumentException("포드 최대 출력 토큰 수는 1~48000이어야 합니다");
    }

    @Override public StepReader.Answer ask(List<byte[]> images, String prompt) throws Exception {
        List<Map<String, Object>> content = new ArrayList<>();
        for (byte[] image : images) content.add(Map.of("type", "image_url", "image_url", Map.of("url", "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(image))));
        content.add(Map.of("type", "text", "text", prompt));
        String body = json.writeValueAsString(Map.of("model", model, "messages", List.of(Map.of("role", "user", "content", content)),
            "max_tokens", maxTokens, "temperature", 0, "seed", 0, "stream", true, "stream_options", Map.of("include_usage", true),
            "chat_template_kwargs", Map.of("enable_thinking", false)));
        var request = HttpRequest.newBuilder(uri).timeout(timeout).header("Authorization", "Bearer " + key)
            .header("Content-Type", "application/json").header("Accept", "text/event-stream")
            .POST(HttpRequest.BodyPublishers.ofString(body)).build();
        var pending = http.sendAsync(request, info -> new LimitedBody());
        HttpResponse<byte[]> response;
        try {
            // 헤더 이후 본문이 멈추어도 제한 시간을 적용하고 연결을 취소한다.
            response = pending.get(timeout.toMillis(), TimeUnit.MILLISECONDS);
        } catch (TimeoutException e) {
            pending.cancel(true);
            throw new HttpTimeoutException("포드 응답 제한 시간을 초과했습니다");
        } catch (InterruptedException e) {
            pending.cancel(true); Thread.currentThread().interrupt(); throw e;
        } catch (ExecutionException e) {
            if (e.getCause() instanceof Exception cause) throw cause;
            throw new IOException("포드 응답을 받지 못했습니다");
        }
        if (response.statusCode() < 200 || response.statusCode() >= 300) throw new IOException("model HTTP " + response.statusCode());
        if (!response.headers().firstValue("Content-Type").orElse("").toLowerCase(java.util.Locale.ROOT).startsWith("text/event-stream"))
            throw new IOException("포드 응답이 이벤트 스트림 형식이 아닙니다");
        return parse(new String(response.body(), StandardCharsets.UTF_8));
    }

    StepReader.Answer parse(String body) throws IOException {
        StringBuilder event = new StringBuilder(), text = new StringBuilder();
        String actual = null, finish = null;
        JsonNode usage = null;
        boolean done = false;
        // 빈 줄이 한 이벤트의 끝이다. 여러 data 줄은 SSE 규약대로 개행하여 합친다.
        for (String line : (body + "\n\n").split("\\r\\n|\\r|\\n", -1)) {
            if (!line.isEmpty()) {
                if (line.startsWith("data:")) { if (event.length() > 0) event.append('\n'); event.append(line.substring(line.length() > 5 && line.charAt(5) == ' ' ? 6 : 5)); }
                continue;
            }
            if (event.length() == 0) continue;
            String data = event.toString(); event.setLength(0);
            if (done) throw new IOException("종료 뒤에 포드 응답이 더 있습니다");
            if (data.equals("[DONE]")) { done = true; continue; }
            JsonNode chunk;
            try { chunk = json.readTree(data); } catch (Exception e) { throw new IOException("포드 응답 JSON이 잘못되었습니다"); }
            if (chunk == null || !chunk.isObject() || (chunk.has("error") && !chunk.path("error").isNull())) throw new IOException("포드 스트림 오류입니다");
            JsonNode reported = chunk.path("model");
            if (!reported.isMissingNode() && !reported.isNull()) {
                if (!reported.isTextual() || reported.asText().isBlank()) throw new IOException("실제 모델 이름이 잘못되었습니다");
                if (actual != null && !actual.equals(reported.asText())) throw new IOException("응답 도중 실제 모델이 바뀌었습니다");
                actual = reported.asText();
            }
            JsonNode choices = chunk.path("choices");
            if (!choices.isArray() || choices.size() > 1) throw new IOException("포드 응답 선택지가 잘못되었습니다");
            if (choices.size() == 1) {
                JsonNode choice = choices.path(0), delta = choice.path("delta").path("content");
                if (choice.path("index").asInt(0) != 0) throw new IOException("포드 응답 선택지 번호가 잘못되었습니다");
                if (!delta.isMissingNode() && !delta.isNull()) {
                    if (!delta.isTextual() || finish != null) throw new IOException("포드 본문 조각이 잘못되었습니다");
                    text.append(delta.asText());
                    if (text.length() > MAX_TEXT_CHARS) throw new IOException("포드 답변 본문이 상한을 넘었습니다");
                }
                JsonNode reason = choice.path("finish_reason");
                if (!reason.isMissingNode() && !reason.isNull()) {
                    if (!"stop".equals(reason.asText()) || finish != null) throw new IOException("포드 응답이 완결되지 않았습니다");
                    finish = reason.asText();
                }
            }
            if (chunk.has("usage") && !chunk.path("usage").isNull()) usage = chunk.path("usage");
        }
        if (!done || finish == null || text.toString().isBlank() || actual == null || usage == null)
            throw new IOException("포드 응답 종료·본문·실제 모델·사용량이 누락되었습니다");
        long input = tokens(usage.path("prompt_tokens")), output = tokens(usage.path("completion_tokens"));
        JsonNode cached = usage.path("prompt_tokens_details").path("cached_tokens");
        long cache = cached.isMissingNode() ? 0 : tokens(cached);
        if (cache > input) throw new IOException("포드 캐시 사용량이 입력 사용량보다 큽니다");
        return new StepReader.Answer(text.toString(), input, output, cache, actual);
    }

    private static long tokens(JsonNode n) throws IOException {
        if (!n.isIntegralNumber() || !n.canConvertToLong() || n.asLong() < 0) throw new IOException("포드 토큰 사용량이 잘못되었습니다");
        return n.asLong();
    }

    /** 수신 중 상한을 검사하므로 거대한 응답을 전부 메모리에 올리지 않는다. */
    private static final class LimitedBody implements HttpResponse.BodySubscriber<byte[]> {
        private final HttpResponse.BodySubscriber<byte[]> delegate = HttpResponse.BodySubscribers.ofByteArray();
        private Flow.Subscription subscription;
        private long received;
        public CompletionStage<byte[]> getBody() { return delegate.getBody(); }
        public void onSubscribe(Flow.Subscription s) { subscription = s; delegate.onSubscribe(s); }
        public void onNext(List<ByteBuffer> buffers) {
            for (ByteBuffer b : buffers) received += b.remaining();
            if (received > MAX_RESPONSE_BYTES) { subscription.cancel(); delegate.onError(new IOException("포드 응답 크기가 상한을 넘었습니다")); }
            else delegate.onNext(buffers);
        }
        public void onError(Throwable t) { delegate.onError(t); }
        public void onComplete() { delegate.onComplete(); }
    }
}
