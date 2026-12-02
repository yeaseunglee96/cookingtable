package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.time.Instant;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/** S15P31E109-938: 원본 내려받기 주소의 서명 검사와 request-service 상태별 답 */
class RecordOriginalApiTest {
    static final byte[] BYTES = "original-video".getBytes();

    static class FakeStore extends VideoStore {
        String state = "finalized";
        boolean gone;
        FakeStore() { super("", ""); }
        @Override Upload describe(UUID id) {
            if (gone) throw new Gone("no such upload");
            return new Upload(id, "owner", state, BYTES.length, "0".repeat(64));
        }
        @Override InputStream open(UUID id) { return new ByteArrayInputStream(BYTES); }
    }

    final FeedApi signer = new FeedApi(null, null, "test-secret", 900, true, "build/feed-test");
    final FakeStore store = new FakeStore();
    final RecordOriginalApi api = new RecordOriginalApi(null, null, store, signer);
    final UUID upload = UUID.randomUUID();

    private String sig(long exp) { return signer.sign(upload.toString(), RecordOriginalApi.KIND, exp); }
    private HttpStatus status(Runnable r) {
        ResponseStatusException e = assertThrows(ResponseStatusException.class, r::run);
        return HttpStatus.valueOf(e.getStatusCode().value());
    }

    @Test
    void signedLinkStreamsTheOriginal() throws Exception {
        long exp = Instant.now().getEpochSecond() + 600;
        var res = api.download(upload + ".mp4", exp, sig(exp));
        assertEquals(200, res.getStatusCode().value());
        assertEquals(BYTES.length, res.getHeaders().getContentLength());
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        res.getBody().writeTo(out);
        assertArrayEquals(BYTES, out.toByteArray());
    }

    @Test
    void wrongExpiredOrForeignSignatureIsRefused() {
        long exp = Instant.now().getEpochSecond() + 600;
        assertEquals(HttpStatus.FORBIDDEN, status(() -> api.download(upload + ".mp4", exp, "bad")));
        long old = Instant.now().getEpochSecond() - 1;
        assertEquals(HttpStatus.FORBIDDEN, status(() -> api.download(upload + ".mp4", old, sig(old))));
        // the feed's signature for the same key is another kind and does not open the original
        String feedSig = signer.sign(upload.toString(), "mp4", exp);
        assertEquals(HttpStatus.FORBIDDEN, status(() -> api.download(upload + ".mp4", exp, feedSig)));
        assertEquals(HttpStatus.FORBIDDEN, status(() -> api.download(upload + ".mp4", null, null)));
        assertEquals(HttpStatus.NOT_FOUND, status(() -> api.download("../x.mp4", exp, sig(exp))));
    }

    @Test
    void purgedOrMissingOriginalIsNotFound() {
        long exp = Instant.now().getEpochSecond() + 600;
        store.state = "purged";
        assertEquals(HttpStatus.NOT_FOUND, status(() -> api.download(upload + ".mp4", exp, sig(exp))));
        store.gone = true;
        assertEquals(HttpStatus.NOT_FOUND, status(() -> api.download(upload + ".mp4", exp, sig(exp))));
    }
}
