package kr.moa.keyboard;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class DanmoeumCheonjiinTest {

    private static String dm(String jamo) {
        HangulComposer h = new HangulComposer();
        h.setDanmoeum(true);
        StringBuilder out = new StringBuilder();
        for (char c : jamo.toCharArray()) out.append(h.input(c));
        return out + h.composing();
    }

    @Test
    public void danmoeumDoubleTap() {
        assertEquals("야", dm("ㅇㅏㅏ"));
        assertEquals("여유", dm("ㅇㅓㅓㅇㅜㅜ"));
        assertEquals("요", dm("ㅇㅗㅗ"));
        assertEquals("얘", dm("ㅇㅐㅐ"));
        assertEquals("예", dm("ㅇㅔㅔ"));
        assertEquals("까", dm("ㄱㄱㅏ"));
        assertEquals("빵", dm("ㅂㅂㅏㅇ"));
        assertEquals("갔다", dm("ㄱㅏㅅㅅㄷㅏ"));
        assertEquals("있어", dm("ㅇㅣㅅㅅㅇㅓ"));
        assertEquals("옷소", dm("ㅇㅗㅅㅅㅗ"));       // 쌍받침 뒤 모음 → 하나만 넘어감
        assertEquals("과", dm("ㄱㅗㅏ"));
        assertEquals("ㅋㅋ", dm("ㅋㅋ"));
    }

    private static String dc(String jamo) {
        HangulComposer h = new HangulComposer();
        h.setDoubleConsonant(true);
        StringBuilder out = new StringBuilder();
        for (char c : jamo.toCharArray()) out.append(h.input(c));
        return out + h.composing();
    }

    @Test
    public void qwertyDoubleTapConsonant() {
        assertEquals("까치", dc("ㄱㄱㅏㅊㅣ"));
        assertEquals("빵", dc("ㅂㅂㅏㅇ"));
        assertEquals("갔다", dc("ㄱㅏㅅㅅㄷㅏ"));
        assertEquals("각고", dc("ㄱㅏㄱㄱㅗ"));      // 쌍받침 뒤 모음 → 나눔
        assertEquals("야", dc("ㅇㅑ"));              // 모음은 그대로(두벌식)
        assertEquals("아아", dc("ㅇㅏㅇㅏ"));
        assertEquals("ㅏㅏ", dc("ㅏㅏ"));            // 단모음 규칙(ㅏㅏ→ㅑ)은 켜지지 않음
        assertEquals("느낌", dc("ㄴㅡㄲㅣㅁ"));      // ㄲ 을 바로 친 것(길게 누르기·⇧)은 나누지 않음
        assertEquals("비싸다", dc("ㅂㅣㅆㅏㄷㅏ"));
    }

    @Test
    public void longPressHintsAreDoubles() {
        java.util.List<java.util.List<Key>> rows = Layouts.build(true, Layouts.KO_QWERTY, false, false, 0, true,
                Layouts.FIELD_NORMAL, true, true);
        StringBuilder hints = new StringBuilder();
        for (Key k : rows.get(1)) if (k.hint != null) hints.append(k.hint);
        assertEquals("ㅃㅉㄸㄲㅆ_<>ㅒㅖ", hints.toString());
        rows = Layouts.build(true, Layouts.KO_QWERTY, false, false, 0, true, Layouts.FIELD_NORMAL, true, false);
        hints.setLength(0);
        for (Key k : rows.get(1)) if (k.hint != null) hints.append(k.hint);
        assertEquals("+×÷=/_<>[]", hints.toString());
    }

    /** 천지인 키 열을 누른 결과. ' ' 는 스페이스(끊기) */
    private static String cji(String keys) {
        HangulComposer h = new HangulComposer();
        Cheonjiin c = new Cheonjiin(h);
        StringBuilder out = new StringBuilder();
        for (char k : keys.toCharArray()) {
            if (k == ' ') {
                if (!c.breakCycle()) {
                    out.append(c.finish()).append(' ');
                }
            } else {
                out.append(c.press(k));
            }
        }
        return out + c.composing();
    }

    @Test
    public void cheonjiinVowels() {
        assertEquals("아", cji("ㅇㅣㆍ"));
        assertEquals("어", cji("ㅇㆍㅣ"));
        assertEquals("오", cji("ㅇㆍㅡ"));
        assertEquals("우", cji("ㅇㅡㆍ"));
        assertEquals("야", cji("ㅇㅣㆍㆍ"));
        assertEquals("여", cji("ㅇㆍㆍㅣ"));
        assertEquals("요", cji("ㅇㆍㆍㅡ"));
        assertEquals("유", cji("ㅇㅡㆍㆍ"));
        assertEquals("애", cji("ㅇㅣㆍㅣ"));
        assertEquals("와", cji("ㅇㆍㅡㅣㆍ"));
        assertEquals("워", cji("ㅇㅡㆍㆍㅣ"));
        assertEquals("의", cji("ㅇㅡㅣ"));
        assertEquals("ㅇㆍ", cji("ㅇㆍ"));
    }

    @Test
    public void cheonjiinConsonantCycle() {
        assertEquals("카", cji("ㄱㄱㅣㆍ"));
        assertEquals("까", cji("ㄱㄱㄱㅣㆍ"));
        assertEquals("하", cji("ㅅㅅㅣㆍ"));
        assertEquals("마", cji("ㅇㅇㅣㆍ"));
        assertEquals("가ㄸ", cji("ㄱㅣㆍㄷㄷㄷ"));          // ㄸ 은 받침이 될 수 없어 다음 글자로
        assertEquals("갇", cji("ㄱㅣㆍㄷㄷㄷㄷ"));          // 한 바퀴 돌아 다시 ㄷ 받침
        assertEquals("갈", cji("ㄱㅣㆍㄴㄴ"));
    }

    @Test
    public void cheonjiinWords() {
        assertEquals("한글", cji("ㅅㅅㅣㆍㄴㄱㅡㄴㄴ"));
        assertEquals("안녕", cji("ㅇㅣㆍㄴ ㄴㆍㆍㅣㅇ"));   // 같은 자음은 스페이스로 끊기
        assertEquals("각가", cji("ㄱㅣㆍㄱㄱㅣㆍ".replace("ㄱㄱㅣ", "ㄱ ㄱㅣ")));
        assertEquals("가 나", cji("ㄱㅣㆍ ㄴㅣㆍ"));
    }

    @Test
    public void cheonjiinBackspace() {
        HangulComposer h = new HangulComposer();
        Cheonjiin c = new Cheonjiin(h);
        for (char k : "ㄱㅣㆍㄴ".toCharArray()) c.press(k);
        assertEquals("간", c.composing());
        c.backspace();
        assertEquals("가", c.composing());
        c.press('ㆍ');
        assertEquals("가ㆍ", c.composing());
        c.backspace();
        assertEquals("가", c.composing());
    }

    @Test
    public void doubleTapSplitAskedToDictionary() {
        HangulComposer h = new HangulComposer();
        h.setDoubleConsonant(true);
        java.util.List<String> asked = new java.util.ArrayList<>();
        h.setDoubleSplit((whole, split) -> {
            asked.add(whole + "/" + split);
            return whole.equals("느끼");
        });
        StringBuilder out = new StringBuilder();
        for (char c : "ㄴㅡㄱㄱㅣㅁㅎㅏㄱㄱㅛ".toCharArray()) out.append(h.input(c));
        assertEquals("느낌학교", out + h.composing());
        assertEquals("[느끼/늑기, 하꾜/학교]", asked.toString());
    }
}
