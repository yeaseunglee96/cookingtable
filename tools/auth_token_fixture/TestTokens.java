import com.sun.net.httpserver.HttpServer;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.io.IOException;
import java.math.BigInteger;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.Signature;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAPublicKeySpec;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Local-only RS256 test tokens for the login token contract draft v0.1
 * (tmp/coordination-20261028/auth-token-contract.md, not yet agreed by the team).
 *
 * JDK only, no dependencies: run with {@code java tools/auth_token_fixture/TestTokens.java <command>}.
 * The private key is generated on this PC and never committed; it is unrelated to any server key.
 */
public class TestTokens {
    static final String ISS = "https://k15e109.p.ssafy.io/api/auth";
    static final List<String> AUD = List.of("robotable-request", "robotable-app");
    static final long TTL_S = 3600;
    // Contract allows 60 s clock skew, so "expired" must be older than that.
    static final long EXPIRED_BY_S = 120;
    // Every local key id starts with this so it can never be mistaken for a server key.
    static final String KID_PREFIX = "local-test-";
    static final Path DEFAULT_DIR = Path.of("tools", "auth_token_fixture", ".local");
    static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();

    public static void main(String[] argv) throws Exception {
        if (argv.length == 0) { usage(); System.exit(2); }
        Map<String, String> a = options(argv);
        Path dir = Path.of(a.getOrDefault("dir", DEFAULT_DIR.toString()));
        switch (argv[0]) {
            case "keygen" -> keygen(dir, a.containsKey("force"));
            case "issue" -> System.out.println(issue(load(dir), claims(a), "RS256"));
            case "cases" -> System.out.println(cases(load(dir), a.getOrDefault("sub", UUID.randomUUID().toString()), a.getOrDefault("other-sub", UUID.randomUUID().toString())));
            case "serve-jwks" -> serve(dir, Integer.parseInt(a.getOrDefault("port", "18089")));
            case "selftest" -> System.exit(selftest());
            default -> { usage(); System.exit(2); }
        }
    }

    static void usage() {
        System.err.println("""
            usage: java tools/auth_token_fixture/TestTokens.java <command> [--dir DIR]
              keygen [--force]                          RSA-2048 key pair + jwks.json in DIR (default tools/auth_token_fixture/.local)
              issue --sub UUID [--roles CUSTOMER] [--aud a,b] [--iss URL] [--ttl 3600]
              cases [--sub UUID] [--other-sub UUID]     JSON of named accept/reject tokens with the expected HTTP status
              serve-jwks [--port 18089]                 GET http://127.0.0.1:PORT/api/auth/.well-known/jwks.json
              selftest                                  sign, verify and reject with throwaway keys; exit 0 on pass""");
    }

    static Map<String, String> options(String[] argv) {
        Map<String, String> out = new LinkedHashMap<>();
        for (int i = 1; i < argv.length; i++) {
            if (!argv[i].startsWith("--")) throw new IllegalArgumentException("unexpected argument " + argv[i]);
            String k = argv[i].substring(2);
            boolean flag = i + 1 >= argv.length || argv[i + 1].startsWith("--");
            out.put(k, flag ? "true" : argv[++i]);
        }
        return out;
    }

    record Keys(String kid, RSAPrivateCrtKey priv, RSAPublicKey pub) {}

