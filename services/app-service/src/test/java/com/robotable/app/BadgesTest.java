package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.time.LocalDate;
import java.util.List;

import org.junit.jupiter.api.Test;

/** Same streak rule as the app's rewards.ts: the longest run anywhere in the history. */
class BadgesTest {
    static LocalDate d(String s) { return LocalDate.parse(s); }
    @Test void longestRunAnywhere() {
        assertEquals(3, Badges.bestStreak(List.of(d("2026-10-01"), d("2026-10-02"), d("2026-10-03"), d("2026-10-10"))));
        assertEquals(1, Badges.bestStreak(List.of(d("2026-10-24"), d("2026-10-26"), d("2026-10-28"))));
        assertEquals(0, Badges.bestStreak(List.of()));
    }
}
