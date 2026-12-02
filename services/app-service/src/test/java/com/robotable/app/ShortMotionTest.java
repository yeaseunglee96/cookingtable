package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.util.List;

import org.junit.jupiter.api.Test;

/** S15P31E109-531: the candidate where something moves is picked over an empty pan. */
class ShortMotionTest {
    static BufferedImage pan(int spatulaX) {
        BufferedImage im = new BufferedImage(96, 170, BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics();
        g.setColor(new Color(40, 40, 40)); g.fillRect(0, 0, 96, 170);           // the dark pan
        if (spatulaX >= 0) { g.setColor(new Color(230, 225, 210)); g.fillRect(spatulaX, 60, 20, 60); }   // a light spatula
        g.dispose();
        return im;
    }

    @Test void theMovingCandidateWins() {
        double still = ShortMotion.motion(ShortMotion.gray(pan(-1)), ShortMotion.gray(pan(-1)));
        double moving = ShortMotion.motion(ShortMotion.gray(pan(10)), ShortMotion.gray(pan(60)));
        assertEquals(0.0, still, 1e-9);
        assertTrue(moving > 10, "a spatula that moved: " + moving);
        assertEquals(2, ShortMotion.busiest(List.of(still, 0.5, moving, 1.0)));
    }

    @Test void aNearTieKeepsTheEarlierCandidate() {
        assertEquals(0, ShortMotion.busiest(List.of(5.0, 5.3, 4.0)), "within 10 %: the first stays");
        assertEquals(1, ShortMotion.busiest(List.of(5.0, 6.0)));
        assertEquals(0, ShortMotion.busiest(List.of(0.0, 0.0, 0.0)), "nothing moves anywhere: the first");
    }
}
