package com.robotable.service;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import javax.sql.DataSource;
import java.util.Arrays;
import java.util.List;
import org.flywaydb.core.Flyway;

@SpringBootApplication
@org.springframework.scheduling.annotation.EnableScheduling
public class Application {
    public static void main(String[] args) { SpringApplication.run(Application.class, args); }

    // Dedicated, empty service database required. No baseline/clean/repair on existing schemas.
    @Bean
    Flyway serviceMigrations(DataSource ds,org.springframework.core.env.Environment env) throws java.sql.SQLException {
        if(!"127.0.0.1".equals(env.getProperty("server.address")))
            throw new IllegalArgumentException("Local validation requires loopback binding");
        try(var c=ds.getConnection();var s=c.createStatement();var r=s.executeQuery(
            "SELECT current_database(), EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='recipe_pilot')")) {
            r.next();
            if(!dedicatedDatabase(r.getString(1),r.getBoolean(2),Arrays.asList(env.getActiveProfiles())))
                throw new IllegalArgumentException("Dedicated service database required; research databases are refused");
        }
        var flyway = Flyway.configure().dataSource(ds).defaultSchema("public")
            .locations("classpath:db/migration").cleanDisabled(true).load();
        flyway.migrate();
        return flyway;
    }

    // task209_ names are the local fixture/test databases; outside local-fixture (and always under prod-jwt)
    // only robotable_service_ names may be migrated, so a deploy pointed at a leftover test DB stops here.
    static boolean dedicatedDatabase(String name, boolean hasRecipePilot, List<String> profiles) {
        if (name == null || hasRecipePilot) return false;
        if (name.startsWith("robotable_service_")) return true;
        return name.startsWith("task209_") && profiles.contains("local-fixture") && !profiles.contains("prod-jwt");
    }
}
