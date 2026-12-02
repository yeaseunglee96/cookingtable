package com.robotable.app;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * Cross-origin access for local tests only (e.g. the app's web build on another port).
 * Empty by default: on the team server the app and this API share one origin through nginx, so no CORS is needed.
 */
@Configuration
class Cors implements WebMvcConfigurer {
    @Value("${app.cors-origins:}")
    String origins;

    @Override
    public void addCorsMappings(CorsRegistry r) {
        if (origins.isBlank()) return;
        r.addMapping("/api/app/v1/**").allowedOrigins(origins.split(","))
            .allowedMethods("GET", "POST", "PUT").allowedHeaders("Content-Type", "X-Owner-Id");
    }
}
