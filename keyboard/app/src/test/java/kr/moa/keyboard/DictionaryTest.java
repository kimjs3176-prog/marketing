package kr.moa.keyboard;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.BeforeClass;
import org.junit.Test;

import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.List;

public class DictionaryTest {

    private static Dictionary dict;

    private static void load(String name, boolean korean, boolean phrase) throws Exception {
        try (InputStreamReader r = new InputStreamReader(
                new FileInputStream("src/main/assets/" + name), StandardCharsets.UTF_8)) {
            dict.load(r, korean, phrase);
        }
    }

    @BeforeClass
    public static void setUp() throws Exception {
        dict = new Dictionary();
        long t = System.currentTimeMillis();
        load("dict_en.txt", false, false);
        load("dict_ko_common.txt", true, true);
        load("dict_ko.txt", true, false);
        System.out.println("load ms " + (System.currentTimeMillis() - t));
    }

    @Test
    public void englishAutocorrect() {
        assertEquals("the", dict.autocorrect("teh"));
        assertEquals("the", dict.autocorrect("thw"));
        assertEquals("receive", dict.autocorrect("recieve"));
        assertEquals("because", dict.autocorrect("becuase"));
        assertEquals("don't", dict.autocorrect("dont"));
        assertEquals("I'm", dict.autocorrect("im"));
        assertEquals("I", dict.autocorrect("i"));
        assertEquals("The", dict.autocorrect("Teh"));
        assertNull(dict.autocorrect("hello"));
        assertNull(dict.autocorrect("form"));
        assertNull(dict.autocorrect("Hello"));
    }

    @Test
    public void englishSuggest() {
        List<String> s = dict.suggest("hel", 3);
        System.out.println("hel " + s);
        assertTrue(s.contains("hello") || s.contains("help"));
        System.out.println("tomorow " + dict.suggest("tomorow", 3));
        assertTrue(dict.suggest("tomorow", 3).contains("tomorrow"));
    }

    @Test
    public void koreanSuggestAndCorrect() {
        List<String> s = dict.suggest("안녕하", 3);
        System.out.println("안녕하 " + s);
        assertTrue(s.contains("안녕하세요"));
        System.out.println("감사ㅎ " + dict.suggest("감사ㅎ", 3));
        assertTrue(dict.suggest("감사ㅎ", 3).contains("감사합니다"));
        assertEquals("감사합니다", dict.autocorrect("감사함니다"));
        assertEquals("안녕하세요", dict.autocorrect("안녕하세오"));
        assertNull(dict.autocorrect("학교에서"));
        assertNull(dict.autocorrect("사람"));
        System.out.println("회으 " + dict.suggest("회으", 3));
    }

    @Test
    public void prefixForBoundaryTaps() {
        // "th" 다음 경계 탭: e(the…)는 단어가 되고 q(thq…)는 아님
        assertTrue(dict.hasPrefix("the", false));
        assertTrue(!dict.hasPrefix("thq", false));
        // 한글 "안녀" 다음 ㅇ(안녕)은 되고, "안녕하" 다음 ㅠ 는 안 됨
        assertTrue(dict.hasPrefix(Dictionary.keysOf("안녀", true) + "ㅇ", true));
        assertTrue(!dict.hasPrefix(Dictionary.keysOf("안녕하", true) + "ㅠ", true));
    }

    @Test
    public void learning() {
        Dictionary d = new Dictionary();
        d.learn("모아키보드", 1);
        assertTrue(d.suggest("모아", 3).isEmpty());     // 한 번은 아직
        d.learn("모아키보드", 1);
        assertEquals("[모아키보드]", d.suggest("모아", 3).toString());
        assertTrue(d.isKnown("모아키보드"));
        d.learn("ㅋㅋ", 5);                              // 덜 만든 글자는 익히지 않음
        assertTrue(d.learnedWords().containsKey("모아키보드"));
        assertTrue(!d.learnedWords().containsKey("ㅋㅋ"));
        d.clearLearned();
        assertTrue(d.suggest("모아", 3).isEmpty());
    }

    @Test
    public void speed() {
        long t = System.nanoTime();
        for (String w : new String[]{"hel", "recieve", "anothr", "안녕하", "감사함니", "회으", "기술이"}) {
            dict.suggest(w, 3);
            dict.autocorrect(w);
        }
        long ms = (System.nanoTime() - t) / 1_000_000;
        System.out.println("14 queries ms " + ms);
        assertTrue(ms < 3000);
    }
}
