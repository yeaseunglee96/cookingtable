package com.robotable.app;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;

/** S15P31E109-950: the even green frame an Android decoder hands back before drawing is left out of a short */
class ShortBlankFrameTest {
    static byte[] jpeg(Color fill, boolean food) throws Exception {
        BufferedImage img = new BufferedImage(320, 180, BufferedImage.TYPE_INT_RGB);
        var g = img.createGraphics();
        g.setColor(fill); g.fillRect(0, 0, 320, 180);
        if (food) { g.setColor(new Color(230, 160, 40)); g.fillOval(60, 30, 200, 120); }
        g.dispose();
        var out = new ByteArrayOutputStream();
        ImageIO.write(img, "jpg", out);
        return out.toByteArray();
    }

    @Test
    void anEvenGreenFrameIsBlank() throws Exception {
        assertTrue(ShortRender.blankFrame(jpeg(new Color(0, 135, 0), false)), "all-zero YUV decoded as full-range JPEG");
        assertTrue(ShortRender.blankFrame(jpeg(new Color(14, 81, 13), false)), "the same after a TV-range round trip (seen in the pasta short)");
    }

    @Test
    void aBlankFrameIsToldBySize() throws Exception {
        long blank = jpeg(new Color(0, 135, 0), false).length, real = jpeg(new Color(60, 60, 60), true).length;
        org.junit.jupiter.api.Assertions.assertTrue(ShortRender.blankBySize(blank, 110_000), "a one-colour JPEG is a few KB, the real frames about 100 KB");
        assertFalse(ShortRender.blankBySize(90_000, 110_000), "a real frame a little smaller than the rest stays");
        assertFalse(ShortRender.blankBySize(blank, 0), "nothing to compare with");
    }

    @Test
    void realPicturesAreKept() throws Exception {
        assertFalse(ShortRender.blankFrame(jpeg(new Color(60, 60, 60), true)), "a pan with food");
        assertFalse(ShortRender.blankFrame(jpeg(new Color(0, 135, 0), true)), "green, but with something drawn on it");
        assertTrue(ShortRender.blankFrame(jpeg(Color.BLACK, false)), "one colour everywhere: nothing to show either");
        assertFalse(ShortRender.blankFrame(new byte[] {1, 2, 3}), "unreadable: not judged here");
        // QA 11/19: a dark greenish picture with texture is a real frame
        BufferedImage img = new BufferedImage(320, 180, BufferedImage.TYPE_INT_RGB);
        for (int y = 0; y < 180; y++) for (int x = 0; x < 320; x++) img.setRGB(x, y, new Color(10 + (x * 7 + y * 3) % 30, 90 + (x * 5 + y) % 60, 10 + (y * 11) % 30).getRGB());
        var out = new ByteArrayOutputStream(); ImageIO.write(img, "jpg", out);
        assertFalse(ShortRender.blankFrame(out.toByteArray()), "texture: not blank");
    }
}
