package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.IntStream;
import javax.imageio.ImageIO;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.multipart.MultipartFile;

/**
 * S15P31E109-807: a long 27B reading sends its 192-frame pieces together when READ_OPENAI_PARALLEL > 1, and the result is the same
 * per-second timeline as the one-by-one loop. No model is called: a synthetic Pod answers one row per asked second.
 */
class StepReaderParallelTest {
    static final int FRAMES = 400;   // 192 + 192 + 16: three pieces

    @Test void piecesGoTogetherAndJoinInTimeOrder() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            var env = env(pg);
            var serial = run(env, 1, -1);
            assertEquals(1, serial.maxInFlight, "one by one");
            assertEquals(2, serial.contextPrompts, "pieces 2 and 3 carry the earlier rows");
            var parallel = run(env, 3, -1);
            assertTrue(parallel.maxInFlight >= 2, "pieces asked together, saw " + parallel.maxInFlight);
            assertEquals(0, parallel.contextPrompts, "parallel pieces carry no earlier rows");
            assertEquals(serial.seconds, parallel.seconds, "same per-second timeline");
            assertEquals(IntStream.range(0, FRAMES).boxed().toList(), parallel.seconds);
            assertEquals(5, parallel.usageRows, "3 pieces + recipe + ko");
        }
    }

    @Test void aPieceMissingASecondEndsTheReadingAsUnread() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            var result = run(env(pg), 3, 250);
            assertEquals(false, result.ok);
            assertEquals("unread", result.state);
        }
    }

    @Test void rejectsAnOutOfRangeSetting() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            var reader = reader(env(pg));
            assertThrows(IllegalArgumentException.class, () -> reader.openaiParallel(0));
            assertThrows(IllegalArgumentException.class, () -> reader.openaiParallel(17));
        }
    }

    record Env(JdbcTemplate db, DataSourceTransactionManager tx, UUID user) {}
    record Result(boolean ok, String state, int maxInFlight, int contextPrompts, List<Integer> seconds, int usageRows) {}

    static Env env(EmbeddedPostgres pg) {
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE parallel_read_test");
        String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/parallel_read_test";
        Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").load().migrate();
        var source = new DriverManagerDataSource(url, "postgres", "");
        var db = new JdbcTemplate(source);
        UUID user = UUID.randomUUID();
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "parallel-test", "동시판독시험");
        return new Env(db, new DataSourceTransactionManager(source), user);
    }

    static StepReader reader(Env e) throws Exception {
        return new StepReader(e.db(), null, e.tx(), true, "", "requested-test", "medium",
            160, 100, 100, 0, 0, 0, "test-salt", "openai", "http://127.0.0.1/v1", "never-sent", "test-adapter", 1, 3600);
    }

    /** dropSecond >= 0: the synthetic Pod leaves that second out of its answer */
    static Result run(Env e, int parallel, int dropSecond) throws Exception {
        var reader = reader(e);
        reader.openaiParallel(parallel);
        List<Integer> times = IntStream.range(0, FRAMES).boxed().toList();
        var image = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(64, 36, BufferedImage.TYPE_INT_RGB), "jpg", image);
        List<MultipartFile> frames = Collections.nCopies(FRAMES, new MockMultipartFile("image", "frame.jpg", "image/jpeg", image.toByteArray()));
        String koHead = reader.ko.substring(0, 40);
        AtomicInteger inFlight = new AtomicInteger(), max = new AtomicInteger();
        List<String> prompts = new CopyOnWriteArrayList<>();
        Pattern head = Pattern.compile("The (\\d+) frames are in"), list = Pattern.compile("\\d+(?:, \\d+)+");
        reader.useModel((images, prompt) -> {
            if (images.isEmpty()) {
                String text = prompt.contains(koHead) ? "{\"ko\":[\"양파 썰기\"]}" : "{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":" + FRAMES + "}]}";
                return new StepReader.Answer(text, 20, 10, 0, "synthetic-actual");
            }
            prompts.add(prompt);
            max.accumulateAndGet(inFlight.incrementAndGet(), Math::max);
            try { Thread.sleep(300); } finally { inFlight.decrementAndGet(); }
            Matcher h = head.matcher(prompt);
            assertTrue(h.find());
            int n = Integer.parseInt(h.group(1));
            List<Integer> asked = new ArrayList<>();
            Matcher m = list.matcher(prompt.substring(h.end()));
            while (m.find()) {
                String[] parts = m.group().split(", ");
                if (parts.length == n) { for (String p : parts) asked.add(Integer.parseInt(p)); break; }
            }
            assertEquals(n, asked.size(), "asked seconds are in the prompt");
            String rows = String.join(",", asked.stream().filter(t -> t != dropSecond)
                .map(t -> "{\"t\":" + t + ",\"verb\":\"cut\",\"object\":\"onion\",\"desc\":\"양파를 썬다\"}").toList());
            return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 20, 10, 0, "synthetic-actual");
        });
        reader.checkRequest(FRAMES, times, frames, 1);
        var answer = reader.readSteps(new StepReader.Who(e.user(), null, null), null, FRAMES, times, frames, 1);
        UUID read = UUID.fromString(answer.get("read_id").toString());
        String state = e.db().queryForObject("SELECT state FROM app_service.step_read WHERE id=?", String.class, read);
        List<Integer> seconds = new ArrayList<>();
        Object readings = answer.get("readings");
        if (readings instanceof List<?> rs) for (Object r : rs) seconds.add(((tools.jackson.databind.JsonNode) r).path("t").asInt());
        int usage = e.db().queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id=? AND ok", Integer.class, read);
        int context = (int) prompts.stream().filter(p -> p.contains("Earlier observations from this same video")).count();
        return new Result(Boolean.TRUE.equals(answer.get("ok")), state, max.get(), context, seconds, usage);
    }
}
