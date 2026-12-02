package com.robotable.app;

import java.awt.image.BufferedImage;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

import javax.imageio.ImageIO;

import jakarta.servlet.http.HttpServletRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import com.robotable.app.ShortCaptions.Facts;
import com.robotable.app.ShortRender.Look;

/**
 * 인스타그램 카드뉴스를 숏폼과 같은 8가지 디자인으로 서버에서 그린다 (S15P31E109-870).
 * 앱이 폰에서 Pretendard 로 직접 그리던 4:5 카드는 숏폼(리틱체, 승인된 시안 8가지)과 모양이 달랐다. 리틱체는 글꼴 파일을 서버 밖으로 내보낼 수 없어서
 * (fonts/REATIC-LICENSE.txt) 서버가 1080x1350 그림으로 그려 주고, 앱은 그 그림을 미리 보고 인스타그램 캐러셀에 그대로 올린다.
 *
 * <h3>올리는 규약 (POST /api/app/v1/publish/cards, multipart/form-data)</h3>
 * <ul>
 *   <li>dish(1~40자), minutes, mark, style(retro·magazine·neon·counter·sticker·polaroid·timeline·wide, 숏폼과 같은 이름·옛 이름도 받는다), hook, cta,
 *       level·serv·date·at(숏폼과 같은 덧붙임), label(단계마다 하나, 1~30개)</li>
 *   <li>사진: {@code photo_0 … photo_N}(단계 번호가 이름에 들어간다, 없는 단계는 건너뛴다) 또는 {@code image}(단계마다 하나, label 과 같은 수). 단계 사진은 JPEG/PNG,
 *       한 장 5 MB 이하, 전체 60 MB 이하. {@code cover}(없어도 됨)는 표지 사진이고, 없으면 마지막 단계 사진을 쓴다.</li>
 * </ul>
 *
 * <h3>카드</h3>
 * 표지(요리 이름·리틱체 제목·단계 수) → 단계마다 한 장(사진, 번호·이름, 디자인의 진행 막대·점) → 마무리(완성! + 마크를 켰을 때 작은 쿠킹테이블 표시).
 * 인스타그램 캐러셀은 10장까지라 단계 카드는 8장까지다. 단계가 더 많으면 이름이 가장 짧은 이웃한 두 단계부터 하나로 합쳐 8장으로 만든다
 * ("마늘 썰기 · 양파 썰기", 사진은 합친 마지막 단계의 것, 번호는 카드 기준으로 새로 매긴다). 응답의 {@code cards[].from} 이 카드마다 어느 단계를 합쳤는지 알려 준다.
 *
 * <h3>돌려주는 것</h3>
 * 카드마다 publish_media 에 JPEG(인스타그램은 JPEG 만 받는다)로 두고 {@code media_id}·{@code url}(공개 주소)을 준다. 앱은 url 로 미리 보고,
 * 인스타그램에는 {@code POST /publish/instagram/carousel} 에 {@code media_id} 를 순서대로 넘겨 올린다(사진을 다시 올릴 필요가 없다).
 * 카드 id 는 {@link #ID_MARK} 로 시작해서 한 시간이 지난 카드는 같은 사람이 다시 그릴 때, 하루가 지난 카드는 밤마다 지운다(블로그 사진처럼 쌓이지 않게).
 */
@RestController
@RequestMapping("/api/app/v1/publish")
class CardNews {
    private static final Logger log = LoggerFactory.getLogger(CardNews.class);
    /** 인스타그램 캐러셀의 한도 10장 = 표지 + 단계 8장 + 마무리 */
    static final int MAX_CARDS = InstagramPublish.MAX_PHOTOS, MAX_STEP_CARDS = MAX_CARDS - 2;
    /** 앱이 보내는 단계 수 상한(합쳐서 8장으로 줄인다), 사진 한도 */
    static final int MAX_STEPS_IN = 30;
    // the service runs with a 512 MiB heap (deploy/robotable-app.service): photos are checked from their stream and decoded one at a time, never all held as bytes,
    // and a decoded photo is at most 16 megapixels (about 64 MB)
    static final long MAX_BYTES_TOTAL = 60L << 20, MAX_PIXELS = 16_000_000L;
    static final float QUALITY = 0.92f;
    /** 카드 id 의 머리(16진수 8자) + 무작위 24자 = 32자. 머리로 카드를 알아보고 오래된 것을 치운다(다른 사진 id 와 겹칠 확률은 2^-32) */
    static final String ID_MARK = "ca4d5e10";
    static final int KEEP_HOURS = 1, SWEEP_DAYS = 1;
    private static final Semaphore RENDERS = new Semaphore(2);   // like the short: two at a time (each holds a decoded photo and a 1080x1350 picture)

