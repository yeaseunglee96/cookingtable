package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.UUID;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.PlainJWT;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.*;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/**
 * The login token rules of contract v0.1, with the same accept/refuse cases as tools/auth_token_fixture (S15P31E109-283),
 * signed by keys made here and served from a loopback JWKS. No real login service or server key is involved.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ProdJwtTest {
    static final String ISS = "https://k15e109.p.ssafy.io/api/auth";
    HttpServer jwks;
    volatile JWKSet published;
    RSAKey key, other, rotated, localTest;
    String jwksUri;
    ProdJwt check;

    @BeforeAll void start() throws Exception {
        key = new RSAKeyGenerator(2048).keyID("k1").generate();
        other = new RSAKeyGenerator(2048).keyID("k1").generate();          // same kid, different private key
        rotated = new RSAKeyGenerator(2048).keyID("k2").generate();
        localTest = new RSAKeyGenerator(2048).keyID(ProdJwt.LOCAL_TEST_KID_PREFIX + "abc").generate();
        published = new JWKSet(List.of(key.toPublicJWK(), localTest.toPublicJWK()));
        jwks = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        jwks.createContext("/api/auth/.well-known/jwks.json", x -> {
            byte[] b = published.toString().getBytes(StandardCharsets.UTF_8);
            x.getResponseHeaders().add("Content-Type", "application/json");
            x.sendResponseHeaders(200, b.length);
            x.getResponseBody().write(b);
            x.close();
        });
        jwks.start();
        jwksUri = "http://127.0.0.1:" + jwks.getAddress().getPort() + "/api/auth/.well-known/jwks.json";
        check = new ProdJwt(jwksUri, ISS, "robotable-app", false);
    }
    @AfterAll void stop() { jwks.stop(0); }

    static JWTClaimsSet.Builder claims(String sub) {
        Instant now = Instant.now();
        return new JWTClaimsSet.Builder().issuer(ISS).audience(List.of("robotable-request", "robotable-app")).subject(sub)
            .claim("roles", List.of("CUSTOMER")).issueTime(Date.from(now)).expirationTime(Date.from(now.plusSeconds(3600))).jwtID(UUID.randomUUID().toString());
    }
    static String sign(RSAKey k, JWTClaimsSet c) throws Exception {
        SignedJWT j = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(k.getKeyID()).type(JOSEObjectType.JWT).build(), c);
        j.sign(new RSASSASigner(k));
        return "Bearer " + j.serialize();
    }
    HttpStatus refused(String authorization) {
        return HttpStatus.valueOf(assertThrows(ResponseStatusException.class, () -> check.owner(authorization)).getStatusCode().value());
    }

    @Test void validTokenGivesTheOwnerUuid() throws Exception {
        String sub = UUID.randomUUID().toString();
        assertEquals(sub, check.owner(sign(key, claims(sub).build())));
    }

    @Test void refusesEveryBrokenTokenWith401() throws Exception {
        String sub = UUID.randomUUID().toString();
        Instant past = Instant.now().minusSeconds(120);
        assertEquals(HttpStatus.UNAUTHORIZED, refused(null));
        assertEquals(HttpStatus.UNAUTHORIZED, refused("Basic abc"));
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(key, claims(sub).expirationTime(Date.from(past)).build())));          // expired beyond 60 s skew
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(key, claims(sub).issuer("https://evil.example/api/auth").build())));
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(key, claims(sub).audience("robotable-request").build())));             // not for this service
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(key, claims("kakao:12345").build())));                                 // raw provider id
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(other, claims(sub).build())));                                         // same kid, other key
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(new RSAKeyGenerator(2048).keyID("nobody").generate(), claims(sub).build()))); // unknown kid
        assertEquals(HttpStatus.UNAUTHORIZED, refused("Bearer " + new PlainJWT(claims(sub).build()).serialize()));                // alg none
        SignedJWT hs = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.HS256).keyID("k1").build(), claims(sub).build());
        hs.sign(new MACSigner(key.toPublicJWK().toRSAPublicKey().getEncoded()));                                                  // public key as HMAC secret
        assertEquals(HttpStatus.UNAUTHORIZED, refused("Bearer " + hs.serialize()));
        assertEquals(HttpStatus.UNAUTHORIZED, refused(sign(localTest, claims(sub).build())));                                     // fixture key on a real server
    }

    @Test void validTokenWithoutCustomerRoleIs403() throws Exception {
        String sub = UUID.randomUUID().toString();
        assertEquals(HttpStatus.FORBIDDEN, refused(sign(key, claims(sub).claim("roles", List.of()).build())));
        assertEquals(HttpStatus.FORBIDDEN, refused(sign(key, claims(sub).claim("roles", List.of("WORKER")).build())));
    }

    // S15P31E109-484: reward operators are the team's shared admin login (roles has ADMIN); an ordinary customer is 403
    @Test void onlyTheAdminRoleIsAnOperator() throws Exception {
        String sub = UUID.randomUUID().toString();
        assertEquals(sub, check.admin(sign(key, claims(sub).claim("roles", List.of("CUSTOMER", "ADMIN")).build())));
        assertEquals(HttpStatus.FORBIDDEN, HttpStatus.valueOf(assertThrows(ResponseStatusException.class,
            () -> check.admin(sign(key, claims(sub).build()))).getStatusCode().value()));
        assertEquals(HttpStatus.UNAUTHORIZED, HttpStatus.valueOf(assertThrows(ResponseStatusException.class,
            () -> check.admin("Bearer not-a-token")).getStatusCode().value()));
    }

    @Test void localTestKeysPassOnlyWhenALocalRunAllowsThem() throws Exception {
        String sub = UUID.randomUUID().toString();
        assertEquals(sub, new ProdJwt(jwksUri, ISS, "robotable-app", true).owner(sign(localTest, claims(sub).build())));
    }

    @Test void aNewKeyInTheJwksIsPickedUpByKid() throws Exception {
        String sub = UUID.randomUUID().toString();
        ProdJwt fresh = new ProdJwt(jwksUri, ISS, "robotable-app", false);
        assertEquals(sub, fresh.owner(sign(key, claims(sub).build())));                       // JWKS fetched and cached with k1 only
        published = new JWKSet(List.of(key.toPublicJWK(), rotated.toPublicJWK(), localTest.toPublicJWK()));
        assertEquals(sub, fresh.owner(sign(rotated, claims(sub).build())));                   // unknown kid k2 -> JWKS fetched again
    }

    @Test void startUpFailsWithoutAJwksAddress() {
        assertThrows(IllegalStateException.class, () -> new ProdJwt("", ISS, "robotable-app", false));
    }
}
