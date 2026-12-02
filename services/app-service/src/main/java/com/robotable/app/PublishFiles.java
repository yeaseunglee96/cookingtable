package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;

import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/**
 * What a publish upload really is, read from its first bytes (S15P31E109-461). The phone's Content-Type and file name
 * are only labels: anything a logged-in person sends here is kept in publish_media and served from our own domain
 * (blog photos, Instagram's video_url), so the stored type is decided here and a renamed file, an SVG or an HTML page
 * is answered 415 instead of being kept.
 */
final class PublishFiles {
    private PublishFiles() {}

    /** image/jpeg, image/png, image/webp or image/gif from the bytes, or 415. SVG is left out on purpose (it can carry script). */
    static String photo(byte[] b) {
        if (starts(b, 0, 0xFF, 0xD8, 0xFF)) return "image/jpeg";
        if (starts(b, 0, 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A)) return "image/png";
        if (ascii(b, 0, "RIFF") && ascii(b, 8, "WEBP")) return "image/webp";
        if (ascii(b, 0, "GIF87a") || ascii(b, 0, "GIF89a")) return "image/gif";
        throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be JPEG, PNG, WebP or GIF files");
    }

    /** an MP4/MOV file (ISO box "ftyp" at byte 4), or 415 */
    static String mp4(byte[] b) {
        if (ascii(b, 4, "ftyp")) return "video/mp4";
        throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "the video must be an MP4 file");
    }

    /** MP4/MOV, or WebM for the browser's own recording (YouTube takes both), or 415 */
    static String video(byte[] b) {
        if (ascii(b, 4, "ftyp")) return "video/mp4";
        if (starts(b, 0, 0x1A, 0x45, 0xDF, 0xA3)) return "video/webm";
        throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "the video must be an MP4 or WebM file");
    }

    private static boolean starts(byte[] b, int at, int... sig) {
        if (b == null || b.length < at + sig.length) return false;
        for (int i = 0; i < sig.length; i++) if ((b[at + i] & 0xFF) != sig[i]) return false;
        return true;
    }

    private static boolean ascii(byte[] b, int at, String s) {
        byte[] want = s.getBytes(StandardCharsets.US_ASCII);
        return b != null && b.length >= at + want.length && Arrays.equals(b, at, at + want.length, want, 0, want.length);
    }
}
