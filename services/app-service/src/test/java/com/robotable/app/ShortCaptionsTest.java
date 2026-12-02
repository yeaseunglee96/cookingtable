package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.util.HashSet;
import java.util.List;

import org.junit.jupiter.api.Test;

import com.robotable.app.ShortCaptions.Facts;

/** S15P31E109-534: the words on the short are short, steady, and made only from what the person gave us. */
class ShortCaptionsTest {
    static final List<List<String>> LISTS = List.of(ShortCaptions.A_OPEN, ShortCaptions.A_FRY, ShortCaptions.A_ADD, ShortCaptions.A_BOIL, ShortCaptions.A_CUT,
        ShortCaptions.A_PLATE, ShortCaptions.A_ANY, ShortCaptions.A_END, ShortCaptions.B_LEAD, ShortCaptions.B_QUIET, ShortCaptions.D_STICKER, ShortCaptions.D_PUNCH,
        ShortCaptions.D_MEAT, ShortCaptions.D_RICE, ShortCaptions.D_END, ShortCaptions.D_TAIL);

    @Test void everyReadyMadeLineFitsOneShortLine() {
        for (var list : LISTS) {
            assertEquals(list.size(), new HashSet<>(list).size(), "no repeats inside a list: " + list);
            for (String s : list) {
                assertFalse(s.isBlank());
                assertTrue(s.codePointCount(0, s.length()) <= ShortCaptions.MAX_LINE, "at most " + ShortCaptions.MAX_LINE + " characters: " + s);
            }
        }
    }

    @Test void noNumbersAreMadeUp() {
        // the only digit in the ready-made lines is the idiom "요리 1도 모르는 사람"; no calories, prices or minutes are invented
        for (var list : LISTS) for (String s : list) if (!s.equals("요리 1도 모르는 사람")) assertFalse(s.matches(".*\\d.*"), s);
        for (String s : List.of("kcal", "칼로리", "원", "%")) for (var list : LISTS) for (String l : list) assertFalse(l.contains(s), l);
    }

    @Test void theSameDishGetsTheSameWordsAndNeighbouringStepsDiffer() {
        assertEquals(ShortCaptions.pick(ShortCaptions.D_PUNCH, "불고기", 3), ShortCaptions.pick(ShortCaptions.D_PUNCH, "불고기", 3));
        for (String dish : List.of("불고기", "김치볶음밥", "새우 크림 리조또"))
            for (int i = 0; i < 8; i++) assertNotEquals(ShortCaptions.pick(ShortCaptions.B_QUIET, dish, i), ShortCaptions.pick(ShortCaptions.B_QUIET, dish, i + 1));
        assertEquals("", ShortCaptions.pick(List.of(), "x", 0));
    }

    @Test void theReactionFollowsTheStepName() {
        assertTrue(ShortCaptions.A_FRY.contains(ShortCaptions.speedReaction("양념 소고기 볶기", "불고기", 2)));
        assertTrue(ShortCaptions.A_CUT.contains(ShortCaptions.speedReaction("양파 썰기", "불고기", 0)));
        assertTrue(ShortCaptions.A_BOIL.contains(ShortCaptions.speedReaction("물 끓이기", "국", 1)));
        assertTrue(ShortCaptions.A_PLATE.contains(ShortCaptions.speedReaction("그릇에 담기", "국", 4)));
        assertTrue(ShortCaptions.A_ANY.contains(ShortCaptions.speedReaction("기다리기", "국", 4)));
        assertTrue(ShortCaptions.D_MEAT.contains(ShortCaptions.memePunch("소고기 넣기", "불고기", 1)));
        assertTrue(ShortCaptions.D_RICE.contains(ShortCaptions.memePunch("밥 넣고 볶기", "볶음밥", 1)));
        assertTrue(ShortCaptions.D_PUNCH.contains(ShortCaptions.memePunch("팬 달구기", "볶음밥", 0)));
    }

    @Test void theEmojiFollowsTheStepNameAndEveryOneHasAPicture() {
        assertEquals("🥩", ShortCaptions.stepEmoji("양념 소고기 투하", 2));
        assertEquals("🍚", ShortCaptions.stepEmoji("밥 넣고 볶기", 2));
        assertEquals("🧅", ShortCaptions.stepEmoji("양파 볶기", 1));
        assertEquals("🍳", ShortCaptions.stepEmoji("팬에 기름 두르기", 0));
        assertEquals("🔥", ShortCaptions.stepEmoji("센 불에 볶기", 3));
        for (String e : List.of("🔥", "😳", "🥩", "🍚", "👍", "😋", "🍳", "🧅", "🧄", "🔪", "🍜", "🤡", "👃", "✨", "😎", "🤍", "🙈", "🤣"))
            assertNotNull(ShortLooks.emojiImage(e), "picture for " + e);
        for (int i = 0; i < 4; i++) assertNotNull(ShortLooks.emojiImage(ShortCaptions.stepEmoji("기다리기", i)));
        assertNull(ShortLooks.emojiImage("🦄"), "an emoji without a picture is skipped, not an error");
    }

