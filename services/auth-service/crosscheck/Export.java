import com.robotable.auth.*;
import java.nio.file.*; import java.time.*; import java.util.*;
/** Uses the real auth-service signing code: SigningKeys + TokenIssuer. Writes jwks.json and two owners' tokens. */
public class Export {
    public static void main(String[] a) throws Exception {
        Path dir = Path.of(a[0]);
        var keys = new SigningKeys(dir.resolve("signing.pem"), "");
        var issuer = new TokenIssuer(keys, "https://k15e109.p.ssafy.io/api/auth", Duration.ofHours(1), Clock.systemUTC(), "");
        Files.writeString(dir.resolve("jwks.json"), new com.nimbusds.jose.jwk.JWKSet(com.nimbusds.jose.jwk.JWKSet.parse(keys.jwks()).getKeys()).toString());
        Files.writeString(dir.resolve("token_a.txt"), issuer.issue(UUID.randomUUID()).value());
        Files.writeString(dir.resolve("token_b.txt"), issuer.issue(UUID.randomUUID()).value());
        System.out.println("exported");
    }
}
