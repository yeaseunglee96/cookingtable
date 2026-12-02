package com.robotable.auth;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;

/**
 * Runs the service on this PC for a real login check: http://localhost:8020/api/auth/oauth2/authorization/kakao
 *
 * A throwaway PostgreSQL 16 and the signing key in .local/ (made on first run, never committed). Provider keys come
 * from .local/oauth.env (KAKAO_CLIENT_ID=..., KAKAO_CLIENT_SECRET=..., GOOGLE_...) and are passed as properties
 * without being printed. The matching Redirect URI http://localhost:8020/api/auth/oauth2/callback/<provider> must be
 * registered in the provider console. Stop with Ctrl+C; the database disappears with it.
 */
public class LocalDevRun {
    public static void main(String[] args) throws Exception {
        Path local = Path.of(".local");
        Files.createDirectories(local);
        Path key = local.resolve("signing.pem");
        if (!Files.exists(key)) Files.copy(AuthServiceIntegrationTest.newKey(local, "signing.tmp", 2048), key);
        Files.deleteIfExists(local.resolve("signing.tmp"));

        List<String> props = new ArrayList<>(List.of("--server.port=8020", "--auth.signing-key-file=" + key.toAbsolutePath(),
            "--auth.public-base-url=http://localhost:8020", "--spring.main.banner-mode=off"));
        Path env = local.resolve("oauth.env");
        if (Files.exists(env)) for (String line : Files.readAllLines(env)) {
            int i = line.indexOf('=');
            if (i <= 0 || line.isBlank() || line.startsWith("#")) continue;
            String name = line.substring(0, i).trim(), value = line.substring(i + 1).trim();
            String provider = name.startsWith("KAKAO_") ? "kakao" : name.startsWith("GOOGLE_") ? "google" : null;
            if (provider == null || value.isEmpty()) continue;
            String field = name.endsWith("_CLIENT_ID") ? "client-id" : name.endsWith("_CLIENT_SECRET") ? "client-secret" : name.endsWith("_PKCE") ? "pkce" : null;
            if (field != null) props.add("--auth.provider." + provider + "." + field + "=" + value);
        }

        EmbeddedPostgres pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        Runtime.getRuntime().addShutdownHook(new Thread(() -> { try { pg.close(); } catch (Exception ignored) {} }));
        props.add("--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/postgres");
        props.add("--spring.datasource.username=postgres");
        props.add("--spring.datasource.password=");
        new SpringApplicationBuilder(Application.class).run(props.toArray(String[]::new));
        System.out.println("auth-service on http://localhost:8020 — open /api/auth/oauth2/authorization/kakao");
    }
}
