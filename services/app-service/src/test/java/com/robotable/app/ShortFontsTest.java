package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;

import com.robotable.app.ShortFonts.Face;

/**
 * S15P31E109-747: 리틱체(REATIC) 글꼴. 라이선스 때문에 파일은 원본 그대로 서버에만 있어야 하고(수정·서브셋·재배포 금지),
 * 한글 글자는 모두 그릴 수 있어야 하며, 글꼴에 없는 글자는 Pretendard 로 바꿔 그리고 아무 글꼴에도 없으면 빼야 한다.
 */
class ShortFontsTest {
    /** reatic.zip(2026-11-02, 리틱인더스트리) 의 TTF/REATIC/ 원본 파일 SHA-256. 한 바이트라도 다르면 "수정"이다. */
    static final Map<String, String> ORIGINAL = Map.of(
        "REATIC-Bold.ttf", "8f44dee2a05d981a98741c7b6d4ad7019b01d029a80d16b24de299bddac8d02a",
        "REATIC-NarrowBold.ttf", "954684c63ab28bf21c6bcd96717183d646286e7abb4fe17b900cfefdfcfa7bda",
        "REATIC-WideBold.ttf", "5efd0beb453b791cebe57bd678a4adad925adcb719c8a0665771af95f1e8b6c7");

    static byte[] resource(String name) throws Exception {
        try (InputStream in = ShortFontsTest.class.getResourceAsStream("/fonts/" + name)) {
            assertNotNull(in, name + " is missing from the jar");
            return in.readAllBytes();
        }
    }

    @Test void theReaticFilesAreTheUnmodifiedOriginals() throws Exception {
        for (var e : ORIGINAL.entrySet()) {
            String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(resource(e.getKey())));
            assertEquals(e.getValue(), sha, e.getKey() + " is not the file that was received: the license forbids changing or subsetting it");
        }
    }

    @Test void theLicenseTravelsWithTheFontsAndSaysWhatIsForbidden() throws Exception {
        String text = new String(resource("REATIC-LICENSE.txt"), StandardCharsets.UTF_8);
        assertTrue(text.contains("리틱체"), "names the font");
        assertTrue(text.contains("영상 제작"), "using it in videos is free");
        assertTrue(text.contains("임의 수정") && text.contains("무단 재배포"), "changing and redistributing the file are forbidden");
    }

    @Test void everyHangulSyllableIsInEveryReaticFace() {
        var fonts = ShortFonts.shared();
        for (Face f : List.of(Face.REATIC, Face.NARROW, Face.WIDE)) {
            int missing = 0;
            for (int cp = 0xAC00; cp <= 0xD7A3; cp++) if (!fonts.covers(f, cp)) missing++;
            assertEquals(0, missing, f + " lacks Hangul syllables");
            for (char c : "ABCxyz0123456789 .,!?:·~'\"()/&%+-".toCharArray()) assertTrue(fonts.covers(f, c), f + " lacks '" + c + "'");
        }
    }

    @Test void aGlyphReaticLacksIsDrawnWithPretendardAndNothingUnknownIsLeftAsABox() {
        var fonts = ShortFonts.shared();
        // é, ★, → and × are in Pretendard but not in REATIC
        for (String s : List.of("é", "★", "→", "×", "※")) {
            assertFalse(fonts.covers(Face.REATIC, s.codePointAt(0)), "REATIC has no " + s);
            var t = fonts.text(Face.REATIC, 60, "가" + s + "나");
            assertEquals("가" + s + "나", t.string(), "kept, not dropped");
            assertEquals(3, t.runs.size(), "REATIC, Pretendard, REATIC");
            assertTrue(t.runs.get(0).font().getPSName().contains("REATIC"), "the Hangul stays in REATIC");
            assertTrue(t.runs.get(1).font().getPSName().contains("Pretendard"), s + " comes from Pretendard");
            assertTrue(t.width() > fonts.text(Face.REATIC, 60, "가나").width(), "the extra glyph has a width");
        }
        // control characters, zero-width joiners, variation selectors and a private-use character exist in no font: nothing is drawn for them
        String odd = "가‍️\u0001나다";
        var t = fonts.text(Face.BOLD, 40, odd);
        assertEquals("가나다", t.string());
        assertFalse(fonts.text(Face.REATIC, 40, "").width() > 0);
        assertTrue(fonts.text(Face.REATIC, 40, "").isEmpty());
        // line breaks and tabs become spaces
        assertEquals("가 나 다", fonts.text(Face.BOLD, 40, "가\n나\t다").string());
    }

    @Test void theAscentFollowsTheFontForTitlesAndTheMockupsStandInForCaptions() {
        var fonts = ShortFonts.shared();
        assertEquals(0.88f * 100, fonts.ascent(Face.REATIC, 100), 1.5f, "REATIC: 0.88 em above the baseline");
        assertEquals(2229f / 2048f * 100, fonts.ascent(Face.BOLD, 100), 1.5f, "Pretendard captions sit where the mockup's Malgun Gothic did");
    }

    @Test void theFontFilesAreNeverServedAsStaticFilesOrShippedInTheApp() throws Exception {
        // 1. the server serves no static folder (Spring's defaults are static/, public/, resources/, META-INF/resources/); nothing of the font is in them
        for (String dir : List.of("/static/", "/public/", "/resources/", "/META-INF/resources/"))
            assertNull(ShortFontsTest.class.getResource(dir + "fonts/REATIC-Bold.ttf"), dir + " would serve the font");
        Path props = Path.of("src", "main", "resources", "application.properties");
        Assumptions.assumeTrue(Files.exists(props), "run from services/app-service");
        assertFalse(Files.readString(props).contains("static-locations"), "no extra static location");
        // 2. the mobile app and the web build carry no REATIC file
        Path app = Path.of("..", "..", "apps", "cooking_app");
        Assumptions.assumeTrue(Files.isDirectory(app), "the app is not in this checkout");
        try (Stream<Path> s = Files.walk(app)) {
            var found = s.filter(p -> !p.toString().contains("node_modules") && !p.toString().contains(java.io.File.separator + "dist" + java.io.File.separator))
                .filter(p -> p.getFileName().toString().toLowerCase().matches(".*reatic.*\\.(ttf|otf|woff2?|eot)"))
                .toList();
            assertTrue(found.isEmpty(), "the font must stay on the server: " + found);
        }
    }
}
