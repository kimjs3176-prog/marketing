package kr.moa.keyboard;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.view.KeyEvent;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.List;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class FeaturesTest {

    @Test
    public void shortcutsMatchWholeToken() {
        Shortcuts s = Shortcuts.parse("{\"ㅇㄴ\":\"안녕하세요\",\"@@\":\"me@example.com\",\"Addr\":\"서울시\"}");
        assertEquals("[안녕하세요]", s.match("ㅇㄴ").toString());
        assertEquals("[me@example.com]", s.match("@@").toString());
        assertEquals("[서울시]", s.match("addr").toString());
        assertTrue(s.match("ㅇ").isEmpty());
        assertEquals("@@", Shortcuts.tokenBefore("메일은 @@"));
        assertEquals("ㅇㄴ", Shortcuts.tokenBefore("ㅇㄴ"));
        assertEquals("", Shortcuts.tokenBefore("끝 "));
        Shortcuts back = Shortcuts.parse(s.toJson());
        assertEquals(3, back.all().size());
        assertTrue(Shortcuts.parse("깨진 값").isEmpty());
    }

    @Test
    public void wordsBack() {
        assertEquals(5, MoaKeyboardService.wordsBackLength("hello world", 1));
        assertEquals(11, MoaKeyboardService.wordsBackLength("hello world", 2));
        assertEquals(11, MoaKeyboardService.wordsBackLength("hello world", 9));
        assertEquals(6, MoaKeyboardService.wordsBackLength("안녕 반가워요  ", 1));
    }

    @Test
    public void hardwareKeysToDubeolsik() {
        assertEquals('ㅂ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_Q, false));
        assertEquals('ㅃ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_Q, true));
        assertEquals('ㅏ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_K, false));
        assertEquals('ㅒ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_O, true));
        assertEquals('ㅡ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_M, false));
        assertEquals('ㅋ', MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_Z, false));
        assertEquals(0, MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_1, false));
        // 외장 키보드로 "dkssudgktpdy" → 안녕하세요
        HangulComposer h = new HangulComposer();
        StringBuilder out = new StringBuilder();
        for (char ch : "dkssudgktpdy".toCharArray()) {
            out.append(h.input(MoaKeyboardService.hwJamo(KeyEvent.KEYCODE_A + (ch - 'a'), false)));
        }
        out.append(h.composing());
        assertEquals("안녕하세요", out.toString());
    }

    @Test
    public void numpadRowsFillWidth() {
        for (int kind : new int[]{Layouts.PAD_NUMBER, Layouts.PAD_PHONE, Layouts.PAD_DATETIME}) {
            List<List<Key>> rows = Layouts.numpad(kind);
            assertEquals(4, rows.size());
            for (List<Key> r : rows) {
                float sum = 0;
                for (Key k : r) sum += k.width;
                assertEquals(Layouts.UNITS, sum, 0.001f);
            }
        }
    }
}
