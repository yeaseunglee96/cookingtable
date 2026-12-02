package com.robotable.app;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import javax.imageio.ImageIO;

import org.springframework.http.HttpStatus;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

/**
 * 숏폼 장면 고르기 (S15P31E109-531). A step's clip used to be taken at a fixed point (its key moment or 60 % in); for "팬에 기름
 * 두르기" that was an empty pan where nothing moved, which reads as a frozen video. The phone sends, per step, a few candidate
 * moments as pairs of tiny frames 0.4 s apart (probe_{step}_{candidate}_a / _b); this answers, per step, the candidate whose pair
 * differs the most (hands, spatula, food moving). The phone then takes the real burst there. Only reads the pictures: nothing is kept.
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class ShortMotion {
    static final int MAX_STEPS = 10, MAX_CANDIDATES = 8, SIDE = 48;
    static final long MAX_PROBE_BYTES = 200_000;   // one tiny frame; a real photo here is a mistake

    @PostMapping(value = "/short/probe", consumes = "multipart/form-data")
    Map<String, Object> probe(@Caller.Owner String owner, @RequestParam MultiValueMap<String, MultipartFile> parts) throws Exception {
        List<Integer> best = new ArrayList<>();
        List<List<Double>> scores = new ArrayList<>();
        for (int s = 0; s < MAX_STEPS; s++) {
            List<Double> row = new ArrayList<>();
            for (int c = 0; c < MAX_CANDIDATES; c++) {
                MultipartFile a = parts.getFirst("probe_" + s + "_" + c + "_a"), b = parts.getFirst("probe_" + s + "_" + c + "_b");
                if (a == null || b == null) break;
                row.add(motion(gray(a), gray(b)));
            }
            if (row.isEmpty()) break;
            scores.add(row);
            best.add(busiest(row));
        }
        if (best.isEmpty()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "no probe pairs");
        return Map.of("best", best, "scores", scores);
    }

    /** the candidate that moves the most; on a near tie (within 10 %) the earlier one, so a still step keeps a stable choice */
    static int busiest(List<Double> row) {
        int k = 0;
        for (int i = 1; i < row.size(); i++) if (row.get(i) > row.get(k) * 1.1 + 1e-9) k = i;
        return k;
    }

    /** a frame shrunk to SIDE x SIDE grey levels (the picture's own shape does not matter for "did it change") */
    static int[] gray(MultipartFile f) throws Exception {
        if (f.getSize() > MAX_PROBE_BYTES) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "probe frames are tiny");
        BufferedImage im = ImageIO.read(new ByteArrayInputStream(f.getBytes()));
        if (im == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a probe frame could not be read");
        return gray(im);
    }
    static int[] gray(BufferedImage im) {
        int[] g = new int[SIDE * SIDE];
        int w = im.getWidth(), h = im.getHeight();
        for (int y = 0; y < SIDE; y++) for (int x = 0; x < SIDE; x++) {
            int p = im.getRGB(Math.min(w - 1, x * w / SIDE), Math.min(h - 1, y * h / SIDE));
            g[y * SIDE + x] = (((p >> 16) & 255) * 299 + ((p >> 8) & 255) * 587 + (p & 255) * 114) / 1000;
        }
        return g;
    }
    /** mean absolute grey difference, 0..255 */
    static double motion(int[] a, int[] b) {
        long sum = 0;
        for (int i = 0; i < a.length; i++) sum += Math.abs(a[i] - b[i]);
        return (double) sum / a.length;
    }
}
