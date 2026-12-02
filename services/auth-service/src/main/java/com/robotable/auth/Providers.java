package com.robotable.auth;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

/**
 * Kakao, Naver and Google endpoints and app keys. A provider is on only when its client id is set (KAKAO_CLIENT_ID,
 * NAVER_CLIENT_ID, GOOGLE_CLIENT_ID in the server's environment file); otherwise its login URLs answer 404.
 * The subject field is the provider's stable account id: Kakao's member number, Google's OpenID "sub", Naver's
 * "id" inside its "response" object (written as the JSON pointer /response/id).
 * token-state: Naver's token endpoint also wants the state that came back with the code (S15P31E109-691).
 */
@Component
public class Providers {
    public record Provider(String name, String clientId, String clientSecret, String authorizeUri, String tokenUri,
                           String userinfoUri, String scope, boolean pkce, String subjectField, boolean tokenState) {}

    private final Map<String, Provider> enabled = new LinkedHashMap<>();
    private final String publicBaseUrl;

    public Providers(Environment env) {
        this.publicBaseUrl = env.getRequiredProperty("auth.public-base-url").replaceAll("/+$", "");
        for (String name : Sessions.PROVIDERS) {
            String p = "auth.provider." + name + ".";
            String id = env.getProperty(p + "client-id", "");
            if (id.isBlank()) continue;
            enabled.put(name, new Provider(name, id, env.getProperty(p + "client-secret", ""),
                env.getRequiredProperty(p + "authorize-uri"), env.getRequiredProperty(p + "token-uri"),
                env.getRequiredProperty(p + "userinfo-uri"), env.getProperty(p + "scope", ""),
                env.getProperty(p + "pkce", Boolean.class, true), env.getRequiredProperty(p + "subject-field"),
                env.getProperty(p + "token-state", Boolean.class, false)));
        }
    }

    public Optional<Provider> get(String name) { return Optional.ofNullable(enabled.get(name)); }

    /** Must match a Redirect URI registered in the provider's developer console exactly. */
    public String callbackUri(String name) { return publicBaseUrl + "/api/auth/oauth2/callback/" + name; }
}
