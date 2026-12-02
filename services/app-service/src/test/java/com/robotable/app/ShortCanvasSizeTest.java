package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.util.ArrayList;

import org.junit.jupiter.api.Test;

import com.robotable.app.ShortFonts.Face;

/**
 * S15P31E109-870: ShortCanvas draws the shorts' 720x1280 cards as before and, with a size and a scale, the Instagram cards (720x900 drawn at 1.5 times = 1080x1350).
 * That the shorts' own cards did not change by one pixel was checked once against the build before this change (all 8 looks x 1/3/8/20 steps x opening,
 * steps and ending: the same hashes); this test keeps the semantics of the new size parameters.
 */
class ShortCanvasSizeTest {
    static final ShortFonts FONTS = ShortFonts.shared();

    static int alpha(BufferedImage im, int x, int y) { return im.getRGB(x, y) >>> 24; }

    @Test void withoutASizeTheCanvasIsTheShortsOwn720x1280() {
        var c = new ShortCanvas(FONTS, null);
        assertEquals(720, c.w);
        assertEquals(1280, c.h);
        assertEquals(1.0, c.scale, 0);
        assertEquals(720, c.im.getWidth());
        assertEquals(1280, c.im.getHeight());
        assertEquals(ShortCanvas.W, c.w);
        assertEquals(ShortCanvas.H, c.h);
    }

    @Test void aCardCanvasIs720x900DrawnAtOneAndAHalfTimes() {
        var c = new ShortCanvas(FONTS, null, 720, 900, 1.5);
        assertEquals(1080, c.im.getWidth());
        assertEquals(1350, c.im.getHeight());
        c.rect(Color.RED, 100, 100, 100, 100);   // logical 100..200 is 150..300 in the picture
        var im = c.done();
        assertEquals(0xFFFF0000, im.getRGB(200, 200));
        assertEquals(0xFFFF0000, im.getRGB(151, 151));
        assertEquals(0xFFFF0000, im.getRGB(298, 298));
        assertEquals(0, alpha(im, 140, 200), "left of the square");
        assertEquals(0, alpha(im, 310, 200), "right of the square");
        assertEquals(0, alpha(im, 200, 310), "below the square");
    }

    @Test void theFullSizeHelpersCoverTheWholeCardAndNotTheShortsHeight() {
        var c = new ShortCanvas(FONTS, null, 720, 900, 1.5);
        c.dim(1.0);
        var im = c.done();
        assertEquals(255, alpha(im, 0, 0));
        assertEquals(255, alpha(im, 1079, 1349), "the last pixel of the card is covered (the 1280 high short would leave it open)");

        var down = new ShortCanvas(FONTS, null, 720, 900, 1.5);
        down.rampDown(450, 200);   // from the middle of the card to its bottom edge
        var d = down.done();
        assertEquals(0, alpha(d, 540, 600), "nothing above the ramp");
        assertEquals(200, alpha(d, 540, 1349), 3, "full strength at the bottom edge of the card");
        assertTrue(alpha(d, 540, 1000) > 20 && alpha(d, 540, 1000) < 180, "growing in between");

        var up = new ShortCanvas(FONTS, null, 720, 900, 1.5);
        up.rampUp(300, 180);
        var u = up.done();
        assertEquals(180, alpha(u, 540, 0), 3);
        assertEquals(0, alpha(u, 540, 600));
    }

    @Test void centeredTextIsCenteredInTheCardWidthNotTheShortsWidth() {
        var ink = new ArrayList<Rectangle2D>();
        var c = new ShortCanvas(FONTS, ink, 720, 900, 1.5);
        c.center(c.text(Face.BOLD, 40, "가나다라마"), 100, Color.WHITE);
        assertEquals(1, ink.size());
        assertEquals(360, ink.get(0).getCenterX(), 12, "the middle of 720 (the glyph box is not the ink box, so a little tolerance)");
        // the ink is recorded in logical units (720 wide), whatever the scale
        assertTrue(ink.get(0).getMaxX() < 720);
    }

    @Test void aStickerNearTheEdgeIsPushedInsideTheCardsWidth() {
        var ink = new ArrayList<Rectangle2D>();
        var c = new ShortCanvas(FONTS, ink, 720, 900, 1.5);
        c.sticker(c.fit(Face.REATIC, "아주 긴 요리 이름 스티커", 90, 34, 560, 1), Color.YELLOW, Color.BLACK, 5, 715, 300);
        assertEquals(1, ink.size());
        assertTrue(ink.get(0).getMaxX() <= 720 - 28 + 0.01, "kept " + ink.get(0).getMaxX());
        assertTrue(ink.get(0).getMinX() >= 28 - 0.01);
    }

    @Test void theGlowStaysInsideTheCardsHeight() {
        // glow() clips its raster to the picture: a glow next to the bottom edge of a 900 high card must not reach into 900..1280
        var c = new ShortCanvas(FONTS, null, 720, 900, 1.5);
        var shape = c.text(Face.REATIC, 100, "완성").outline(200, 880);
        c.glow(shape, Color.PINK, 14, 1.0);
        var im = c.done();
        assertEquals(1350, im.getHeight());
        boolean lit = false;
        for (int x = 250; x < 600 && !lit; x++) lit = alpha(im, x, 1300) > 0;
        assertTrue(lit, "the glow reaches the pixels near the card's bottom");
    }
}
