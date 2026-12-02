package com.robotable.app;

import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.stream.Stream;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

/**
 * publish_media grows with every short made on a phone (S15P31E109-397). Photos stay: blog posts show them from here.
 * Videos are only needed until YouTube or Instagram has fetched them (seconds to minutes), so a video older than 7 days
 * is removed every night.
 */
@Configuration
@EnableScheduling
class PublishMediaCleanup {
    private static final Logger log = LoggerFactory.getLogger(PublishMediaCleanup.class);
    private final JdbcTemplate db;

    PublishMediaCleanup(JdbcTemplate db) { this.db = db; }

    @Scheduled(cron = "0 30 4 * * *", zone = "Asia/Seoul")
    void nightly() { sweep(7); }

    int sweep(int days) {
        int n = db.update("DELETE FROM app_service.publish_media WHERE content_type LIKE 'video/%' AND created_at < now() - make_interval(days => ?)", days);
        if (n > 0) log.info("publish media cleanup: {} old videos removed", n);
        return n;
    }

    /**
     * S15P31E109-558: the photos and videos that one publish request kept for the blog or Instagram to fetch, removed when that
     * request failed. Nobody will fetch them any more, and they are public by their random address: a failed post used to leave the
     * person's photos on our domain for good (photos are not swept). Only the given ids of the given person go, never older media.
     * Best effort: a failure here is logged and must not replace the error the person is about to see.
     */
    static int drop(JdbcTemplate db, UUID user, List<String> ids) {
        if (ids.isEmpty()) return 0;
        try {
            return db.update("DELETE FROM app_service.publish_media WHERE user_id = ? AND id IN (" + String.join(",", Collections.nCopies(ids.size(), "?")) + ")",
                Stream.concat(Stream.of((Object) user), ids.stream()).toArray());
        } catch (RuntimeException e) {
            log.warn("kept media of a failed post not removed: {}", e.getClass().getSimpleName());
            return 0;
        }
    }
}