    static Keys generate() throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
        g.initialize(2048);
        KeyPair kp = g.generateKeyPair();
        RSAPublicKey pub = (RSAPublicKey) kp.getPublic();
        return new Keys(KID_PREFIX + thumbprint(pub).substring(0, 16), (RSAPrivateCrtKey) kp.getPrivate(), pub);
    }

    static void keygen(Path dir, boolean force) throws Exception {
        Path key = dir.resolve("private-key.pk8.pem"), jwks = dir.resolve("jwks.json");
        if (Files.exists(key) && !force) throw new IllegalStateException(key + " exists; pass --force to replace the local test key");
        Files.createDirectories(dir);
        Keys k = generate();
        String pem = "-----BEGIN PRIVATE KEY-----\n" + Base64.getMimeEncoder(64, "\n".getBytes()).encodeToString(k.priv().getEncoded()) + "\n-----END PRIVATE KEY-----\n";
        Files.writeString(key, pem);
        Files.writeString(jwks, jwks(k) + "\n");
        System.out.println("wrote " + key + " and " + jwks + " (kid " + k.kid() + "); local test key, never use on a server");
    }

    static Keys load(Path dir) throws Exception {
        String pem = Files.readString(dir.resolve("private-key.pk8.pem")).replaceAll("-----[A-Z ]+-----|\\s", "");
        RSAPrivateCrtKey priv = (RSAPrivateCrtKey) KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(Base64.getDecoder().decode(pem)));
        RSAPublicKey pub = (RSAPublicKey) KeyFactory.getInstance("RSA").generatePublic(new RSAPublicKeySpec(priv.getModulus(), priv.getPublicExponent()));
        return new Keys(KID_PREFIX + thumbprint(pub).substring(0, 16), priv, pub);
    }

    static String unsigned(BigInteger v) {
        byte[] b = v.toByteArray();
        if (b.length > 1 && b[0] == 0) b = java.util.Arrays.copyOfRange(b, 1, b.length);
        return B64.encodeToString(b);
    }

    /** RFC 7638 JWK thumbprint (members e, kty, n in lexicographic order). */
    static String thumbprint(RSAPublicKey pub) throws Exception {
        String canonical = "{\"e\":\"" + unsigned(pub.getPublicExponent()) + "\",\"kty\":\"RSA\",\"n\":\"" + unsigned(pub.getModulus()) + "\"}";
        return B64.encodeToString(MessageDigest.getInstance("SHA-256").digest(canonical.getBytes(StandardCharsets.UTF_8)));
    }

    static String jwks(Keys k) {
        return "{\"keys\":[{\"kty\":\"RSA\",\"use\":\"sig\",\"alg\":\"RS256\",\"kid\":\"" + k.kid() + "\",\"n\":\""
            + unsigned(k.pub().getModulus()) + "\",\"e\":\"" + unsigned(k.pub().getPublicExponent()) + "\"}]}";
    }

    static Map<String, Object> claims(Map<String, String> a) {
        String sub = a.get("sub");
        if (sub == null) throw new IllegalArgumentException("--sub is required (owner_id UUID)");
        long now = Instant.now().getEpochSecond();
        long ttl = Long.parseLong(a.getOrDefault("ttl", String.valueOf(TTL_S)));
        Map<String, Object> c = new LinkedHashMap<>();
        c.put("iss", a.getOrDefault("iss", ISS));
        c.put("aud", a.containsKey("aud") ? List.of(a.get("aud").split(",")) : AUD);
        c.put("sub", sub);
        c.put("roles", a.containsKey("roles") ? List.of(a.get("roles").split(",")) : List.of("CUSTOMER"));
        c.put("iat", now);
        c.put("exp", now + ttl);
        c.put("jti", UUID.randomUUID().toString());
        return c;
    }

    static String json(Object v) {
        if (v instanceof String s) return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
        if (v instanceof Number || v instanceof Boolean) return v.toString();
        if (v instanceof List<?> l) { List<String> p = new ArrayList<>(); for (Object o : l) p.add(json(o)); return "[" + String.join(",", p) + "]"; }
        if (v instanceof Map<?, ?> m) { List<String> p = new ArrayList<>(); m.forEach((k, x) -> p.add(json(k.toString()) + ":" + json(x))); return "{" + String.join(",", p) + "}"; }
        throw new IllegalArgumentException("unsupported " + v);
    }

    static String issue(Keys k, Map<String, Object> claims, String alg) throws Exception {
        Map<String, Object> header = new LinkedHashMap<>();
        header.put("alg", alg); header.put("typ", "JWT");
        if (!alg.equals("none")) header.put("kid", k.kid());
        String input = B64.encodeToString(json(header).getBytes(StandardCharsets.UTF_8)) + "." + B64.encodeToString(json(claims).getBytes(StandardCharsets.UTF_8));
        return switch (alg) {
            case "RS256" -> { Signature s = Signature.getInstance("SHA256withRSA"); s.initSign(k.priv()); s.update(input.getBytes(StandardCharsets.US_ASCII)); yield input + "." + B64.encodeToString(s.sign()); }
            // Symmetric token keyed with the public modulus: the classic RS256->HS256 confusion attack.
            case "HS256" -> { Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(k.pub().getEncoded(), "HmacSHA256")); yield input + "." + B64.encodeToString(m.doFinal(input.getBytes(StandardCharsets.US_ASCII))); }
            case "none" -> input + ".";
            default -> throw new IllegalArgumentException(alg);
        };
    }

    static Map<String, Object> with(Map<String, Object> base, String key, Object value) {
        Map<String, Object> c = new LinkedHashMap<>(base); c.put(key, value); c.put("jti", UUID.randomUUID().toString()); return c;
    }

    /** Named tokens with the HTTP status the contract expects from request-service. */
    static String cases(Keys k, String sub, String otherSub) throws Exception {
        long now = Instant.now().getEpochSecond();
        Map<String, Object> ok = claims(Map.of("sub", sub));
        Keys stranger = generate();
        Keys sameKidStranger = new Keys(k.kid(), stranger.priv(), stranger.pub());
        Map<String, Object[]> c = new LinkedHashMap<>();
        c.put("valid_customer", new Object[]{issue(k, ok, "RS256"), 200, "contract claims, local key"});
        c.put("valid_other_owner", new Object[]{issue(k, claims(Map.of("sub", otherSub)), "RS256"), 200, "another owner; must not see the first owner's resources (404)"});
        c.put("expired", new Object[]{issue(k, with(with(ok, "iat", now - TTL_S - EXPIRED_BY_S), "exp", now - EXPIRED_BY_S), "RS256"), 401, "exp 120 s ago, beyond the 60 s skew"});
        c.put("wrong_issuer", new Object[]{issue(k, with(ok, "iss", "https://example.invalid/api/auth"), "RS256"), 401, "iss differs"});
        c.put("wrong_audience", new Object[]{issue(k, with(ok, "aud", List.of("robotable-app")), "RS256"), 401, "aud lacks robotable-request"});
        c.put("no_customer_role", new Object[]{issue(k, with(ok, "roles", List.of()), "RS256"), 403, "authenticated but roles lacks CUSTOMER"});
        c.put("worker_role_only", new Object[]{issue(k, with(ok, "roles", List.of("WORKER")), "RS256"), 403, "user tokens must not open worker/ops paths; WORKER alone is not CUSTOMER"});
        c.put("non_uuid_subject", new Object[]{issue(k, with(ok, "sub", "kakao:123456"), "RS256"), 401, "sub must be our owner_id UUID, never a provider id"});
        c.put("signed_by_other_key", new Object[]{issue(sameKidStranger, ok, "RS256"), 401, "same kid, different private key; signature check must fail"});
        c.put("unknown_kid", new Object[]{issue(stranger, ok, "RS256"), 401, "kid not in JWKS"});
        c.put("alg_none", new Object[]{issue(k, ok, "none"), 401, "unsigned token"});
        c.put("alg_hs256_confusion", new Object[]{issue(k, ok, "HS256"), 401, "HMAC keyed with the public key; only RS256 is allowed"});
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("contract", "auth-token-contract.md v0.1 draft (team agreement pending)");
        out.put("kid", k.kid());
        out.put("owner_id", sub);
        out.put("other_owner_id", otherSub);
        Map<String, Object> cs = new LinkedHashMap<>();
        c.forEach((name, v) -> { Map<String, Object> e = new LinkedHashMap<>(); e.put("token", v[0]); e.put("expect_status", v[1]); e.put("why", v[2]); cs.put(name, e); });
        out.put("cases", cs);
        return json(out);
    }

    static void serve(Path dir, int port) throws Exception {
        byte[] body = Files.readAllBytes(dir.resolve("jwks.json"));
        // Loopback only: this is a local test JWKS, not a deployable endpoint.
        HttpServer s = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), port), 0);
        s.createContext("/api/auth/.well-known/jwks.json", x -> {
            x.getResponseHeaders().add("Content-Type", "application/json");
            x.sendResponseHeaders(200, body.length);
            x.getResponseBody().write(body); x.close();
        });
        s.start();
        System.out.println("serving local test JWKS at http://127.0.0.1:" + port + "/api/auth/.well-known/jwks.json (Ctrl+C to stop)");
    }

    // ---- self test: a tiny independent verifier, used only to check this tool's own output ----

    static Map<String, String> flatClaims(String payload) {
        Map<String, String> m = new LinkedHashMap<>();
        Matcher x = Pattern.compile("\"(\\w+)\":(\"[^\"]*\"|\\[[^\\]]*\\]|-?\\d+)").matcher(payload);
        while (x.find()) m.put(x.group(1), x.group(2));
        return m;
    }

    /** Returns null when the token passes RS256 + iss + aud + exp(60 s skew) + roles CUSTOMER + UUID sub, else the reason. */
    static String verify(String token, RSAPublicKey pub, String kid) throws Exception {
        String[] p = token.split("\\.", -1);
        if (p.length != 3) return "shape";
        String header = new String(Base64.getUrlDecoder().decode(p[0]), StandardCharsets.UTF_8);
        if (!header.contains("\"alg\":\"RS256\"")) return "alg";
        if (!header.contains("\"kid\":\"" + kid + "\"")) return "kid";
        if (p[2].isEmpty()) return "signature";
        Signature s = Signature.getInstance("SHA256withRSA"); s.initVerify(pub);
        s.update((p[0] + "." + p[1]).getBytes(StandardCharsets.US_ASCII));
        if (!s.verify(Base64.getUrlDecoder().decode(p[2]))) return "signature";
        Map<String, String> c = flatClaims(new String(Base64.getUrlDecoder().decode(p[1]), StandardCharsets.UTF_8));
        if (!("\"" + ISS + "\"").equals(c.get("iss"))) return "iss";
        if (c.get("aud") == null || !c.get("aud").contains("\"robotable-request\"")) return "aud";
        if (Long.parseLong(c.get("exp")) + 60 < Instant.now().getEpochSecond()) return "exp";
        try { UUID.fromString(c.get("sub").replace("\"", "")); } catch (RuntimeException e) { return "sub"; }
        if (c.get("roles") == null || !c.get("roles").contains("\"CUSTOMER\"")) return "roles";
        return null;
    }

    static int selftest() throws Exception {
        Path tmp = Files.createTempDirectory("auth-token-fixture-selftest");
        keygen(tmp, false);
        Keys k = load(tmp);
        String jwks = Files.readString(tmp.resolve("jwks.json"));
        if (!jwks.contains("\"kid\":\"" + k.kid() + "\"") || !k.kid().startsWith(KID_PREFIX)) { System.err.println("FAIL jwks/kid"); return 1; }
        // Public key rebuilt from the JWKS text, not from the in-memory key.
        Matcher n = Pattern.compile("\"n\":\"([^\"]+)\"").matcher(jwks), e = Pattern.compile("\"e\":\"([^\"]+)\"").matcher(jwks);
        if (!n.find() || !e.find()) { System.err.println("FAIL jwks fields"); return 1; }
        RSAPublicKey pub = (RSAPublicKey) KeyFactory.getInstance("RSA").generatePublic(new RSAPublicKeySpec(
            new BigInteger(1, Base64.getUrlDecoder().decode(n.group(1))), new BigInteger(1, Base64.getUrlDecoder().decode(e.group(1)))));
        String all = cases(k, UUID.randomUUID().toString(), UUID.randomUUID().toString());
        Matcher m = Pattern.compile("\"(\\w+)\":\\{\"token\":\"([^\"]*)\",\"expect_status\":(\\d+)").matcher(all);
        int failed = 0, count = 0;
        while (m.find()) {
            count++;
            String reason = verify(m.group(2), pub, k.kid());
            boolean accept = m.group(3).equals("200");
            boolean pass = accept == (reason == null);
            System.out.printf("%-22s expect %s  verifier %-9s %s%n", m.group(1), m.group(3), reason == null ? "accept" : reason, pass ? "ok" : "FAIL");
            if (!pass) failed++;
        }
        for (Path f : List.of(tmp.resolve("private-key.pk8.pem"), tmp.resolve("jwks.json"))) Files.deleteIfExists(f);
        Files.deleteIfExists(tmp);
        System.out.println(count + " cases, " + failed + " failed");
        return failed == 0 && count == 12 ? 0 : 1;
    }
}