    private final JdbcTemplate db;
    private final AppApi app;
    private final SecureRandom random = new SecureRandom();
    final CardLooks looks;

    CardNews(JdbcTemplate db, AppApi app) {
        this.db = db; this.app = app;
        this.looks = new CardLooks(ShortFonts.shared());
    }

    /** 카드 한 장의 계획: 어느 단계들을 합친 카드인가(원래 단계 번호, 0부터)와 카드에 쓸 이름 */
    record Group(List<Integer> from, String label) {}

    /**
     * 단계 이름들을 카드 max 장 안으로 묶는다. 넘치지 않으면 한 단계가 한 장이다. 넘치면 이웃한 두 단계를 합친 이름이 가장 짧은 쪽부터(같으면 앞쪽)
     * 하나로 합친다: 짧은 이름끼리 합치면 두 줄 안에 읽히고, 긴 이름은 그대로 두기 때문이다. 합친 이름은 " · "로 잇는다.
     */
    static List<Group> group(List<String> names, int max) {
        List<Group> g = new ArrayList<>();
        for (int i = 0; i < names.size(); i++) g.add(new Group(List.of(i), ShortCaptions.clean(names.get(i))));
        while (g.size() > Math.max(1, max)) {
            int best = 0, bestLen = Integer.MAX_VALUE;
            for (int j = 0; j + 1 < g.size(); j++) {
                String both = joined(g.get(j).label(), g.get(j + 1).label());
                int len = both.codePointCount(0, both.length());
                if (len < bestLen) { bestLen = len; best = j; }
            }
            Group a = g.get(best), b = g.get(best + 1);
            List<Integer> from = new ArrayList<>(a.from());
            from.addAll(b.from());
            g.set(best, new Group(List.copyOf(from), joined(a.label(), b.label())));
            g.remove(best + 1);
        }
        return g;
    }

    private static String joined(String a, String b) { return a.isEmpty() ? b : b.isEmpty() ? a : a + " · " + b; }

