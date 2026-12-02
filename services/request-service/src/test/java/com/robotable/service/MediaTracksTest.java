package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** S15P31E109-781: a phone original with timed-metadata tracks and a QuickTime-style brand is accepted; real limits still hold. */
class MediaTracksTest {
    static final JsonMapper JSON = JsonMapper.builder().build();

    static JsonNode probe(String extraStreams, int videos, int audios) {
        var s = new StringBuilder("{\"streams\":[");
        for (int i = 0; i < videos; i++) s.append(i == 0 ? "" : ",").append("{\"codec_type\":\"video\",\"codec_name\":\"hevc\",\"width\":1920,\"height\":1080,\"avg_frame_rate\":\"30000/1001\"}");
        for (int i = 0; i < audios; i++) s.append(",{\"codec_type\":\"audio\",\"codec_name\":\"aac\"}");
        s.append(extraStreams).append("],\"format\":{\"duration\":\"1246.4\"}}");
        return JSON.readTree(s.toString());
    }

    static String data(int n) { return ",{\"codec_type\":\"data\",\"codec_tag_string\":\"mebx\"}".repeat(n); }

    @Test void fiveMetadataTracksPass() {
        var m = MediaInputs.summarize(probe(data(5), 1, 1), 3600, true);
        assertEquals("hevc", m.get("video_codec"));
    }

    @Test void stillOneVideoOnly() {
        var e = assertThrows(Problem.class, () -> MediaInputs.summarize(probe(data(1), 2, 1), 3600, true));
        assertEquals(422, e.status);
    }

    // S15P31E109-896: an iPhone original from Files: h264 720p + aac + an mjpeg cover picture (attached_pic); seen on a 909 s upload refused with 422
    static String cover() { return ",{\"codec_type\":\"video\",\"codec_name\":\"mjpeg\",\"width\":480,\"height\":270,\"avg_frame_rate\":\"0/0\",\"disposition\":{\"attached_pic\":1}}"; }

    @Test void coverPictureIsNotASecondVideo() {
        var m = MediaInputs.summarize(probe(cover(), 1, 1), 3600, true);
        assertEquals("hevc", m.get("video_codec"));
        assertEquals(1920, m.get("width_px"));
    }

    @Test void coverPictureAloneIsStillNoVideo() {
        var raw = JSON.readTree("{\"streams\":[{\"codec_type\":\"audio\",\"codec_name\":\"aac\"}" + cover() + "],\"format\":{\"duration\":\"909.3\"}}");
        var e = assertThrows(Problem.class, () -> MediaInputs.summarize(raw, 3600, true));
        assertEquals(422, e.status);
    }

    @Test void tooManySoundTracksRefused() {
        assertThrows(Problem.class, () -> MediaInputs.summarize(probe("", 1, 4), 3600, true));
    }

    @Test void absurdTrackCountRefused() {
        assertThrows(Problem.class, () -> MediaInputs.summarize(probe(data(20), 1, 1), 3600, true));
    }

    @Test void durationLimitStillApplies() {
        assertThrows(Problem.class, () -> MediaInputs.summarize(probe(data(5), 1, 1), 1200, true));
    }

    @Test void quickTimeBrandAccepted(@org.junit.jupiter.api.io.TempDir Path dir) throws Exception {
        Path f = dir.resolve("0.part");
        Files.write(f, new byte[]{0, 0, 0, 0x14, 'f', 't', 'y', 'p', 'q', 't', ' ', ' ', 0, 0, 0, 0});
        assertDoesNotThrow(() -> MediaInputs.checkContainer(f));
        Files.write(f, new byte[]{0, 0, 0, 0x14, 'f', 't', 'y', 'p', 'w', 'e', 'b', 'm', 0, 0, 0, 0});
        assertThrows(Problem.class, () -> MediaInputs.checkContainer(f));
    }
}
