package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.stream.IntStream;
import javax.imageio.ImageIO;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.multipart.MultipartFile;

/** 실제 PostgreSQL을 47판에서 48판으로 올린 뒤 유료 호출 없이 초별 판독 저장을 검증한다. */
class ReadOneSecondIntegrationTest {
    @Test void upgradesExistingIntervalsAndStoresOneSecondReadingAndLog() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE read_one_second_test");
            String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/read_one_second_test";
            migrate(url, "47");
            var source = new DriverManagerDataSource(url, "postgres", "");
            var db = new JdbcTemplate(source);
            UUID user = UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "sampling-test", "초별판독시험");
            UUID legacy = insertReading(db, user, 3);
            assertThrows(DataIntegrityViolationException.class, () -> insertReading(db, user, 1));

            migrate(url, "48");
            assertEquals("48", db.queryForObject("SELECT version FROM app_service.flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1", String.class));
            assertEquals(3, db.queryForObject("SELECT every_s FROM app_service.step_read WHERE id=?", Integer.class, legacy));
            for (int every : List.of(3, 6, 9, 12)) assertNotNull(insertReading(db, user, every));
            assertThrows(DataIntegrityViolationException.class, () -> insertReading(db, user, 2));

            var transactions = new DataSourceTransactionManager(source);
            var oneSecond = new StepReader(db, null, transactions, true, "", "requested-test", "medium",
                160, 20, 40, 0, 0, 0, "test-salt", "openai", "http://127.0.0.1/v1", "never-sent", "test-adapter", 1, 192);
            runAndVerify(oneSecond, db, user, 1);
            var threeSeconds = new StepReader(db, null, transactions, true, "never-sent", "requested-test", "medium",
                160, 20, 40, 0, 0, 0, "test-salt");
            runAndVerify(threeSeconds, db, user, 3);
        }
    }

    private static void runAndVerify(StepReader reader, JdbcTemplate db, UUID user, int every) throws Exception {
        int duration = 3 * every;
        List<Integer> times = IntStream.range(0, 3).map(t -> t * every).boxed().toList();
        var image = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(64, 36, BufferedImage.TYPE_INT_RGB), "jpg", image);
        List<MultipartFile> frames = Collections.nCopies(3, new MockMultipartFile("image", "frame.jpg", "image/jpeg", image.toByteArray()));
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            String text;
            if (!images.isEmpty()) {
                String rows = String.join(",", times.stream().map(t -> "{\"t\":" + t + ",\"verb\":\"cut\",\"object\":\"onion\",\"desc\":\"양파를 썬다\"}").toList());
                text = "{\"seconds\":[" + rows + "]}";
            } else if (prompt.contains(koHead)) text = "{\"ko\":[\"양파 썰기\"]}";
            else text = "{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":" + duration + "}]}";
            return new StepReader.Answer(text, 20, 10, 0, "synthetic-actual");
        });
        reader.checkRequest(duration, times, frames, every);
        var answer = reader.readSteps(new StepReader.Who(user, null, null), null, duration, times, frames, every);
        assertEquals(true, answer.get("ok"));
        UUID read = UUID.fromString(answer.get("read_id").toString());
        var saved = db.queryForMap("SELECT every_s,frames,state,requested_model,model,build_id FROM app_service.step_read WHERE id=?", read);
        assertEquals(every, saved.get("every_s"));
        assertEquals(3, saved.get("frames"));
        assertEquals("ok", saved.get("state"));
        assertEquals("requested-test", saved.get("requested_model"));
        assertEquals("synthetic-actual", saved.get("model"));
        assertEquals(reader.buildId, saved.get("build_id"));
        var log = db.queryForMap("SELECT jsonb_array_length(seconds) AS frames,jsonb_array_length(recipe) AS steps,ko->>0 AS label,seconds->2->>'t' AS last_time FROM app_service.step_read_log WHERE read_id=?", read);
        assertEquals(3, log.get("frames"));
        assertEquals(1, log.get("steps"));
        assertEquals("양파 썰기", log.get("label"));
        assertEquals(String.valueOf(2 * every), log.get("last_time"));
        assertEquals(3, db.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id=? AND ok AND model='synthetic-actual'", Integer.class, read));
    }

    private static void migrate(String url, String version) {
        Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").target(version).load().migrate();
    }

    private static UUID insertReading(JdbcTemplate db, UUID user, int every) {
        UUID read = UUID.randomUUID();
        db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s) VALUES (?,?,?,?,?,?,3,1,?)",
            read, user, "legacy-test", "medium", "v1", "a".repeat(64), every);
        return read;
    }
}
