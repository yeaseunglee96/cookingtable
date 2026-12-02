package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import org.junit.jupiter.api.Test;
import org.springframework.web.server.ResponseStatusException;

/** Without an explicit test mode nobody is trusted; the dev header is checked for a safe shape. */
class CallerTest {
    @Test void defaultModeRefusesEveryone() {
        assertThrows(ResponseStatusException.class, () -> Caller.resolve("none", "u1"));
        assertThrows(ResponseStatusException.class, () -> Caller.resolve(null, "u1"));
    }
    @Test void devHeaderModeTrustsOnlyWellFormedIds() {
        assertEquals("u1", Caller.resolve("dev-header", "u1"));
        assertThrows(ResponseStatusException.class, () -> Caller.resolve("dev-header", null));
        assertThrows(ResponseStatusException.class, () -> Caller.resolve("dev-header", "a b;drop"));
    }
    @Test void devOperatorsAreOnlyTheListedOwners() {
        assertEquals("admin:boss", Caller.resolveAdmin("dev-header", "boss", "a, boss"));
        assertThrows(ResponseStatusException.class, () -> Caller.resolveAdmin("dev-header", "u1", "boss"));
        assertThrows(ResponseStatusException.class, () -> Caller.resolveAdmin("dev-header", "boss", ""));
        assertThrows(ResponseStatusException.class, () -> Caller.resolveAdmin("none", "boss", "boss"));
    }
}
