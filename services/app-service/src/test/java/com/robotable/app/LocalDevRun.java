package com.robotable.app;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * 로컬에서 앱 서비스를 DB 설치 없이 띄운다 (S15P31E109-537). 쓰고 버리는 PostgreSQL 16 을 같이 띄우므로 끄면 자료도 사라진다.
 *   ./mvnw.cmd test-compile exec:java "-Dexec.mainClass=com.robotable.app.LocalDevRun" "-Dexec.classpathScope=test"
 * 127.0.0.1:8010 에서 듣는다. 로그인은 X-Owner-Id 머리말(dev-header)이고, 관리자 API 열쇠는 "local-admin" 이다. 둘 다 이 PC 안에서만 쓰는 값이다.
 * 유료 호출은 없다: 단계 읽기(READ_ENABLED)와 음성(GOOGLE_TTS_API_KEY)은 환경 변수를 주지 않으면 꺼져 있다.
 */
public class LocalDevRun {
    public static void main(String[] args) throws Exception {
        var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE app_service_local");
        Runtime.getRuntime().addShutdownHook(new Thread(() -> { try { pg.close(); } catch (Exception ignored) { /* going down anyway */ } }));
        new SpringApplicationBuilder(Application.class).run("--server.port=8010",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/app_service_local",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--app.auth.mode=dev-header", "--app.admin-key=local-admin");
    }
}
