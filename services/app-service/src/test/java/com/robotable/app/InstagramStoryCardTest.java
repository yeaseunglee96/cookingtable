package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.util.List;

import javax.imageio.ImageIO;

import org.junit.jupiter.api.Test;

import com.robotable.app.ShortRender.Look;

/** S15P31E109-534: the story's photo card follows the look's picture area, so the clean look does not hide the dish behind its title. */
class InstagramStoryCardTest {
    /** a dark 1920x1080 photo with a white square in its middle */
    static byte[] photo() throws Exception {
        var im = new BufferedImage(1920, 1080, BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics();
        g.setColor(new Color(30, 30, 30)); g.fillRect(0, 0, 1920, 1080);
        g.setColor(Color.WHITE); g.fillRect(960 - 150, 540 - 150, 300, 300);
        g.dispose();
        var bo = new ByteArrayOutputStream(); ImageIO.write(im, "jpg", bo);
        return bo.toByteArray();
    }

    static int brightness(BufferedImage im, int x, int y) {
        int p = im.getRGB(x, y);
        return (((p >> 16) & 255) + ((p >> 8) & 255) + (p & 255)) / 3;
    }

    static BufferedImage card(String look) throws Exception {
        var ig = new InstagramPublish(null, null, new ShortRender(null, null, "ffmpeg"), "", "", "", "", "");
        byte[] jpg = ig.storyCard(photo(), "불고기", 4, List.of("양파 볶기", "고기 넣기"), Look.of(look), "");
        return ImageIO.read(new ByteArrayInputStream(jpg));
    }

    @Test void thePolaroidKeepsThePhotoInItsWindowWithTheDishInTheMiddleOfIt() throws Exception {
        var polaroid = card("polaroid");
        assertEquals(720, polaroid.getWidth());
        assertEquals(1280, polaroid.getHeight());
        // the cream paper covers everything around the 600x600 window at (60, 260); the photo is cover-fitted into the window, so the white square
        // (the photo's middle) is at the middle of the window, y = 560, and not at the middle of the screen, y = 640
        assertTrue(brightness(polaroid, 360, 560) > 200, "the middle of the photo is at the middle of the window");
        assertTrue(brightness(polaroid, 80, 280) < 90, "the photo's corner is dark, inside the window");
        assertTrue(brightness(polaroid, 20, 20) > 230, "cream paper around it");
    }

    @Test void theOtherLooksStillFillTheWholeScreen() throws Exception {
        for (String look : List.of("retro", "magazine", "neon", "counter", "sticker", "timeline", "wide", "speed", "vlog")) {
            if (look.equals("vlog")) continue;   // the old name of the polaroid
            var im = card(look);
            assertEquals(1280, im.getHeight());
            // the photo's middle is the middle of the screen, y = 640; low on the screen (y = 1100) it is the dark background again
            // (look at an edge column, x = 680, away from any caption)
            assertTrue(brightness(im, 360, 780) > 120 || brightness(im, 360, 700) > 120, look + ": the dish is in the middle of the screen");
            assertTrue(brightness(im, 680, 1100) < 140, look + ": and the dark photo background below");
        }
    }

    @Test void anOlderAppsOldNameGivesTheNewDesign() throws Exception {
        // vlog was the old name of the look that is now the polaroid: the same photo window
        var im = card("vlog");
        assertTrue(brightness(im, 360, 560) > 200 && brightness(im, 20, 20) > 230);
    }
}