    @Test void tipsAreTheAppsOwnSentencesAndRotate() {
        var labels = List.of("팬 예열하기", "양파 볶기", "고기 볶기", "밥 넣기", "소스 투하", "기다리기");
        assertEquals("팬이 충분히 달궈질 때까지 기다려 주세요", ShortCaptions.tip(labels.get(0), 0, labels));
        String first = ShortCaptions.tip(labels.get(1), 1, labels), second = ShortCaptions.tip(labels.get(2), 2, labels);
        assertFalse(first.isEmpty());
        assertNotEquals(first, second, "the second 볶기 gets the next sentence");
        assertEquals("한꺼번에 넣고 바로 섞어 주세요", ShortCaptions.tip(labels.get(3), 3, labels));
        assertEquals("넣은 뒤 재료가 고루 퍼지게 펼쳐 주세요", ShortCaptions.tip(labels.get(4), 4, labels), "투하 reads as 넣기, and the next sentence follows");
        assertEquals("", ShortCaptions.tip(labels.get(5), 5, labels), "no tip is better than a made-up one");
        assertEquals("", ShortCaptions.tip("", 0, List.of("")));
    }

    @Test void theFactsAreReadSafely() {
        var f = new Facts(" 쉬움 ", "2", "2026-11-09", List.of(20, 75, 140));
        assertEquals("쉬움 · 2인분", f.detail());
        assertEquals("촬영 영상 4분 · 쉬움 · 2인분", f.meta(4));
        assertEquals("11월 9일", f.dateText());
        assertEquals("1:15", f.clock(1));
        assertEquals("0:20", f.clock(0));
        assertEquals("", f.clock(3), "no time for a step the app did not describe");
        assertEquals("", f.clock(-1));
        var none = Facts.NONE;
        assertEquals("촬영 영상 4분", none.meta(4));
        assertEquals("", none.detail());
        assertEquals("", none.dateText());
        assertEquals("", new Facts(null, null, "not a date", null).dateText());
        assertEquals("", new Facts("", "", "2026-13-40", List.of()).dateText());
        assertEquals("촬영 영상 3분 · 2인분", new Facts("", "2", "", List.of()).meta(3));
    }

    @Test void aLabelLosesTheAppsTailAndEndingMarks() {
        assertEquals("양파 볶기", ShortCaptions.clean("양파 볶기 (뒤)"));
        assertEquals("양파 볶기", ShortCaptions.clean(" 양파 볶기!! "));
        assertEquals("", ShortCaptions.clean(null));
    }

    // ---------- 음성 멘트 ----------
    static final List<String> LABELS = List.of("팬에 기름 두르기", "양파·고추·마늘 볶기", "양념 소고기 투하", "팽이버섯 넣고 마무리");

    @Test void aSpokenLineFillsEverySlotInEveryStyle() {
        for (String look : List.of("speed", "vlog", "info", "meme", "diet", "story")) {
            var s = ShortCaptions.spoken(look, "불고기", 4, LABELS, "", "", Facts.NONE);
            assertEquals(LABELS.size() + 2, s.size(), look + ": opening, every step, ending");
            for (String line : s) {
                assertFalse(line.isBlank(), look);
                assertFalse(line.contains("~"), "no tilde in anything that is read out: " + line);
                assertTrue(ShortCaptions.syllables(line) <= 36, "short enough for one slot: " + line);
            }
        }
    }

