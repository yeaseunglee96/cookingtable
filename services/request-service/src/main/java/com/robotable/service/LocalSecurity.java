package com.robotable.service;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.core.userdetails.User;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.provisioning.InMemoryUserDetailsManager;
import org.springframework.security.web.SecurityFilterChain;

/** Local fixture identity adapter only. Deployment customer authentication lives in ProdJwtSecurity (prod-jwt). */
@Configuration
public class LocalSecurity {
    // prod-jwt brings its own chain (ProdJwtSecurity); every other non-fixture profile still denies all.
    @Bean @Profile("!local-fixture & !prod-jwt")
    SecurityFilterChain disabledOutsideFixture(HttpSecurity http) throws Exception {
        return http.authorizeHttpRequests(a -> a.anyRequest().denyAll()).build();
    }
    @Bean @Profile("local-fixture")
    UserDetailsService fixtureIdentities() {
        return new InMemoryUserDetailsManager(
            User.withUsername("alice").password("{noop}fixture-alice").roles("CUSTOMER").build(),
            User.withUsername("bob").password("{noop}fixture-bob").roles("CUSTOMER").build(),
            User.withUsername("worker").password("{noop}fixture-worker").roles("WORKER").build(),
            User.withUsername("ops").password("{noop}fixture-ops").roles("OPS").build(),
            User.withUsername("researcher").password("{noop}fixture-researcher").roles("RESEARCH").build(),
            User.withUsername("researcher-b").password("{noop}fixture-researcher-b").roles("RESEARCH").build());
    }
    @Bean @Profile("local-fixture")
    SecurityFilterChain localFixture(HttpSecurity http) throws Exception {
        // Basic over loopback only, no cookie session. This fixture is not a production auth choice.
        return http.cors(c -> c.configurationSource(localConsumerCors())).csrf(c -> c.disable()).sessionManagement(s -> s.sessionCreationPolicy(
                org.springframework.security.config.http.SessionCreationPolicy.STATELESS))
            .httpBasic(Customizer.withDefaults())
            .authorizeHttpRequests(a -> a.requestMatchers("/api/healthz").permitAll()
                .requestMatchers("/internal/v1/delivery/**").permitAll()   // S15P31E109-562: shared-key API, checked in DeliveryApi
                .requestMatchers("/internal/v1/**").hasRole("WORKER")
                .requestMatchers("/ops/v1/**").hasRole("OPS")
                .requestMatchers("/api/v1/research/**").hasRole("RESEARCH")
                .requestMatchers("/api/v1/**").hasRole("CUSTOMER").anyRequest().denyAll()).build();
    }
    private org.springframework.web.cors.CorsConfigurationSource localConsumerCors() {
        var config=new org.springframework.web.cors.CorsConfiguration();
        config.setAllowedOrigins(java.util.List.of("http://127.0.0.1:19008"));
        // PUT and X-Part-Sha256 are needed by the numbered-part upload (S15P31E109-280).
        config.setAllowedMethods(java.util.List.of("GET","POST","PUT","OPTIONS"));
        config.setAllowedHeaders(java.util.List.of("Authorization","Content-Type","Idempotency-Key","X-Part-Sha256"));
        config.setAllowCredentials(false); // Explicit fixture Authorization only; no cookies/ambient sessions.
        config.setMaxAge(600L);
        var source=new org.springframework.web.cors.UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/v1/**",config);
        source.registerCorsConfiguration("/**",new org.springframework.web.cors.CorsConfiguration());
        return source;
    }
}
