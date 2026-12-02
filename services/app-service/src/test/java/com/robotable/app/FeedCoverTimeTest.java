package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.file.Path;
import java.util.List;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-971: 둘러보기 표지를 원본의 몇 초에서 뽑는지(마지막 단계의 대표 장면)와 그때 ffmpeg에 주는 인자.
 * 순수 함수만 보므로 DB·ffmpeg 없이 돈다. 실제 영상에서 뽑은 장면의 색은 {@link FeedIntegrationTest}가 본다.
 */
class FeedCoverTimeTest {
    static final JsonMapper JSON = JsonMapper.builder().build();
    static final double EPS = 1e-9;

    static JsonNode steps(String json) { return JSON.readTree(json); }

    @Test void theCoverIsTheLastStepsKeyMomentAtSixtyPercent() {
        // the same rule as the app's keyTime and AnalysisOriginalProcessor.coverFrame: start + (end - start) * 0.6, of the LAST step
        JsonNode s = steps("[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":10},{\"label\":\"담기\",\"start_s\":10,\"end_s\":30}]");
        assertEquals(22.0, FeedMediaWorker.coverSecond(s, 30), EPS);
        // the first step is never looked at, however many steps come before
        JsonNode many = steps("[{\"start_s\":0,\"end_s\":5},{\"start_s\":5,\"end_s\":9},{\"start_s\":9,\"end_s\":12},{\"start_s\":12,\"end_s\":20}]");
        assertEquals(12 + 8 * 0.6, FeedMediaWorker.coverSecond(many, 20), EPS);
        // a single step is also the last one
        assertEquals(6.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":0,\"end_s\":10}]"), 10), EPS);
    }

    @Test void teamStepsCallTheirTimesStartAndEnd() {
        // feed_item.team_steps (team-seed.json): [{label,start,end}]
        JsonNode team = steps("[{\"label\":\"웍 달구기\",\"start\":0.0,\"end\":12.0},{\"label\":\"청경채 볶기\",\"start\":120.0,\"end\":216.0}]");
        assertEquals(120 + 96 * 0.6, FeedMediaWorker.coverSecond(team, 216), EPS);
        // when a step has both spellings, start_s and end_s (the record's step_revision) come first, as in FeedApi.item
        assertEquals(3.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":0,\"end_s\":5,\"start\":50,\"end\":60}]"), 5), EPS);
    }

    @Test void aKeyInsideTheStepWinsAndAnyOtherKeyIsIgnored() {
        // the app's keyTime: key counts only when start <= key < end
        assertEquals(25.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":10,\"end_s\":30,\"key\":25}]"), 30), EPS);
        assertEquals(10.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":10,\"end_s\":30,\"key\":10}]"), 30), EPS);
        for (String bad : List.of("30", "9.9", "31", "-1", "\"25\"", "null", "true")) {
            assertEquals(22.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":10,\"end_s\":30,\"key\":" + bad + "}]"), 30), EPS, "key " + bad);
        }
    }

    @Test void noStepsMeansOneSecond() {
        assertEquals(1.0, FeedMediaWorker.coverSecond(null, 30), EPS);
        for (String none : List.of("[]", "null", "{}", "\"[]\"", "12", "{\"start_s\":0,\"end_s\":10}")) {
            assertEquals(1.0, FeedMediaWorker.coverSecond(steps(none), 30), EPS, none);
        }
    }

    @Test void aLastStepWithoutUsableTimesMeansOneSecond() {
        for (String bad : List.of(
                "[{\"label\":\"x\"}]",                                   // no times
                "[{\"start_s\":0}]", "[{\"end_s\":10}]",                 // one of them missing
                "[{\"start_s\":10,\"end_s\":10}]", "[{\"start_s\":10,\"end_s\":9}]",   // no length
                "[{\"start_s\":-1,\"end_s\":10}]",                       // before the video
                "[{\"start_s\":\"0\",\"end_s\":\"10\"}]",                // text, not numbers
                "[{\"start_s\":null,\"end_s\":null}]", "[3]", "[null]")) {
            assertEquals(1.0, FeedMediaWorker.coverSecond(steps(bad), 30), EPS, bad);
        }
        // only the LAST step decides: a broken earlier step does not matter, a broken last one is not replaced by an earlier one
        assertEquals(6.0, FeedMediaWorker.coverSecond(steps("[{\"label\":\"x\"},{\"start_s\":0,\"end_s\":10}]"), 10), EPS);
        assertEquals(1.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":0,\"end_s\":10},{\"label\":\"x\"}]"), 10), EPS);
    }

    @Test void aMomentPastTheVideosLengthMeansOneSecond() {
        JsonNode s = steps("[{\"start_s\":10,\"end_s\":30}]");   // the moment is 22 s
        assertEquals(22.0, FeedMediaWorker.coverSecond(s, 22.001), EPS, "just inside");
        assertEquals(1.0, FeedMediaWorker.coverSecond(s, 22.0), EPS, "the picture at the very end does not exist");
        assertEquals(1.0, FeedMediaWorker.coverSecond(s, 20), EPS);
        // a user-edited last step may end up to 1 s past the video (StepBounds): its 60 % can still be past the end
        assertEquals(1.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":7.8,\"end_s\":9}]"), 8), EPS);
        // a length that is not known says nothing; ffmpeg's own answer (no picture) then moves on to 1 s
        for (double unknown : new double[] { 0, -1, Double.NaN }) assertEquals(22.0, FeedMediaWorker.coverSecond(s, unknown), EPS, "length " + unknown);
        // a key past the end is dropped the same way
        assertEquals(1.0, FeedMediaWorker.coverSecond(steps("[{\"start_s\":10,\"end_s\":30,\"key\":25}]"), 24), EPS);
    }

    @Test void theSecondsAreTriedOneByOneAndTheOldOnesAreTheNet() {
        assertEquals(List.of("22", "1", "0"), FeedMediaWorker.coverTries(22.0));
        assertEquals(List.of("110.4", "1", "0"), FeedMediaWorker.coverTries(110.4));
        assertEquals(List.of("1", "0"), FeedMediaWorker.coverTries(FeedMediaWorker.FALLBACK_COVER_S), "the old rule, unchanged");
        assertEquals(List.of("0", "1"), FeedMediaWorker.coverTries(0.0));
        // milliseconds, plain digits (never 1.0E7), and a second that rounds to 1 is not tried twice
        assertEquals("22", FeedMediaWorker.seconds(22.0004));
        assertEquals("22.001", FeedMediaWorker.seconds(22.0005));
        assertEquals("1234567", FeedMediaWorker.seconds(1_234_567.0));
        assertEquals("0.5", FeedMediaWorker.seconds(0.5));
        assertEquals(List.of("1", "0"), FeedMediaWorker.coverTries(1.0004));
        for (double odd : new double[] { Double.NaN, Double.POSITIVE_INFINITY, -2 }) assertEquals(List.of("1", "0"), FeedMediaWorker.coverTries(odd), "odd " + odd);
    }

    @Test void theCommandKeepsTheOldOptionsAndSeeksBeforeTheInput() {
        Path src = Path.of("in.src"), jpg = Path.of("out.jpg");
        List<String> cmd = FeedMediaWorker.coverCommand("/usr/bin/ffmpeg", "110.4", src, jpg);
        assertEquals(List.of("/usr/bin/ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-threads", "2", "-ss", "110.4", "-i", src.toString(),
            "-frames:v", "1", "-vf", "scale='if(gt(iw,ih),-2,540)':'if(gt(iw,ih),540,-2)'", "-q:v", "4", "-f", "image2", jpg.toString()), cmd);
        assertTrue(cmd.indexOf("-ss") < cmd.indexOf("-i"), "-ss before -i: ffmpeg jumps to the second instead of decoding up to it");
        assertEquals("1", FeedMediaWorker.coverCommand("ffmpeg", "1", src, jpg).get(cmd.indexOf("-ss") + 1), "the old try is the same command with 1");
    }
}
