package com.robotable.auth;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Access tokens exactly as in the token contract draft v0.1 (장효준 2026-10-28) and tools/auth_token_fixture:
 * RS256 with kid, iss, aud = [robotable-request, robotable-app], sub = owner_id UUID, roles = [CUSTOMER],
 * iat/exp one hour apart and a fresh jti. No name or e-mail is ever put in a token.
 * Owners listed in auth.admin-owners (the team's shared admin login, S15P31E109-284) also get ADMIN; CUSTOMER stays so
 * the app keeps working for them. request-service reads only CUSTOMER from user tokens, so ADMIN grants nothing there.
 */
@Component
public class TokenIssuer {
    private static final Logger log = LoggerFactory.getLogger(TokenIssuer.class);
    static final List<String> AUDIENCE = List.of("robotable-request", "robotable-app");
    static final List<String> ROLES = List.of("CUSTOMER");
    static final List<String> ADMIN_ROLES = List.of("CUSTOMER", "ADMIN");
    private final SigningKeys keys;
    private final String issuer;
    private final Duration ttl;
    private final Clock clock;
    private final Set<UUID> admins;

    public TokenIssuer(SigningKeys keys, @Value("${auth.issuer}") String issuer,
                       @Value("${auth.access-token-ttl:PT1H}") Duration ttl, Clock clock,
                       @Value("${auth.admin-owners:}") String adminOwners) {
        this.keys = keys;
        this.issuer = issuer;
        this.ttl = ttl;
        this.clock = clock;
        // a typo must stop the service instead of silently leaving the admin without rights
        this.admins = Arrays.stream(adminOwners.split(",")).map(String::strip).filter(v -> !v.isEmpty())
            .map(UUID::fromString).collect(Collectors.toUnmodifiableSet());
        if (!admins.isEmpty()) log.info("{} admin owner(s) configured", admins.size());   // count only, never the ids
    }

    public record AccessToken(String value, long expiresInSeconds) {}

    public AccessToken issue(UUID ownerId) {
        Instant now = clock.instant().truncatedTo(java.time.temporal.ChronoUnit.SECONDS);
        JWTClaimsSet claims = new JWTClaimsSet.Builder()
            .issuer(issuer).audience(AUDIENCE).subject(ownerId.toString()).claim("roles", admins.contains(ownerId) ? ADMIN_ROLES : ROLES)
            .issueTime(Date.from(now)).expirationTime(Date.from(now.plus(ttl))).jwtID(UUID.randomUUID().toString())
            .build();
        JWSHeader header = new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(keys.current().getKeyID()).type(JOSEObjectType.JWT).build();
        try {
            SignedJWT jwt = new SignedJWT(header, claims);
            jwt.sign(new RSASSASigner(keys.current()));
            return new AccessToken(jwt.serialize(), ttl.toSeconds());
        } catch (com.nimbusds.jose.JOSEException e) {
            throw new IllegalStateException("could not sign access token", e);
        }
    }
}