    @Test void theBrightStylesUseSoundsAndExclamations() {
        var a = ShortCaptions.spoken("speed", "불고기", 4, LABELS, "", "", Facts.NONE);
        assertEquals("불고기, 촬영 영상 4분. " + ShortCaptions.pick(ShortCaptions.A_OPEN, "불고기", 0), a.get(0));
        assertEquals("쪼르르! 팬에 기름 두르기!", a.get(1));
        assertEquals("퐁당! 양념 소고기 투하!", a.get(3), "an even step with a sound word starts with the sound");
        assertTrue(ShortCaptions.A_LEAD.stream().anyMatch(l -> a.get(2).startsWith(l + " ")), "an odd step starts with a lead-in: " + a.get(2));
        assertEquals("완성! " + ShortCaptions.pick(ShortCaptions.A_END, "불고기", 0), a.get(5));
        var d = ShortCaptions.spoken("meme", "불고기", 4, LABELS, "", "", Facts.NONE);
        // S15P31E109-950: the sticker voice says every step by number and name (a tip only when it fits), not a filler line
        assertEquals("오늘은 불고기, 4단계로 만들어요!", d.get(0));
        assertEquals("완성! 불고기 맛있게 드세요!", d.get(5));
        for (int i = 1; i <= 4; i++) {
            String l = ShortCaptions.clean(LABELS.get(i - 1));
            assertTrue(d.get(i).startsWith(i + "단계, " + l + "!"), d.get(i));
            assertTrue(ShortCaptions.D_PUNCH.stream().noneMatch(d.get(i)::contains), "no filler: " + d.get(i));
        }
    }

    @Test void theCalmAndClearStylesReadFullSentences() {
        var b = ShortCaptions.spoken("vlog", "불고기", 4, LABELS, "", "", Facts.NONE);
        assertEquals("오늘은 불고기를 만들어요.", b.get(0));
        assertEquals("팬에 기름을 둘러요.", b.get(1));
        assertEquals("양파·고추·마늘을 볶아요.", b.get(2));
        assertEquals("양념 소고기 투하.", b.get(3));
        assertEquals("오늘의 요리 기록입니다.", b.get(5));
        var c = ShortCaptions.spoken("info", "불고기", 4, LABELS, "", "", Facts.NONE);
        assertEquals("불고기 레시피, 4단계로 알려드릴게요.", c.get(0));
        assertEquals("3단계, 양념 소고기 투하.", c.get(3));
        assertEquals("완성이에요! 레시피 저장해 두세요.", c.get(5));
        var e = ShortCaptions.spoken("diet", "불고기", 4, LABELS, "", "식단 메뉴로 저장해 두세요", Facts.NONE);
        assertEquals("촬영 영상 4분, 불고기, 4단계로 정리했어요.", e.get(0));
        assertEquals("완성이에요. 식단 메뉴로 저장해 두세요.", e.get(5));
        assertEquals("완성이에요. 맛있게 드세요.", ShortCaptions.spoken("diet", "불고기", 4, LABELS, "", "", Facts.NONE).get(5));
        var st = ShortCaptions.spoken("story", "불고기", 4, LABELS, "", "다음 편에서 계속", Facts.NONE);
        assertEquals("그날의 기록, 불고기.", st.get(0));
        assertEquals("불고기. 다음 편에서 계속.", st.get(5));
    }

    @Test void aOneLineIntroTheUserWroteIsWhatIsSaidFirst() {
        for (String look : List.of("speed", "vlog", "info", "meme", "diet", "story"))
            assertEquals("이거 몰랐으면 큰일날 뻔", ShortCaptions.spoken(look, "불고기", 4, LABELS, "이거 몰랐으면 큰일날 뻔", "", Facts.NONE).get(0));
    }

    @Test void theSentenceFormFollowsTheAppsOwnRules() {
        assertEquals("양파를 볶아요.", ShortCaptions.polite("양파 볶기"));
        assertEquals("양념 소고기 넣고 볶아요.", ShortCaptions.polite("양념 소고기 넣고 볶기"), "no 을/를 after 넣고");
        assertEquals("밥을 넣어요.", ShortCaptions.polite("밥 넣기"));
        assertEquals("예열해요.", ShortCaptions.polite("예열하기"));
        assertEquals("물을 끓여요.", ShortCaptions.polite("물 끓이기"));
        assertEquals("마무리.", ShortCaptions.polite("마무리"));
        assertEquals("볶고 섞어요.", ShortCaptions.polite("볶기·섞기"));
        assertEquals("불고기를", ShortCaptions.eul("불고기"));
        assertEquals("김치볶음밥을", ShortCaptions.eul("김치볶음밥"));
    }

    @Test void soundWordsFollowTheAction() {
        assertEquals("치익!", ShortCaptions.sound("양파 볶기"));
        assertEquals("보글보글!", ShortCaptions.sound("물 끓이기"));
        assertEquals("쓱쓱!", ShortCaptions.sound("양파 썰기"));
        assertEquals("쪼르르!", ShortCaptions.sound("기름 두르기"));
        assertEquals("퐁당!", ShortCaptions.sound("소고기 투하"));
        assertEquals("", ShortCaptions.sound("기다리기"));
        assertEquals(6, ShortCaptions.syllables("치익! 양파 볶기!"), "letters and digits only: spaces and marks do not count");
    }
}
