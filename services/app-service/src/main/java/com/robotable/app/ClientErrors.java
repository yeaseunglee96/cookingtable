package com.robotable.app;

import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/**
 * 오류 보고 (S15P31E109-328): the app sends a short description of a crash or failed step so the team can see what breaks on
 * real phones. No login needed (most people try the app before logging in), nothing is stored in the database, and no
 * video, personal data or token is accepted: only where it happened, a short message, the app version and the platform.
 * At most 60 reports a minute are logged so a broken client cannot flood the log.
 * S15P31E109-537: each report is now also kept as a row of app_service.error_report (see {@link ErrorReports}) so the admin dashboard
 * can list them. Still no login and no personal data: the new optional fields say which feature failed (short, card, post, read,
 * publish), the app's own record id (to find the video) and the HTTP code the app got back.
 */
@RestController
@RequestMapping("/api/app/v1")
class ClientErrors {
    private static final Logger log = LoggerFactory.getLogger(ClientErrors.class);
    static final int PER_MINUTE = 60;
    private final AtomicLong minute = new AtomicLong();
    private final AtomicInteger count = new AtomicInteger();
    private final ErrorReports reports;

    ClientErrors(ErrorReports reports) { this.reports = reports; }

    record ErrorIn(@NotBlank @Size(max = 40) String where, @NotBlank @Size(max = 300) String message,
                   @Size(max = 20) String app_version, @Size(max = 10) String platform,
                   @Size(max = 20) String feature, @Size(max = 80) String record_id, Integer status) {}

    @PostMapping("/client-errors")
    @ResponseStatus(HttpStatus.ACCEPTED)
    Map<String, Object> report(@Valid @RequestBody ErrorIn in) {
        long now = System.currentTimeMillis() / 60000;
        if (minute.getAndSet(now) != now) count.set(0);
        if (count.incrementAndGet() > PER_MINUTE) throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS);
        // one line, control characters removed so a report cannot fake extra log lines
        log.warn("client error where={} platform={} version={} message={}", clean(in.where()), clean(in.platform()), clean(in.app_version()), clean(in.message()));
        reports.fromApp(clean(in.where()), clean(in.message()), in.feature(), in.record_id(), in.status(), in.app_version(), in.platform());
        return Map.of("logged", true);
    }

    static String clean(String s) { return s == null ? "" : s.replaceAll("\\p{Cntrl}", " "); }
}