    @PostMapping(value = "/cards", consumes = "multipart/form-data")
    Map<String, Object> render(@Caller.Owner String owner, @RequestParam String dish, @RequestParam(defaultValue = "1") int minutes,
                               HttpServletRequest request,
                               @RequestParam(name = "image", required = false) List<MultipartFile> images,
                               @RequestParam MultiValueMap<String, MultipartFile> parts,
                               @RequestParam(defaultValue = "true") boolean mark, @RequestParam(defaultValue = "retro") String style,
                               @RequestParam(defaultValue = "") String hook, @RequestParam(defaultValue = "") String cta,
                               @RequestParam(defaultValue = "") String level, @RequestParam(defaultValue = "") String serv,
                               @RequestParam(defaultValue = "") String date,
                               @RequestParam(name = "at", required = false) List<Integer> at) throws Exception {
        Look look = Look.of(style);
        if (hook.length() > 40 || cta.length() > 40) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "hook and cta up to 40 characters");
        if (dish.isBlank() || dish.length() > 40) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "dish 1~40 characters");
        if (level.length() > 20 || serv.length() > 20 || date.length() > 20) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "level, serv and date up to 20 characters");
        // the raw values: a List<String> parameter would split ONE label that has a comma ("양파, 고추 볶기") into two steps
        List<String> labels = request.getParameterValues("label") == null ? List.of() : List.of(request.getParameterValues("label"));
        int n = labels.size();
        if (n < 1 || n > MAX_STEPS_IN) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "1~" + MAX_STEPS_IN + " steps");
        List<MultipartFile> legacy = images == null ? List.of() : images.stream().filter(f -> !f.isEmpty()).toList();
        if (!legacy.isEmpty() && legacy.size() != n) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "one photo per step");
        for (String k : parts.keySet()) {
            if (!k.startsWith("photo_")) continue;
            int idx = -1;
            try { idx = Integer.parseInt(k.substring(6)); } catch (NumberFormatException ignored) { /* stays -1 */ }
            if (idx < 0 || idx >= n) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "a photo for a step that does not exist: " + k);
        }
        // which file is which step's photo (a step with none is drawn on a plain background) and the cover picture; the sizes are added up before any file is read
        MultipartFile[] files = new MultipartFile[n];
        long total = 0;
        for (int i = 0; i < n; i++) {
            List<MultipartFile> named = parts.get("photo_" + i);
            MultipartFile f = named != null && !named.isEmpty() ? named.get(0) : legacy.isEmpty() ? null : legacy.get(i);
            if (f == null || f.isEmpty()) continue;
            files[i] = f;
            total += f.getSize();
        }
        List<MultipartFile> cv = parts.get("cover");
        MultipartFile coverFile = cv != null && !cv.isEmpty() && !cv.get(0).isEmpty() ? cv.get(0) : null;
        if (coverFile != null) total += coverFile.getSize();
        if (total > MAX_BYTES_TOTAL) throw new ResponseStatusException(HttpStatusCode.valueOf(413), "up to 60 MB of photos in all");
        // every photo checked once from its stream (not read into memory): real JPEG/PNG pictures of a sane size; they are decoded one card at a time later
        for (int i = 0; i < n; i++) if (files[i] != null) check(files[i]);
        if (coverFile != null) check(coverFile);
        UUID user = app.userId(owner);

        List<String> names = new ArrayList<>();
        for (int i = 0; i < n; i++) names.add(labels.get(i).isBlank() ? "단계 " + (i + 1) : labels.get(i).strip());
        List<Group> groups = group(names, MAX_STEP_CARDS);
        // the clock of a card = when its first step starts in the video (only the timeline look shows it)
        List<Integer> clocks = new ArrayList<>();
        for (Group gr : groups) {
            int first = gr.from().get(0);
            clocks.add(at != null && first < at.size() && at.get(first) != null ? at.get(first) : -1);   // -1: not known (the card shows no clock)
        }
        Facts facts = new Facts(level, serv, date, clocks);
        List<String> cardLabels = groups.stream().map(Group::label).toList();
        int m = groups.size();
        int lastPhoto = -1;
        for (int i = n - 1; i >= 0; i--) if (files[i] != null) { lastPhoto = i; break; }
        MultipartFile finished = coverFile != null ? coverFile : lastPhoto >= 0 ? files[lastPhoto] : null;   // the finished dish: the cover (and the ending) picture
        MultipartFile closing = lastPhoto >= 0 ? files[lastPhoto] : coverFile;
        int min = Math.max(1, minutes);

        if (!RENDERS.tryAcquire(30, TimeUnit.SECONDS)) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "busy, try again");
        List<String> kept = new ArrayList<>();
        boolean done = false;
        try {
            long t0 = System.nanoTime();
            List<Map<String, Object>> cards = new ArrayList<>();
            cards.add(keep(user, kept, "cover", -1, List.of(), looks.cover(look, decode(finished), dish.strip(), m, min, hook.strip(), facts, mark, null)));
            for (int i = 0; i < m; i++) {
                int pick = -1;   // the photo of a merged card: the last of its steps that has one
                for (int s : groups.get(i).from()) if (files[s] != null) pick = s;
                cards.add(keep(user, kept, "step", i, groups.get(i).from(), looks.step(look, pick < 0 ? null : decode(files[pick]), i, cardLabels, min, facts, dish.strip(), mark, null)));
            }
            cards.add(keep(user, kept, "end", -1, List.of(), looks.end(look, decode(closing), dish.strip(), mark, cta.strip(), m, min, facts, null)));
            dropStale(user);
            done = true;
            long bytes = cards.stream().mapToLong(c -> (Integer) c.get("bytes")).sum();
            log.info("cards {}: {} steps -> {} step cards, {} KB out, {} ms", look.key(), n, m, bytes / 1024, (System.nanoTime() - t0) / 1_000_000);
            var out = new LinkedHashMap<String, Object>();
            out.put("style", look.key());
            out.put("width", CardLooks.OUT_W); out.put("height", CardLooks.OUT_H); out.put("format", "jpeg");
            out.put("steps", n); out.put("shown", m); out.put("merged", n > m);
            out.put("count", cards.size());
            out.put("cards", cards);
            out.put("media_ids", cards.stream().map(c -> c.get("media_id")).toList());
            return out;
        } finally {
            RENDERS.release();
            if (!done) PublishMediaCleanup.drop(db, user, kept);
        }
    }

    /** one rendered card: kept as a JPEG in publish_media (its id goes into kept so a failed request can remove it again) */
    private Map<String, Object> keep(UUID user, List<String> kept, String kind, int step, List<Integer> from, BufferedImage card) throws Exception {
        byte[] jpg = CardLooks.jpeg(card, QUALITY);
        String id = newId();
        db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?,?,?,?)", id, user, "image/jpeg", jpg);
        kept.add(id);
        var c = new LinkedHashMap<String, Object>();
        c.put("kind", kind); c.put("step", step); c.put("from", from);
        c.put("media_id", id); c.put("url", GooglePublish.MEDIA + id); c.put("bytes", jpg.length);
        return c;
    }

    String newId() {
        byte[] b = new byte[12]; random.nextBytes(b);
        return ID_MARK + HexFormat.of().formatHex(b);
    }

    /** a photo of this request, looked at from its stream: 5 MB at most, a real JPEG/PNG (the first bytes, not the phone's label), and not so many pixels that decoding it would exhaust the memory */
    static void check(MultipartFile f) throws Exception {
        if (f.getSize() > GooglePublish.MAX_PHOTO_BYTES) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be images of 5 MB or less");
        byte[] head;
        try (var in = f.getInputStream()) { head = in.readNBytes(16); }
        String mime = PublishFiles.photo(head);
        if (!mime.equals("image/jpeg") && !mime.equals("image/png")) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "photos must be JPEG or PNG files");
        long[] size = size(f);
        if (size == null) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo could not be read");
        if (size[0] * size[1] > MAX_PIXELS) throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo is too large in pixels");
    }

    /** width and height from the picture's header (the pixels are not decoded); null when no reader understands it */
    static long[] size(MultipartFile f) {
        try (var in = f.getInputStream(); var iis = new javax.imageio.stream.MemoryCacheImageInputStream(in)) {
            var readers = ImageIO.getImageReaders(iis);
            if (!readers.hasNext()) return null;
            var r = readers.next();
            try { r.setInput(iis); return new long[] {r.getWidth(0), r.getHeight(0)}; } finally { r.dispose(); }
        } catch (java.io.IOException | RuntimeException e) { return null; }
    }

    /** the picture of a photo (null: no photo, the card is drawn on a dark background); a photo that cannot be decoded is a 415, not a 500 */
    BufferedImage decode(MultipartFile f) {
        if (f == null) return null;
        // the compressed bytes (5 MB at most) are cached in memory, not in a temp file: the service writes no files.
        // (ImageIO.read(ImageInputStream) closes the image stream itself: closing it a second time would throw)
        try (var in = f.getInputStream()) {
            BufferedImage im = ImageIO.read(new javax.imageio.stream.MemoryCacheImageInputStream(in));
            if (im != null) return im;
        } catch (java.io.IOException | RuntimeException e) {
            log.warn("card photo not decoded: {}", e.getClass().getSimpleName());
        }
        throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "a photo could not be read");
    }

    /** this person's older cards go (not the ones just made), so a phone that redraws on every style change does not pile up pictures. Best effort. */
    private void dropStale(UUID user) {
        try {
            db.update("DELETE FROM app_service.publish_media WHERE user_id = ? AND id LIKE ? AND created_at < clock_timestamp() - make_interval(hours => ?)", user, ID_MARK + "%", KEEP_HOURS);
        } catch (RuntimeException e) {
            log.warn("old cards not removed: {}", e.getClass().getSimpleName());
        }
    }

    /** every night: cards older than a day (Instagram has its own copy once a post is FINISHED, and an unposted preview is of no use any more) */
    @Scheduled(cron = "0 40 4 * * *", zone = "Asia/Seoul")
    void nightly() { sweep(SWEEP_DAYS); }

    int sweep(int days) {
        int n = db.update("DELETE FROM app_service.publish_media WHERE id LIKE ? AND created_at < clock_timestamp() - make_interval(days => ?)", ID_MARK + "%", days);
        if (n > 0) log.info("card cleanup: {} old cards removed", n);
        return n;
    }
}
