package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/** The stored type comes from the bytes; a renamed file or an SVG is refused (S15P31E109-461). */
class PublishFilesTest {
    static byte[] b(int... v) { byte[] out = new byte[v.length]; for (int i = 0; i < v.length; i++) out[i] = (byte) v[i]; return out; }
    static byte[] s(String text) { return text.getBytes(StandardCharsets.US_ASCII); }
    static void refused(Runnable r) {
        var e = assertThrows(ResponseStatusException.class, r::run);
        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, e.getStatusCode());
    }

    @Test void realPhotos() throws Exception {
        var jpeg = new ByteArrayOutputStream();
        javax.imageio.ImageIO.write(new java.awt.image.BufferedImage(4, 4, java.awt.image.BufferedImage.TYPE_INT_RGB), "jpg", jpeg);
        assertEquals("image/jpeg", PublishFiles.photo(jpeg.toByteArray()));
        var png = new ByteArrayOutputStream();
        javax.imageio.ImageIO.write(new java.awt.image.BufferedImage(4, 4, java.awt.image.BufferedImage.TYPE_INT_RGB), "png", png);
        assertEquals("image/png", PublishFiles.photo(png.toByteArray()));
        assertEquals("image/webp", PublishFiles.photo(s("RIFF\0\0\0\0WEBPVP8 ")));
        assertEquals("image/gif", PublishFiles.photo(s("GIF89a......")));
    }

    @Test void notPhotos() {
        refused(() -> PublishFiles.photo(s("<svg xmlns=\"http://www.w3.org/2000/svg\"><script>alert(1)</script></svg>")));
        refused(() -> PublishFiles.photo(s("<!DOCTYPE html><html></html>")));
        refused(() -> PublishFiles.photo(s("PK\3\4 a zip renamed to .jpg")));
        refused(() -> PublishFiles.photo(b(0xFF, 0xD8)));   // too short to be a JPEG
        refused(() -> PublishFiles.photo(new byte[0]));
        refused(() -> PublishFiles.photo(null));
    }

    @Test void videos() {
        byte[] mp4 = s("\0\0\0 ftypisom\0\0\2\0");
        assertEquals("video/mp4", PublishFiles.mp4(mp4));
        assertEquals("video/mp4", PublishFiles.video(mp4));
        assertEquals("video/webm", PublishFiles.video(b(0x1A, 0x45, 0xDF, 0xA3, 0x01, 0x00)));
        refused(() -> PublishFiles.mp4(b(0x1A, 0x45, 0xDF, 0xA3, 0x01, 0x00)));   // Instagram takes MP4 only
        refused(() -> PublishFiles.video(s("just text named clip.mp4")));
        refused(() -> PublishFiles.mp4(new byte[0]));
    }
}
