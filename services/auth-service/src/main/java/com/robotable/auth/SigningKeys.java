package com.robotable.auth;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAPublicKeySpec;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;

import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.KeyUse;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.JWSAlgorithm;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * The RS256 signing key and the public keys published in the JWKS.
 *
 * The private key is a PKCS#8 PEM file on the server (AUTH_SIGNING_KEY_FILE, readable by the service user only); it is
 * never in Git, config or logs. During a key change the previous key's file goes in AUTH_PREVIOUS_KEY_FILE so tokens
 * signed before the change still verify until they expire (contract: keep both for at least one access-token lifetime).
 * Only public parts ever leave this class.
 */
@Component
public class SigningKeys {
    private static final int MIN_BITS = 2048;
    private final RSAKey current;
    private final List<RSAKey> published;

    public SigningKeys(@Value("${auth.signing-key-file}") Path currentFile,
                       @Value("${auth.previous-key-file:}") String previousFile) throws Exception {
        this.current = load(currentFile);
        List<RSAKey> keys = new ArrayList<>(List.of(current.toPublicJWK()));
        if (!previousFile.isBlank()) {
            RSAKey previous = load(Path.of(previousFile)).toPublicJWK();
            if (previous.getKeyID().equals(current.getKeyID())) throw new IllegalStateException("previous key is the current key");
            keys.add(previous);
        }
        this.published = List.copyOf(keys);
    }

    /** The private signing key with its kid. Used only by {@link TokenIssuer}. */
    RSAKey current() { return current; }

    /** JWKS JSON with public keys only (no private members, checked by the tests). */
    public Map<String, Object> jwks() { return new JWKSet(new ArrayList<>(published)).toJSONObject(true); }

    static RSAKey load(Path pemFile) throws Exception {
        String pem = Files.readString(pemFile);
        if (!pem.contains("-----BEGIN PRIVATE KEY-----")) throw new IllegalArgumentException("signing key must be a PKCS#8 PEM (BEGIN PRIVATE KEY)");
        byte[] der = Base64.getMimeDecoder().decode(pem.replaceAll("-----(BEGIN|END) PRIVATE KEY-----", ""));
        KeyFactory rsa = KeyFactory.getInstance("RSA");
        RSAPrivateCrtKey priv = (RSAPrivateCrtKey) rsa.generatePrivate(new PKCS8EncodedKeySpec(der));
        if (priv.getModulus().bitLength() < MIN_BITS) throw new IllegalArgumentException("signing key must be at least " + MIN_BITS + " bits");
        RSAPublicKey pub = (RSAPublicKey) rsa.generatePublic(new RSAPublicKeySpec(priv.getModulus(), priv.getPublicExponent()));
        RSAKey unnamed = new RSAKey.Builder(pub).privateKey(priv).build();
        // kid = RFC 7638 thumbprint, so the same key always gets the same id and a new key a different one
        return new RSAKey.Builder(pub).privateKey(priv).keyUse(KeyUse.SIGNATURE).algorithm(JWSAlgorithm.RS256)
            .keyID(unnamed.computeThumbprint().toString().substring(0, 16)).build();
    }
}
