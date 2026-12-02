package com.robotable.service;

import java.time.Duration;
import java.util.Collection;
import java.util.List;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtIssuerValidator;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.web.SecurityFilterChain;

/**
 * Deployment customer authentication: RS256 access tokens from the login service, checked against its JWKS.
 * Follows the login token contract draft v0.1 (team agreement pending). The token's sub becomes owner_id via
 * Principal#getName, so controllers are unchanged. Worker, ops and research paths stay closed here because
 * user login tokens must never open them; their own authentication is out of this profile's scope.
 */
@Configuration
@Profile("prod-jwt")
public class ProdJwtSecurity {
    static final String LOCAL_TEST_KID_PREFIX = "local-test-";

    @Bean
    org.springframework.boot.web.servlet.FilterRegistrationBean<InternalWorkerKeyFilter> workerKeyOnlyInSecurityChain(InternalWorkerKeyFilter filter) {
        var registration=new org.springframework.boot.web.servlet.FilterRegistrationBean<>(filter);
        registration.setEnabled(false);return registration;
    }

    @Bean
    SecurityFilterChain prodJwt(HttpSecurity http, JwtDecoder decoder,InternalWorkerKeyFilter workerKey) throws Exception {
        return http.csrf(c -> c.disable())
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .oauth2ResourceServer(o -> o.jwt(j -> j.decoder(decoder).jwtAuthenticationConverter(customerOnly())))
            .authorizeHttpRequests(a -> a.requestMatchers("/api/healthz").permitAll()
                // S15P31E109-562: the app service's video delivery API. No login token opens it: DeliveryApi itself demands the shared
                // key (X-Internal-Key) and answers 404 when no key is configured. Nginx does not forward /internal/ either.
                .requestMatchers("/internal/v1/delivery/**").permitAll()
                .requestMatchers("/internal/v1/requests/**", "/internal/v1/attempts/**").hasRole("WORKER")
                .requestMatchers("/internal/v1/**", "/ops/v1/**", "/api/v1/research/**").denyAll()
                .requestMatchers("/api/v1/**").hasRole("CUSTOMER")
                .anyRequest().denyAll())
            .addFilterBefore(workerKey,org.springframework.security.oauth2.server.resource.web.authentication.BearerTokenAuthenticationFilter.class)
            .build();
    }

    @Bean
    JwtDecoder prodJwtDecoder(@Value("${service.auth.jwks-uri:}") String jwksUri,
                              @Value("${service.auth.issuer:https://k15e109.p.ssafy.io/api/auth}") String issuer,
                              @Value("${service.auth.audience:robotable-request}") String audience,
                              @Value("${service.auth.allow-local-test-keys:false}") boolean allowLocalTestKeys) {
        if (jwksUri.isBlank()) throw new IllegalStateException("service.auth.jwks-uri is required for the prod-jwt profile");
        // Fixing RS256 rejects alg=none and HS256 tokens before any claim is read.
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSetUri(jwksUri).jwsAlgorithm(SignatureAlgorithm.RS256).build();
        decoder.setJwtValidator(validator(issuer, audience, allowLocalTestKeys));
        return decoder;
    }

    static OAuth2TokenValidator<Jwt> validator(String issuer, String audience, boolean allowLocalTestKeys) {
        return new DelegatingOAuth2TokenValidator<>(List.of(
            new JwtTimestampValidator(Duration.ofSeconds(60)),  // contract: 60 s clock skew
            new JwtIssuerValidator(issuer),
            require(jwt -> jwt.getAudience() != null && jwt.getAudience().contains(audience), "aud does not include " + audience),
            // owner_id is our UUID; a raw Kakao/Google id in sub means the login service broke the contract.
            require(jwt -> isUuid(jwt.getSubject()), "sub is not an owner_id UUID"),
            // Keys from tools/auth_token_fixture always carry this prefix; refuse them unless a local run opts in.
            require(jwt -> allowLocalTestKeys || !String.valueOf(jwt.getHeaders().get("kid")).startsWith(LOCAL_TEST_KID_PREFIX),
                "local test key")));
    }

    static OAuth2TokenValidator<Jwt> require(java.util.function.Predicate<Jwt> test, String reason) {
        return jwt -> test.test(jwt) ? OAuth2TokenValidatorResult.success()
            : OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token", reason, null));
    }

    static boolean isUuid(String value) {
        if (value == null) return false;
        try { return UUID.fromString(value).toString().equalsIgnoreCase(value); } catch (IllegalArgumentException e) { return false; }
    }

    /** Only CUSTOMER is taken from user tokens; WORKER/OPS/RESEARCH in a user token grant nothing. */
    static JwtAuthenticationConverter customerOnly() {
        JwtAuthenticationConverter converter = new JwtAuthenticationConverter();
        converter.setPrincipalClaimName("sub");
        converter.setJwtGrantedAuthoritiesConverter(jwt -> {
            Collection<GrantedAuthority> out = new java.util.ArrayList<>();
            List<String> roles = jwt.getClaimAsStringList("roles");
            if (roles != null && roles.contains("CUSTOMER")) out.add(new SimpleGrantedAuthority("ROLE_CUSTOMER"));
            return out;
        });
        return converter;
    }
}
