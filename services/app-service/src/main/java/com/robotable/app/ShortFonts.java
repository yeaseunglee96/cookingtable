package com.robotable.app;

import java.awt.Font;
import java.awt.Shape;
import java.awt.font.FontRenderContext;
import java.awt.font.GlyphVector;
import java.awt.geom.Path2D;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 숏폼 카드의 글꼴 (S15P31E109-747).
 * <ul>
 *   <li>제목·단계 번호·"완성!" 은 리틱체(REATIC) Bold·NarrowBold·WideBold, 작은 설명 글은 프리텐다드 Bold 로 그린다.</li>
 *   <li><b>리틱체 라이선스</b>(fonts/REATIC-LICENSE.txt): 영상·이미지를 만드는 데 쓰는 것은 자유지만 글꼴 파일(TTF/OTF) 자체의
 *       재배포·수정(서브셋 포함)·판매는 금지다. 그래서 원본 TTF 를 한 바이트도 고치지 않고 서버 리소스(fonts/)에만 두며, 서버가 그린
 *       그림(PNG)·영상으로만 내보낸다. 앱 번들·웹으로는 글꼴 파일을 내보내지 않는다(앱 시험이 확인한다).</li>
 *   <li>리틱체는 한글 11,172자와 기본 영문·숫자·문장부호를 갖지만 "─", "※", "é", "★", 이모지는 없다. 글자마다 글꼴이 그 글자를 그릴 수 있는지
 *       보고, 없는 글자만 프리텐다드로 대신한다. 프리텐다드에도 없으면 네모(없는 글자 표시) 대신 그 글자를 그리지 않는다. 서버·개발 PC의 시스템 글꼴
 *       (자바의 Dialog 같은 논리 글꼴)에는 기대지 않는다: 같은 입력이 어디서나 같은 그림이 나오고, 글꼴이 없는 서버에서도 멈추지 않는다.</li>
 * </ul>
 * 위치는 시안(PIL, 글자 위쪽 기준 y)을 그대로 옮기려고 {@link #ascent}(글자 위쪽에서 기준선까지)를 쓴다.
 */
final class ShortFonts {
    /** 시안은 맑은 고딕으로 작은 글을 그렸다(ascent 2229/2048). 프리텐다드로 같은 자리에 놓으려고 위쪽 기준 위치를 그 값으로 맞춘다. */
    static final float MALGUN_TOP = 2229f / 2048f;

    enum Face {
        /** 리틱체 Bold: 제목·단계 번호·완성 */ REATIC("/fonts/REATIC-Bold.ttf", 0.88f, true),
        /** 리틱체 NarrowBold: 좁은 숫자·작은 영문 표시 */ NARROW("/fonts/REATIC-NarrowBold.ttf", 0.88f, true),
        /** 리틱체 WideBold: 늘어난 글씨(와이드 스트레치) */ WIDE("/fonts/REATIC-WideBold.ttf", 0.88f, true),
        /** 프리텐다드 Bold: 단계 이름 같은 작은 설명 */ BOLD("/fonts/Pretendard-Bold.ttf", MALGUN_TOP, false),
        /** 프리텐다드 Regular: 가는 글씨 */ REGULAR("/fonts/Pretendard-Regular.ttf", MALGUN_TOP, false);

        final String path;
        /** 글자 위쪽(PIL 의 ascender 위쪽)에서 기준선까지, 글자 크기의 몇 배 */
        final float mockTop;
        /** 리틱체(제목용)인가 */
        final boolean display;

        Face(String path, float mockTop, boolean display) { this.path = path; this.mockTop = mockTop; this.display = display; }
    }

    static final FontRenderContext FRC = new FontRenderContext(null, true, true);

    private static ShortFonts shared;

    /** 서버 전체가 한 벌을 나눠 쓴다(글꼴 파일은 한 번만 읽는다) */
    static synchronized ShortFonts shared() {
        if (shared == null) {
            try { shared = new ShortFonts(); } catch (Exception e) { throw new IllegalStateException("short fonts could not be loaded", e); }
        }
        return shared;
    }

    private final Map<Face, Font> base = new ConcurrentHashMap<>();
    private final Map<Long, Font> sized = new ConcurrentHashMap<>();

    ShortFonts() throws Exception {
        for (Face f : Face.values()) {
            try (InputStream in = ShortFonts.class.getResourceAsStream(f.path)) {
                if (in == null) throw new IllegalStateException("font resource missing: " + f.path);
                base.put(f, Font.createFont(Font.TRUETYPE_FONT, in));
            }
        }
    }

    Font font(Face face, float px) {
        long key = ((long) face.ordinal() << 32) | (Float.floatToIntBits(px) & 0xffffffffL);
        return sized.computeIfAbsent(key, k -> base.get(face).deriveFont(px));
    }

    /** 이 글꼴(리틱체 포함)이 이 글자를 그릴 수 있는가 — 글꼴 자체의 글자 표(cmap)로 본다 */
    boolean covers(Face face, int codePoint) { return base.get(face).canDisplay(codePoint); }

    /** 글자 위쪽 기준 y 에서 기준선까지의 거리(px): 리틱체는 글꼴의 ascent(0.88 em), 프리텐다드는 시안이 쓴 맑은 고딕의 값 */
    float ascent(Face face, float px) { return face.mockTop * px; }

    /** 한 줄로 그렸을 때의 폭(px) */
    float width(Face face, float px, String s) { return text(face, px, s).width(); }

    /** 글자 하나에 쓸 글꼴: 고른 글꼴 → 프리텐다드. 어디에도 없으면 null (그리지 않는다) */
    private Font pick(Face face, float px, int cp) {
        Font f = font(face, px);
        if (f.canDisplay(cp)) return f;
        Font p = font(face == Face.REGULAR ? Face.REGULAR : Face.BOLD, px);   // 리틱체·Bold 는 Bold 로, Regular 는 Regular 로
        return p.canDisplay(cp) ? p : null;
    }

    /** 그리지 않는 글자: 제어·서식(0폭 이음 글자 포함)·변이 선택자·사설 영역(글꼴마다 엉뚱한 그림이 나온다)·배정 안 된 글자 */
    private static boolean skipped(int cp) {
        int type = Character.getType(cp);
        return cp < 0x20 || (cp >= 0x7f && cp <= 0x9f) || (cp >= 0xfe00 && cp <= 0xfe0f) || type == Character.FORMAT || type == Character.PRIVATE_USE
            || type == Character.UNASSIGNED || type == Character.SURROGATE || type == Character.CONTROL;
    }

    /** 한 줄 글자: 글꼴이 같은 토막(run)으로 나눠 둔 것. 폭·윤곽을 돌려준다. */
    Text text(Face face, float px, String s) {
        List<Run> runs = new ArrayList<>();
        Font cur = null;
        StringBuilder sb = new StringBuilder();
        String in = s == null ? "" : s;
        for (int i = 0; i < in.length(); ) {
            int cp = in.codePointAt(i);
            i += Character.charCount(cp);
            if (Character.isWhitespace(cp) || Character.isSpaceChar(cp)) cp = ' ';
            if (skipped(cp)) continue;
            Font f = pick(face, px, cp);
            if (f == null) continue;
            if (cur != null && !f.equals(cur)) { runs.add(new Run(sb.toString(), cur)); sb.setLength(0); }
            cur = f;
            sb.appendCodePoint(cp);
        }
        if (cur != null && sb.length() > 0) runs.add(new Run(sb.toString(), cur));
        return new Text(face, px, runs);
    }

    /** 같은 글꼴로 그리는 글자 토막 */
    record Run(String text, Font font) {}

    /** 한 줄의 글자(글꼴 토막들). 불변. */
    static final class Text {
        final Face face;
        final float px;
        final List<Run> runs;
        private final float width;

        Text(Face face, float px, List<Run> runs) {
            this.face = face; this.px = px; this.runs = List.copyOf(runs);
            float w = 0;
            for (Run r : this.runs) w += (float) r.font().createGlyphVector(FRC, r.text()).getLogicalBounds().getWidth();
            this.width = w;
        }

        float width() { return width; }
        boolean isEmpty() { return runs.isEmpty(); }
        /** 그리는 글자 전부(공백 포함, 그릴 수 없어 빠진 글자는 없다) */
        String string() { StringBuilder b = new StringBuilder(); for (Run r : runs) b.append(r.text()); return b.toString(); }

        /** (x, baseline) 에서 시작하는 글자 윤곽 전체 */
        Shape outline(float x, float baseline) {
            Path2D.Float all = new Path2D.Float();
            float at = x;
            for (Run r : runs) {
                GlyphVector gv = r.font().createGlyphVector(FRC, r.text());
                all.append(gv.getOutline(at, baseline), false);
                at += (float) gv.getLogicalBounds().getWidth();
            }
            return all;
        }
    }
}
