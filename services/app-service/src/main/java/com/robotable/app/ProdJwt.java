package com.robotable.app;

import java.time.Duration;
import java.util.List;
import java.util.UUID;
import java.util.function.Predicate;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.JwtIssuerValidator;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.web.server.ResponseStatusException;

/**
 * Login tokens for app.auth.mode=prod-jwt (S15P31E109-286), the same rules as request-service ProdJwtSecurity (S15P31E109-283)
 * under token contract v0.1: RS256 only, keys from the login service's JWKS (picked by kid; an unknown kid fetches the JWKS
 * again, so key rotation works), iss, aud contains robotable-app, 60 s clock skew, sub is the owner_id UUID, roles has CUSTOMER.
 * Bad or missing token -> 401; a valid token without CUSTOMER -> 403.
 */
class ProdJwt {
    static final String LOCAL_TEST_KID_PREFIX = "local-test-";
    private static final Logger log = LoggerFactory.getLogger(ProdJwt.class);
    private final JwtDecoder decoder;

    ProdJwt(String jwksUri, String issuer, String audience, boolean allowLocalTestKeys) {
        if (jwksUri == null || jwksUri.isBlank()) throw new IllegalStateException("app.auth.jwks-uri is required for app.auth.mode=prod-jwt");
        // fixing RS256 rejects alg=none and HS256 tokens before any claim is read
        NimbusJwtDecoder d = NimbusJwtDecoder.withJwkSetUri(jwksUri).jwsAlgorithm(SignatureAlgorithm.RS256).build();
        d.setJwtValidator(new DelegatingOAuth2TokenValidator<>(List.of(
            new JwtTimestampValidator(Duration.ofSeconds(60)),
            new JwtIssuerValidator(issuer),
            require(j -> j.getAudience() != null && j.getAudience().contains(audience), "aud does not include " + audience),
            // owner_id is our UUID; a raw Kakao/Google id in sub means the login service broke the contract
            require(j -> isUuid(j.getSubject()), "sub is not an owner_id UUID"),
            require(j -> allowLocalTestKeys || !String.valueOf(j.getHeaders().get("kid")).startsWith(LOCAL_TEST_KID_PREFIX), "local test key"))));
        decoder = d;
    }

    /** the owner_id of the caller, from an Authorization header value */
    String owner(String authorization) { return withRole(authorization, "CUSTOMER"); }

    /** the owner_id of an operator: the token's roles must have ADMIN (S15P31E109-484) */
    String admin(String authorization) { return withRole(authorization, "ADMIN"); }

    /**
     * S15P31E109-542: the owner_id that may be deleted. Only the login service signs a token whose roles has DELETION, with
     * sub = the owner being deleted, for its deletion worker; the same JWKS check as every other token, no new secret.
     */
    String deletion(String authorization) { return withRole(authorization, "DELETION"); }

    private String withRole(String authorization, String role) {
        if (authorization == null || !authorization.regionMatches(true, 0, "Bearer ", 0, 7)) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        Jwt jwt;
        try { jwt = decoder.decode(authorization.substring(7).trim()); }
        // say why in the server log (never the token itself) so a rejected real login can be diagnosed
        catch (JwtException e) { log.warn("token rejected: {}: {}", e.getClass().getSimpleName(), e.getMessage()); throw new ResponseStatusException(HttpStatus.UNAUTHORIZED); }
        List<String> roles = jwt.getClaimAsStringList("roles");
        if (roles == null || !roles.contains(role)) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        return jwt.getSubject().toLowerCase();
    }

    static OAuth2TokenValidator<Jwt> require(Predicate<Jwt> test, String reason) {
        return j -> test.test(j) ? OAuth2TokenValidatorResult.success() : OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token", reason, null));
    }

    static boolean isUuid(String v) {
        if (v == null) return false;
        try { return UUID.fromString(v).toString().equalsIgnoreCase(v); } catch (IllegalArgumentException e) { return false; }
    }
}
