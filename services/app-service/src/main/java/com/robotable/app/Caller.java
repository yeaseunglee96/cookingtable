package com.robotable.app;

import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;
import java.util.List;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.MethodParameter;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.support.WebDataBinderFactory;
import org.springframework.web.context.request.NativeWebRequest;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.method.support.ModelAndViewContainer;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * The one place that decides who is calling (S15P31E109-279). Endpoints take an {@code @Owner String owner}
 * and never read headers themselves.
 * Modes (app.auth.mode): "none" (default) refuses everyone with 401; "dev-header" trusts X-Owner-Id and is
 * for local tests only — never on an internet-facing server; "prod-jwt" takes the owner_id from the login
 * token (Authorization: Bearer, see {@link ProdJwt}) and ignores X-Owner-Id (S15P31E109-286).
 */
@Configuration
class Caller implements WebMvcConfigurer, HandlerMethodArgumentResolver {
    @Target(ElementType.PARAMETER)
    @Retention(RetentionPolicy.RUNTIME)
    @interface Owner {}

    static final String DEV_HEADER = "X-Owner-Id";

    @Value("${app.auth.mode:none}")
    String mode;
    @Value("${app.auth.jwks-uri:}") String jwksUri;
    @Value("${app.auth.issuer:https://k15e109.p.ssafy.io/api/auth}") String issuer;
    @Value("${app.auth.audience:robotable-app}") String audience;
    @Value("${app.auth.allow-local-test-keys:false}") boolean allowLocalTestKeys;
    private ProdJwt jwt;

    // fail at start-up, not on the first request, when prod-jwt has no JWKS address
    @jakarta.annotation.PostConstruct
    void init() {
        if ("prod-jwt".equals(mode)) jwt = new ProdJwt(jwksUri, issuer, audience, allowLocalTestKeys);
    }

    static String resolve(String mode, String header) {
        if ("dev-header".equals(mode) && header != null && header.matches("[A-Za-z0-9_.@-]{1,128}")) return header;
        throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
    }

    /**
     * An operator (S15P31E109-484, reward review and payouts). prod-jwt: the login token's roles has ADMIN (the team's shared
     * admin login, auth-service S15P31E109-284). dev-header: the X-Owner-Id is listed in app.dev-admin-owners (local tests only).
     * Anyone else gets 403. The value is "admin:&lt;owner_id&gt;", which the reward ledger keeps as who did it.
     */
    @Target(ElementType.PARAMETER)
    @Retention(RetentionPolicy.RUNTIME)
    @interface Admin {}

    @Value("${app.dev-admin-owners:}") String devAdmins;

    /**
     * S15P31E109-542: the login service's deletion worker. The value is the owner_id the call may block or purge.
     * prod-jwt: a token whose roles has DELETION, value = its sub. dev-header (local tests only): the X-Owner-Id is listed in
     * app.dev-deletion-callers and X-Deletion-Owner names the owner. Anyone else gets 403.
     */
    @Target(ElementType.PARAMETER)
    @Retention(RetentionPolicy.RUNTIME)
    @interface Deletion {}

    @Value("${app.dev-deletion-callers:}") String devDeletionCallers;
    static final String DEV_DELETION_OWNER = "X-Deletion-Owner";

    static String resolveDeletion(String mode, String header, String callers, String owner) {
        String caller = resolve(mode, header);
        for (String a : (callers == null ? "" : callers).split(","))
            if (!a.isBlank() && a.strip().equals(caller) && owner != null && owner.matches("[A-Za-z0-9_.@-]{1,128}")) return owner;
        throw new ResponseStatusException(HttpStatus.FORBIDDEN);
    }

    // S15P31E109-542: once the deletion worker has blocked someone (owner_tombstone), every user API refuses their
    // remaining access token with 410, so nothing new is written while (or after) their data is purged
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    org.springframework.jdbc.core.JdbcTemplate db;

    String notBlocked(String owner) {
        if (db != null && Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM app_service.owner_tombstone WHERE owner_id = ?)", Boolean.class, owner)))
            throw new ResponseStatusException(HttpStatus.GONE, "account_deleted");
        return owner;
    }

    static String resolveAdmin(String mode, String header, String devAdmins) {
        String owner = resolve(mode, header);
        for (String a : (devAdmins == null ? "" : devAdmins).split(",")) if (!a.isBlank() && a.strip().equals(owner)) return "admin:" + owner;
        throw new ResponseStatusException(HttpStatus.FORBIDDEN);
    }

    @Override
    public boolean supportsParameter(MethodParameter p) {
        return (p.hasParameterAnnotation(Owner.class) || p.hasParameterAnnotation(Admin.class) || p.hasParameterAnnotation(Deletion.class))
            && p.getParameterType() == String.class;
    }

    @Override
    public Object resolveArgument(MethodParameter p, ModelAndViewContainer m, NativeWebRequest req, WebDataBinderFactory f) {
        if (p.hasParameterAnnotation(Admin.class)) {
            if (jwt != null) return "admin:" + jwt.admin(req.getHeader("Authorization"));
            return resolveAdmin(mode, req.getHeader(DEV_HEADER), devAdmins);
        }
        if (p.hasParameterAnnotation(Deletion.class)) {
            if (jwt != null) return jwt.deletion(req.getHeader("Authorization"));
            return resolveDeletion(mode, req.getHeader(DEV_HEADER), devDeletionCallers, req.getHeader(DEV_DELETION_OWNER));
        }
        if (jwt != null) return notBlocked(jwt.owner(req.getHeader("Authorization")));
        return notBlocked(resolve(mode, req.getHeader(DEV_HEADER)));
    }

    @Override
    public void addArgumentResolvers(List<HandlerMethodArgumentResolver> resolvers) {
        resolvers.add(this);
    }
}
