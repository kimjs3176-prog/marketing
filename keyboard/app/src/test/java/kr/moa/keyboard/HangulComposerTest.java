package kr.moa.keyboard;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class HangulComposerTest {

    /** 자모를 차례로 넣고 (확정된 글 + 조합 중인 글)을 돌려준다 */
    private static String type(HangulComposer h, String jamo) {
        StringBuilder out = new StringBuilder();
        for (char c : jamo.toCharArray()) out.append(h.input(c));
        return out + h.composing();
    }

    private static String type(String jamo) {
        return type(new HangulComposer(), jamo);
    }

    @Test
    public void basicSyllables() {
        assertEquals("한글", type("ㅎㅏㄴㄱㅡㄹ"));
        assertEquals("안녕하세요", type("ㅇㅏㄴㄴㅕㅇㅎㅏㅅㅔㅇㅛ"));
        assertEquals("키보드", type("ㅋㅣㅂㅗㄷㅡ"));
    }

    @Test
    public void jongMovesToNextSyllable() {
        assertEquals("가나", type("ㄱㅏㄴㅏ"));
        assertEquals("갈비", type("ㄱㅏㄹㅂㅣ"));
    }

    @Test
    public void compoundVowelsAndFinals() {
        assertEquals("과", type("ㄱㅗㅏ"));
        assertEquals("웨", type("ㅇㅜㅔ"));
        assertEquals("의사", type("ㅇㅡㅣㅅㅏ"));
        assertEquals("닭", type("ㄷㅏㄹㄱ"));
        assertEquals("달기", type("ㄷㅏㄹㄱㅣ"));     // 겹받침은 뒷자음만 넘어감
        assertEquals("없어", type("ㅇㅓㅂㅅㅇㅓ"));
        assertEquals("앉아", type("ㅇㅏㄴㅈㅇㅏ"));
        assertEquals("값이", type("ㄱㅏㅂㅅㅇㅣ"));
    }

    @Test
    public void doubleConsonants() {
        assertEquals("까치", type("ㄲㅏㅊㅣ"));
        assertEquals("있다", type("ㅇㅣㅆㄷㅏ"));
        assertEquals("빠ㄸ", type("ㅃㅏㄸ"));              // ㄸ 은 받침이 될 수 없음
    }

    @Test
    public void loneJamo() {
        assertEquals("ㅋㅋㅋ", type("ㅋㅋㅋ"));
        assertEquals("ㅏㅏ", type("ㅏㅏ"));
        assertEquals("ㅠㅠ", type("ㅠㅠ"));
    }

    @Test
    public void backspaceByJamo() {
        HangulComposer h = new HangulComposer();
        type(h, "ㄷㅏㄹㄱ");
        assertEquals("닭", h.composing());
        h.backspace();
        assertEquals("달", h.composing());
        h.backspace();
        assertEquals("다", h.composing());
        h.backspace();
        assertEquals("ㄷ", h.composing());
        h.backspace();
        assertEquals("", h.composing());
        assertEquals(false, h.backspace());
    }

    @Test
    public void backspaceAfterSplit() {
        HangulComposer h = new HangulComposer();
        assertEquals("가", h.input('ㄱ') + h.input('ㅏ') + h.input('ㄴ') + h.input('ㅏ'));
        assertEquals("나", h.composing());
        h.backspace();
        assertEquals("ㄴ", h.composing());
    }

    @org.junit.Test
    public void doubleReadings() {
        org.junit.Assert.assertEquals("[늑기, 느끼, 느]",
                java.util.Arrays.toString(HangulComposer.doubleReadings('늑', 'ㄱ', 'ㅣ')));
        org.junit.Assert.assertEquals("[압바, 아빠, 아]",
                java.util.Arrays.toString(HangulComposer.doubleReadings('압', 'ㅂ', 'ㅏ')));
        org.junit.Assert.assertNull(HangulComposer.doubleReadings('느', 'ㄱ', 'ㅣ'));
        org.junit.Assert.assertNull(HangulComposer.doubleReadings('안', 'ㄴ', 'ㅏ'));   // ㄴ 은 쌍자음 없음
    }
}
