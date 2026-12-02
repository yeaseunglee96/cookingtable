package com.robotable.service;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import java.nio.file.Files;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/** S15P31E109-289: the startup database check lets a deployed (prod-jwt) service migrate only robotable_service_ databases. */
class DedicatedDatabaseTest {
    static final List<String> PROD = List.of("prod-jwt"), FIXTURE = List.of("local-fixture"), NONE = List.of();

    @Test void onlyServiceDatabasesPassUnderProdJwt() {
        assertTrue(Application.dedicatedDatabase("robotable_service_prod", false, PROD));
        assertFalse(Application.dedicatedDatabase("task209_isolated", false, PROD));
        assertFalse(Application.dedicatedDatabase("task209_isolated", false, List.of("prod-jwt", "local-fixture")));
        assertFalse(Application.dedicatedDatabase("robotable_service_prod", true, PROD));
        for (String name : new String[]{"recipe_pilot", "labels", "postgres", "robotable_servicex", "robotable_service", "Robotable_service_prod", "robotable_request"})
            assertFalse(Application.dedicatedDatabase(name, false, PROD), name);
        assertFalse(Application.dedicatedDatabase(null, false, PROD));
    }

    @Test void testDatabasesStayUsableOnlyForLocalFixture() {
        assertTrue(Application.dedicatedDatabase("task209_isolated", false, FIXTURE));
        assertTrue(Application.dedicatedDatabase("robotable_service_task283", false, FIXTURE));
        assertFalse(Application.dedicatedDatabase("task209_isolated", true, FIXTURE));
        assertFalse(Application.dedicatedDatabase("task209_isolated", false, NONE));
        assertFalse(Application.dedicatedDatabase("draft_upgrade", false, FIXTURE));
    }

    @Test void prodJwtServiceRefusesToStartOnTestOrResearchDatabases() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            var admin = new JdbcTemplate(pg.getPostgresDatabase());
            admin.execute("CREATE DATABASE task209_left_over");
            admin.execute("CREATE DATABASE robotable_service_with_research");
            new JdbcTemplate(pg.getDatabase("postgres", "robotable_service_with_research")).execute("CREATE SCHEMA recipe_pilot");
            for (String db : new String[]{"task209_left_over", "robotable_service_with_research"}) {
                var e = assertThrows(Exception.class, () -> new SpringApplicationBuilder(Application.class).profiles("prod-jwt").run(
                    "--server.port=0", "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/" + db,
                    "--spring.datasource.username=postgres", "--spring.datasource.password=",
                    "--service.artifact-root=" + Files.createTempDirectory("robotable-task289-"), "--spring.main.banner-mode=off",
                    "--service.auth.jwks-uri=http://127.0.0.1:9/unused"), db);
                Throwable root = e;
                while (root.getCause() != null) root = root.getCause();
                assertEquals("Dedicated service database required; research databases are refused", root.getMessage(), db);
                // Nothing was migrated into the refused database.
                assertEquals(0, new JdbcTemplate(pg.getDatabase("postgres", db))
                    .queryForObject("SELECT count(*) FROM pg_namespace WHERE nspname='robotable_service'", Integer.class), db);
            }
        }
    }
}
