package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.util.List;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Test;

// S15P31E109-548: a ▶ thumbnail photo for the short in a cafe post
class CafeShortThumbTest {
    static final String URL = "https://youtube.com/shorts/Bsve87pc88Q";

    @Test
    void findsTheShortAddressOnly() {
        assertEquals(URL, CafeShortThumb.shortUrl("<p>🎬 숏폼으로 보기</p><p>" + URL + "</p>"));
        assertEquals("https://youtu.be/abcDEF12345", CafeShortThumb.shortUrl("<p>https://youtu.be/abcDEF12345</p>"));
        assertNull(CafeShortThumb.shortUrl("<p>https://example.com/shorts/x</p>"));
        assertNull(CafeShortThumb.shortUrl(null));
    }

    @Test
    void thumbnailIsPhotoZeroAfterTheFirstParagraphAndOthersMoveUp() {
        String body = "<p>첫 줄</p><p><br></p><p>먼저</p><p><img src='#0' /></p><p>그다음</p><p><img src='#1' /></p>";
        String out = CafeShortThumb.withThumb(body, URL, 6);
        assertTrue(out.startsWith("<p>첫 줄</p><p><br></p><p><a href='" + URL + "'><img src='#0' /></a></p>"), out);
        assertTrue(out.contains("<p><img src='#1' /></p><p>그다음</p><p><img src='#2' /></p>"), out);
        assertFalse(out.contains("\""), "no straight double quote: the cafe API refuses it");
    }

    @Test
    void aStepPhotoPushedPastTheLimitLosesItsMarker() {
        String body = "<p>a</p><p><img src='#0' /></p><p><img src='#5' /></p>";
        String out = CafeShortThumb.withThumb(body, URL, 6);
        assertTrue(out.contains("<img src='#1' />"));
        assertFalse(out.contains("#6"), out);
        assertEquals(List.of("t", "a", "b"), CafeShortThumb.withFirst("t", List.of("a", "b"), 6));
        assertEquals(6, CafeShortThumb.withFirst("t", List.of("1", "2", "3", "4", "5", "6"), 6).size());
    }

    // S15P31E109-862: the app now puts every step's photo right ABOVE its words (the opening first, then photo, words, photo, words…).
    // The thumbnail still goes right after the opening, ahead of the first step photo, and each step photo keeps its own words below it.
    @Test
    void thumbnailStaysAtTheTopOfAPostWhoseStepPhotosSitAboveTheirWords() {
        String body = "<p>🔥 불고기 만들어 봤어요. 2인분 만들었어요.</p><p><br></p><p>재료는 소고기, 양파 썼어요.</p><p><br></p>"
            + "<p><img src='#0' /></p><p>먼저 팬에 기름 둘렀어요.</p><p><br></p>"
            + "<p><img src='#1' /></p><p>양파 볶았어요.</p><p><br></p>"
            + "<p><img src='#2' /></p><p>마무리했어요.</p><p><br></p><p>(쿠킹테이블 앱으로 찍고 정리했어요)</p>";
        String out = CafeShortThumb.withThumb(body, URL, 6);
        assertTrue(out.startsWith("<p>🔥 불고기 만들어 봤어요. 2인분 만들었어요.</p><p><br></p><p><a href='" + URL + "'><img src='#0' /></a></p>"), out);
        // the step photos moved up one and still sit right above their own words
        assertTrue(out.contains("<p><img src='#1' /></p><p>먼저 팬에 기름 둘렀어요.</p>"), out);
        assertTrue(out.contains("<p><img src='#2' /></p><p>양파 볶았어요.</p>"), out);
        assertTrue(out.contains("<p><img src='#3' /></p><p>마무리했어요.</p>"), out);
        assertTrue(out.indexOf("<img src='#0' />") < out.indexOf("<img src='#1' />"), "the thumbnail is above the first step photo");
        assertEquals(4, out.split("<img src=", -1).length - 1);
        assertFalse(out.contains("\""), "no straight double quote: the cafe API refuses it");
    }

    // five step photos and the thumbnail are the cafe's six, none pushed out (the app takes one fewer step photo when a short is in the post);
    // six step photos still lose the sixth one's marker (and the photo), its words stay
    @Test
    void fiveStepPhotosAndTheThumbnailFitTheSixPhotoLimit() {
        StringBuilder five = new StringBuilder("<p>첫 줄</p>"), six = new StringBuilder("<p>첫 줄</p>");
        for (int k = 0; k < 6; k++) {
            String step = "<p><br></p><p><img src='#" + k + "' /></p><p>단계 " + (k + 1) + "</p>";
            six.append(step);
            if (k < 5) five.append(step);
        }
        String a = CafeShortThumb.withThumb(five.toString(), URL, 6);
        for (int k = 0; k <= 5; k++) assertTrue(a.contains("<img src='#" + k + "' />"), "photo " + k + " in " + a);
        String b = CafeShortThumb.withThumb(six.toString(), URL, 6);
        assertFalse(b.contains("<img src='#6' />"), b);
        assertTrue(b.contains("<p>단계 6</p>"), "the sixth step keeps its words");
        assertEquals(List.of("t", "p0", "p1", "p2", "p3", "p4"), CafeShortThumb.withFirst("t", List.of("p0", "p1", "p2", "p3", "p4"), 6));
    }

    @Test
    void drawsA720WideJpegFromAPhotoOrWithout() throws Exception {
        BufferedImage src = new BufferedImage(1080, 1920, BufferedImage.TYPE_INT_RGB);
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        ImageIO.write(src, "jpg", bo);
        BufferedImage a = ImageIO.read(new ByteArrayInputStream(CafeShortThumb.draw(bo.toByteArray())));
        assertEquals(720, a.getWidth());
        assertEquals(1280, a.getHeight());
        // the red disc sits in the middle
        int c = a.getRGB(360, 1280 / 2 - 20 - 50);
        assertTrue(((c >> 16) & 0xff) > 180, "red play disc");
        BufferedImage b = ImageIO.read(new ByteArrayInputStream(CafeShortThumb.draw(null)));
        assertEquals(720, b.getWidth());
    }
}
